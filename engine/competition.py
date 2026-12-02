"""Competition configuration, snapshots and wall-clock helpers (no UI)."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path

from .database import validate_roster
from .models import SKILLS
from .competition_dynamics import opponent_roster, validate_dynamics

DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / 'competitions' / '10mila_2027.json'


def load_competition(path=DEFAULT_CONFIG):
    config = json.loads(Path(path).read_text(encoding='utf-8'))
    validate_competition(config)
    return config


def validate_competition(config):
    """Check editable definitions without embedding particular relay lengths."""
    simulation = config['simulation']
    if simulation.get('dynamics'):
        validate_dynamics(simulation['dynamics'])
    if not config['relays']:
        raise ValueError('Arrangementet mangler stafetter.')
    origin = datetime.fromisoformat(config['facts']['clock_origin'])
    if origin.tzinfo is None:
        raise ValueError('Klokkeslett trenger tidssone.')
    for weights in simulation['skill_profiles'].values():
        if not weights or set(weights) - set(SKILLS) or any(v < 0 for v in weights.values()) or sum(weights.values()) <= 0:
            raise ValueError('Ugyldige ferdighetsvekter.')
    for terrain in simulation['terrain_profiles'].values():
        if any(not 0 <= terrain[key] <= 1 for key in ('runnability', 'technical', 'visibility', 'physical', 'night', 'coastal', 'error_risk')):
            raise ValueError('Terrengverdier må være mellom 0 og 1.')
    if not isinstance(simulation['fork_variants'], int) or simulation['fork_variants'] < 1:
        raise ValueError('Antall gaflingsvarianter må være positivt.')
    if not 0 <= simulation['pack_strength'] <= 1 or not 0 <= simulation['pack_max_fraction'] < 1:
        raise ValueError('Ugyldig klyngemodell.')
    for rid, relay in config['relays'].items():
        start = datetime.fromisoformat(relay['start'])
        pursuit = datetime.fromisoformat(relay['pursuit_at'])
        if start.tzinfo is None or pursuit.tzinfo is None or pursuit < start:
            raise ValueError('Ugyldig tidsplan.')
        if not relay['legs']:
            raise ValueError('Stafetten mangler etapper.')
        for number, leg in enumerate(relay['legs'], 1):
            if leg['number'] != number or leg['minutes'] <= 0 or leg['km'] <= 0:
                raise ValueError('Ugyldig etapperekkefølge eller lengde.')
            if not isinstance(leg['forked'], bool) or not isinstance(leg['pursuit'], bool):
                raise ValueError('Gafling og jaktstart må være boolske verdier.')
            if leg['profile'] not in simulation['skill_profiles'] or leg['terrain_profile'] not in simulation['terrain_profiles']:
                raise ValueError('Etappen viser til en ukjent profil.')


def clock_seconds(event, value):
    """Integer seconds since the event's timezone-aware clock origin."""
    facts = event['config']['facts']
    return int((datetime.fromisoformat(value) - datetime.fromisoformat(facts['clock_origin'])).total_seconds())


def clock_text(event, seconds):
    origin = datetime.fromisoformat(event['config']['facts']['clock_origin'])
    return (origin + timedelta(seconds=seconds)).strftime('%d.%m %H:%M:%S')


def create_event(season, config=None):
    config = deepcopy(config if config is not None else load_competition())
    validate_competition(config)
    event = {'id': config['id'], 'seed': season['seed'], 'config': config,
             'runners': validate_roster(season['runners']), 'relays': {}}
    for rid, specification in config['relays'].items():
        opponents = {}
        for index, team in enumerate(config['simulation']['opponents']):
            opponents[team['name']] = opponent_roster(specification, config['simulation'], event['seed'], rid, index, team)
        event['relays'][rid] = {'team_names': ['NTNUI 1'], 'lineup': {}, 'draft': {},
                                'confirmed': False, 'stages': [], 'opponents': opponents}
    return event


def ensure_event(season):
    events = season.setdefault('events', {})
    config_id = '10mila_2027'
    if config_id not in events:
        events[config_id] = create_event(season)
    event = events[config_id]
    # Update only unstarted selections from saves made before category separation.
    # Started relays retain their historical snapshot and results.
    if 'selection_revision' not in event['config']['rules']:
        current = load_competition()
        runners = {runner['id']: runner for runner in event['runners']}
        for rid, relay in event['relays'].items():
            if relay['stages']:
                continue
            categories = current['relays'][rid]['eligible_categories']
            event['config']['relays'][rid]['eligible_categories'] = list(categories)
            invalid = lambda runner_id: runner_id is not None and (runner_id not in runners or (categories and runners[runner_id]['category'] not in categories))
            if any(invalid(runner_id) for ids in relay['lineup'].values() for runner_id in ids):
                relay['confirmed'] = False
                if not relay['draft']:
                    relay['draft'] = deepcopy(relay['lineup'])
                relay['lineup'] = {}
            relay['draft'] = {team:[None if invalid(runner_id) else runner_id for runner_id in ids] for team,ids in relay['draft'].items()}
        event['config']['rules']['selection_revision'] = current['rules']['selection_revision']
    return event


def configure_teams(event, relay_id, count):
    relay = event['relays'][relay_id]
    if relay['stages']:
        raise ValueError('Antall lag kan ikke endres etter start.')
    if isinstance(count, bool) or not isinstance(count, (int, float)) or not count >= 1 or count != int(count):
        raise ValueError('Velg et positivt heltall for antall lag.')
    count = int(count)
    spec = event['config']['relays'][relay_id]
    club = event['config']['rules']['club']
    eligible = [r for r in event['runners'] if r['active'] and r['club'] == club and (not spec['eligible_categories'] or r['category'] in spec['eligible_categories'])]
    if count * len(spec['legs']) > len(eligible):
        raise ValueError('Ikke nok kvalifiserte løpere til antall lag.')
    relay['team_names'] = [f'{club} {i+1}' for i in range(count)]
    relay['draft'] = {team: relay['draft'].get(team, relay['lineup'].get(team, [None]*len(spec['legs']))) for team in relay['team_names']}
    relay['lineup'] = {}
    relay['confirmed'] = False
