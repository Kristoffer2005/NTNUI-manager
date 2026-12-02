"""Manual selection rules and actual-time checks across relay competitions."""
from copy import deepcopy
from .trials import trial_schedule


def runner_appearance(event, relay_id, runner_id):
    for stage in event['relays'][relay_id]['stages']:
        for row in stage:
            if row['id'] == runner_id and row['team'] in event['relays'][relay_id]['team_names']:
                return row
    return None


def _assignments(lineup):
    return {runner_id for ids in lineup.values() for runner_id in ids if runner_id is not None}


def cross_entry_report(event, relay_id, lineup):
    rule = event['config']['rules'].get('cross_entry')
    errors, warnings = [], []
    if not rule:
        return errors, warnings
    first, second = rule['first'], rule['second']
    if relay_id not in (first, second):
        return errors, warnings
    other = second if relay_id == first else first
    overlap = _assignments(lineup) & _assignments(event['relays'][other]['lineup'])
    names = {r['id']: r['name'] for r in event['runners']}
    for runner_id in sorted(overlap):
        early = runner_appearance(event, first, runner_id)
        late = runner_appearance(event, second, runner_id)
        if late and not early:
            errors.append(f'{names[runner_id]} har allerede løpt den andre stafetten. Påkrevd rekkefølge er brutt.')
        elif early and late:
            if early['actual_finish'] + rule['minimum_gap_seconds'] > late['actual_start']:
                errors.append(f'{names[runner_id]} har overlappende deltakelse.')
        else:
            warnings.append(f'{names[runner_id]}: dobbel deltakelse er foreløpig. Faktisk sluttid i første stafett og starttid i andre kontrolleres før etappen kan simuleres.')
    return errors, warnings


def selection_report(season, event, relay_id, lineup):
    relay = event['relays'][relay_id]
    spec = event['config']['relays'][relay_id]
    errors, warnings = [], []
    required = len(trial_schedule(season)) if event['config']['rules'].get('requires_trials', 0) else 0
    if len(season['races']) < required:
        errors.append(f'Gjennomfør {required} uttaksløp først.')
    if set(lineup) != set(relay['team_names']):
        errors.append('Uttaket må inneholde nøyaktig de påmeldte lagene.')
    runners = {r['id']: r for r in event['runners']}
    used = set()
    for team in relay['team_names']:
        ids = lineup.get(team, [])
        if len(ids) != len(spec['legs']):
            errors.append(f"{team} må ha {len(spec['legs'])} løpere.")
        for number, runner_id in enumerate(ids, 1):
            if runner_id is None:
                errors.append(f'{team}, etappe {number}: velg en løper.')
                continue
            runner = runners.get(runner_id)
            if runner is None or not runner['active'] or runner['club'] != event['config']['rules']['club']:
                errors.append(f'{team}, etappe {number}: velg en aktiv løper fra riktig klubb.')
                continue
            if runner_id in used:
                errors.append(f"{runner['name']} er brukt flere ganger i samme stafett.")
            used.add(runner_id)
            if spec['eligible_categories'] and runner['category'] not in spec['eligible_categories']:
                errors.append(f"{runner['name']} er ikke kvalifisert for {spec['name']}.")
    cross_errors, warnings = cross_entry_report(event, relay_id, lineup)
    return {'errors': errors + cross_errors, 'warnings': warnings}


def confirm_event_lineup(season, event, relay_id, lineup):
    relay = event['relays'][relay_id]
    if relay['stages']:
        raise ValueError('Stafetten har allerede startet.')
    report = selection_report(season, event, relay_id, lineup)
    if report['errors']:
        raise ValueError('\n'.join(report['errors']))
    relay['lineup'] = deepcopy(lineup)
    relay['draft'] = deepcopy(lineup)
    relay['confirmed'] = True
    return report['warnings']


def validate_cross_entry_start(event, relay_id, runner_id, start):
    """Never infer that an unobserved double entry is safe.

    Simulation click order need not match calendar order; recorded clock times do.
    Before the second appearance, the first appearance must have been simulated.
    """
    rule = event['config']['rules'].get('cross_entry')
    if not rule:
        return
    first, second = rule['first'], rule['second']
    if relay_id == second:
        if runner_id not in _assignments(event['relays'][first]['lineup']):
            return
        appearance = runner_appearance(event, first, runner_id)
        if appearance is None:
            raise ValueError('Dobbel deltakelse er uavklart: simuler løperens etappe i første stafett først, eller endre uttaket.')
        if appearance['actual_finish'] + rule['minimum_gap_seconds'] > start:
            raise ValueError('Dobbel deltakelse overlapper i tid. Endre uttaket før stafettstart.')
    elif relay_id == first and runner_appearance(event, second, runner_id) is not None:
        raise ValueError('Løperen kan ikke delta i første stafett etter å ha løpt den andre.')


def draft_lineup(event, relay_id):
    relay = event['relays'][relay_id]
    count = len(event['config']['relays'][relay_id]['legs'])
    return {team: list(relay['draft'].get(team, relay['lineup'].get(team, [None]*count))) for team in relay['team_names']}


def save_draft(event, relay_id, lineup):
    relay = event['relays'][relay_id]
    if relay['stages']:
        raise ValueError('Uttaket er låst etter stafettstart.')
    if set(lineup) != set(relay['team_names']) or any(len(ids) != len(event['config']['relays'][relay_id]['legs']) for ids in lineup.values()):
        raise ValueError('Ugyldig uttaksutkast.')
    relay['draft'] = deepcopy(lineup)
    relay['confirmed'] = False
    relay['lineup'] = {}


def assign_runner(event, relay_id, team, index, runner_id):
    lineup = draft_lineup(event, relay_id)
    lineup[team][index] = runner_id
    save_draft(event, relay_id, lineup)


def swap_runners(event, relay_id, first, second):
    lineup = draft_lineup(event, relay_id)
    a, i = first
    b, j = second
    lineup[a][i], lineup[b][j] = lineup[b][j], lineup[a][i]
    save_draft(event, relay_id, lineup)
