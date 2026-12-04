"""Editable, seeded between-trial choices. No presentation dependencies."""
from copy import deepcopy
import json
from math import isfinite
from pathlib import Path
from .models import FATIGUE_LIMITS
from .randomization import rng

DEFAULT_INCIDENTS = Path(__file__).resolve().parent.parent / 'competitions' / 'events.json'
LIMITS = {'form': (-15, 15), 'fatigue': FATIGUE_LIMITS, 'confidence': (0, 100), 'running': (0, 100), 'sprint': (0, 100), 'technique': (0, 100), 'night': (0, 100)}


def validate_incidents(pool):
    if not isinstance(pool, list) or not pool:
        raise ValueError('Hendelsesbasen maa inneholde minst en hendelse.')
    ids = set()
    def text(obj, key):
        if not isinstance(obj.get(key), str) or not obj[key].strip():
            raise ValueError(f'Hendelsen trenger tekst i {key}.')
    for event in pool:
        if not isinstance(event, dict):
            raise ValueError('Hver hendelse maa vaere et objekt.')
        for key in ('id', 'title', 'text'):
            text(event, key)
        if event['id'] in ids:
            raise ValueError('Hendelses-ID maa vaere unik.')
        ids.add(event['id'])
        if event.get('target') not in ('runner', 'pair', 'team', 'kitchen'):
            raise ValueError('target maa vaere runner, pair, team eller kitchen.')
        weight = event.get('weight', 1)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not isfinite(weight) or weight <= 0:
            raise ValueError('weight maa vaere et positivt, endelig tall.')
        choices = event.get('choices')
        if not isinstance(choices, list) or len(choices) < 2:
            raise ValueError('Hver hendelse trenger minst to valg.')
        choice_ids = set()
        for choice in choices:
            if not isinstance(choice, dict):
                raise ValueError('Hvert valg maa vaere et objekt.')
            for key in ('id', 'label', 'result'):
                text(choice, key)
            if choice['id'] in choice_ids:
                raise ValueError('Valg-ID maa vaere unik innen hendelsen.')
            choice_ids.add(choice['id'])
            effects = choice.get('effects')
            if not isinstance(effects, dict) or not effects or set(effects) - LIMITS.keys():
                raise ValueError('effects bruker bare form, fatigue, confidence, running, sprint, technique og night.')
            for key, value in effects.items():
                minimum, maximum = LIMITS[key]
                max_change = min(100, maximum - minimum)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or abs(value) > max_change:
                    raise ValueError(f'Ugyldig effekt for {key}.')
    return deepcopy(pool)


def load_incidents(path=DEFAULT_INCIDENTS):
    return validate_incidents(json.loads(Path(path).read_text(encoding='utf-8-sig')))


def pending_incident(season):
    return season.get('pending_incident')


def draw_incident(season):
    """One draw after each trial; repeats only after pool exhaustion.

    Weight controls relative probability among unused events. A separate stable
    RNG stream selects the event and eligible targets; never affects race draws.
    Legacy seasons without a pool retain their original behavior.
    """
    from .freidig import kitchen_rosters
    from .trials import trial_schedule
    pool = season.get('incident_pool')
    after = len(season['races'])
    if not pool or not 0 < after <= len(trial_schedule(season)):
        return None
    if pending_incident(season):
        return pending_incident(season)
    history = season.get('incident_history', [])
    if any(entry['after_trial'] == after for entry in history):
        return None
    runners = sorted((r for r in season['runners'] if r['active'] and r['club'] == 'NTNUI'), key=lambda r: r['id'])
    kitchens = kitchen_rosters(season, min_runners=1)
    eligible = set()
    if runners:
        eligible.update(('runner', 'team'))
    if len(runners) >= 2:
        eligible.add('pair')
    if kitchens:
        eligible.add('kitchen')
    pool = [event for event in pool if event['target'] in eligible]
    if not pool:
        return None
    cycle_size = len(history) % len(pool)
    used = {entry['event']['id'] for entry in history[-cycle_size:]} if cycle_size else set()
    candidates = [event for event in pool if event['id'] not in used] or pool
    g = rng(season['seed'], 'between-trial-event', after)
    event = deepcopy(g.choices(candidates, weights=[e.get('weight', 1) for e in candidates], k=1)[0])
    if event['target'] == 'runner':
        targets = [g.choice(runners)]
    elif event['target'] == 'pair':
        targets = g.sample(runners, 2)
    elif event['target'] == 'kitchen':
        target_name = g.choice(list(kitchens))
        targets = kitchens[target_name]
    else:
        targets = runners
        target_name = 'Hele NTNUI-stallen'
    if event['target'] in ('runner', 'pair'):
        target_name = ' og '.join(r['name'] for r in targets)
    incident = {'after_trial': after, 'event': event, 'runner_ids': [r['id'] for r in targets],
                'runner_names': [r['name'] for r in targets],
                'target_name': target_name}
    season['pending_incident'] = incident
    return incident


def incident_runner_changes(runners, runner_ids, effects):
    targets = set(runner_ids)
    return {
        runner['id']: {
            key: round(max(LIMITS[key][0], min(LIMITS[key][1], runner[key] + delta)), 2)
            for key, delta in effects.items() if delta != 0
        }
        for runner in runners if runner['id'] in targets
    }


def resolve_incident(season, after_trial, choice_id):
    """Apply once, clamp stats, and archive choice. Stale/double submissions fail.

    Effects are additive points. Negative fatigue represents extra freshness.
    Existing race results stay unchanged. Unstarted relay snapshots receive the
    updated stats too, so future relay performance uses the same seasonal state.
    """
    incident = pending_incident(season)
    if not incident or incident['after_trial'] != after_trial:
        raise ValueError('Denne hendelsen er allerede besvart eller ikke aktiv.')
    choice = next((c for c in incident['event']['choices'] if c['id'] == choice_id), None)
    if choice is None:
        raise ValueError('Ukjent hendelsesvalg.')
    changes = incident_runner_changes(season['runners'], incident['runner_ids'], choice['effects'])
    for runner in season['runners']:
        runner.update(changes.get(runner['id'], {}))
    for event in season.get('events', {}).values():
        if not any(relay.get('stages') for relay in event.get('relays', {}).values()):
            for runner in event.get('runners', []):
                runner.update(changes.get(runner['id'], {}))
    entry = deepcopy(incident)
    entry['choice_id'] = choice_id
    entry['result'] = choice['result']
    season.setdefault('incident_history', []).append(entry)
    season['pending_incident'] = None
    return entry
