"""Kitchen relay. Integer seconds; total is the sum of three leg times."""
from copy import deepcopy
from pathlib import Path
from .incidents import incident_runner_changes
from .randomization import rng
from .racing import performance, ranked


def kitchen_rosters(season, min_runners=3):
    groups = {}
    for runner in season['runners']:
        kitchen = runner.get('kitchen', '').strip()
        if runner['active'] and runner['club'] == 'NTNUI' and kitchen:
            groups.setdefault(kitchen, []).append(runner)
    return {name: sorted(rows, key=lambda r: r['id']) for name, rows in sorted(groups.items()) if len(rows) >= min_runners}


def create_freidig(season, kitchen):
    groups = kitchen_rosters(season)
    if kitchen not in groups:
        raise ValueError('Velg et o-kjøkken med minst tre aktive NTNUI-løpere.')
    previous = season.get('freidig', {})
    if previous.get('stages'):
        raise ValueError('O-kjøkken kan ikke endres etter start.')
    lineups = {}
    for name, rows in groups.items():
        if name == kitchen:
            continue
        generator = rng(season['seed'], 'freidig', 'selection', name)
        ids = [r['id'] for r in rows]
        lineups[name] = generator.sample(ids, 3)
    event = {'kitchen': kitchen, 'runners': deepcopy(season['runners']),
             'lineups': lineups, 'confirmed': False, 'stages': [],
             'legs': deepcopy(season['freidig_legs'] if 'freidig_legs' in season else load_freidig_legs())}
    _prepare_incident(season, event, previous.get('incident'))
    season['freidig'] = event
    return event


def prepare_freidig_incident(season):
    """Add the draw to an unstarted relay saved before the feature existed."""
    event = season.get('freidig')
    if not event or event['stages'] or 'incident' in event:
        return False
    return _prepare_incident(season, event)


def _prepare_incident(season, event, previous=None):
    if previous is None:
        pool = [entry for entry in season.get('incident_pool', []) if entry['target'] == 'kitchen']
        if not pool:
            return False
        used = {entry['event']['id'] for entry in season.get('incident_history', [])}
        candidates = [entry for entry in pool if entry['id'] not in used] or pool
        generator = rng(season['seed'], 'freidig', 'incident')
        definition = generator.choices(candidates, weights=[entry.get('weight', 1) for entry in candidates])[0]
    else:
        definition = previous['event']

    kitchen = event['kitchen']
    targets = kitchen_rosters(event).get(kitchen, [])
    if not targets:
        return False
    event['incident'] = {
        'event': deepcopy(definition),
        'target_name': kitchen,
        'runner_ids': [runner['id'] for runner in targets],
        'runner_names': [runner['name'] for runner in targets],
    }
    if previous and 'choice_id' in previous:
        _apply_incident_choice(event, previous['choice_id'])
    return True


def resolve_freidig_incident(season, incident, choice_id):
    event = season.get('freidig')
    active = event.get('incident') if event else None
    if not active or event['stages'] or active != incident or 'choice_id' in active:
        raise ValueError('Denne hendelsen er allerede besvart eller ikke aktiv.')
    _apply_incident_choice(event, choice_id)


def _apply_incident_choice(event, choice_id):
    incident = event['incident']
    choice = next((choice for choice in incident['event']['choices'] if choice['id'] == choice_id), None)
    if choice is None:
        raise ValueError('Ukjent hendelsesvalg.')
    changes = incident_runner_changes(event['runners'], incident['runner_ids'], choice['effects'])
    for runner in event['runners']:
        runner.update(changes.get(runner['id'], {}))
    incident.update(choice_id=choice_id, result=choice['result'])


def confirm_freidig(season, lineup):
    event = season['freidig']
    if event['stages']:
        raise ValueError('Uttaket er låst etter start.')
    eligible = {r['id'] for r in event['runners'] if r['active'] and r['club'] == 'NTNUI' and r.get('kitchen') == event['kitchen']}
    if len(lineup) != 3 or any(rid not in eligible for rid in lineup) or len(set(lineup)) != 3:
        raise ValueError('Velg tre forskjellige aktive løpere fra ditt o-kjøkken.')
    event['lineups'][event['kitchen']] = list(lineup)
    event['confirmed'] = True


def simulate_freidig_stage(season):
    event = season['freidig']
    if not event['confirmed']:
        raise ValueError('Bekreft uttaket først.')
    index = len(event['stages'])
    if index >= len(event['legs']):
        raise ValueError('Freidigstafetten er ferdig.')
    runners = {r['id']: r for r in event['runners']}
    for kitchen, lineup in event['lineups'].items():
        if len(lineup) != 3 or len(set(lineup)) != 3 or any(
                rid not in runners or not runners[rid]['active'] or runners[rid]['club'] != 'NTNUI'
                or runners[rid].get('kitchen') != kitchen for rid in lineup):
            raise ValueError('Hvert o-kjøkken trenger tre forskjellige aktive løpere. Start en ny sesong for eldre uttak med gjenbruk.')
    previous = {r['team']: r['total'] for r in event['stages'][-1]} if index else {}
    rows = []
    for kitchen, lineup in sorted(event['lineups'].items()):
        row = performance(runners[lineup[index]], event['legs'][index], season['seed'], ['freidig', index])
        row.update(team=kitchen, leg=index+1, total=previous.get(kitchen, 0)+row['seconds'])
        rows.append(row)
    event['stages'].append(ranked(rows, 'total'))
    return event['stages'][-1]


def load_freidig_legs():
    from .trials import load_trials
    legs = load_trials(Path(__file__).resolve().parent.parent / 'competitions' / 'freidig.json')
    if len(legs) != 3:
        raise ValueError('Freidigstafetten må ha tre etapper.')
    return legs
