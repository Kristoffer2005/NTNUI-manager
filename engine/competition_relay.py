"""Stage-by-stage relay engine using configuration rather than event names."""
from .competition import clock_seconds
from .competition_racing import profile_performance, apply_pack_effects
from .competition_selection import selection_report, validate_cross_entry_start
from .racing import ranked


def next_start_times(event, relay_id):
    relay = event['relays'][relay_id]
    spec = event['config']['relays'][relay_id]
    index = len(relay['stages'])
    if index >= len(spec['legs']):
        raise ValueError('Stafetten er ferdig.')
    teams = relay['team_names'] + list(relay['opponents'])
    if not index:
        return {team: clock_seconds(event, spec['start']) for team in teams}
    previous = {row['team']: row for row in relay['stages'][-1]}
    leg = spec['legs'][index]
    if not leg['pursuit']:
        return {team: previous[team]['actual_finish'] for team in teams}
    policy = spec['pursuit_model']['policy']
    if policy != 'gap_preserving':
        raise ValueError('Jaktstartprosedyren er uavklart. Velg en støttet, tydelig merket spillmodell i konfigurasjonen.')
    anchor = clock_seconds(event, spec['pursuit_at'])
    best = min(row['total'] for row in previous.values())
    return {team: max(previous[team]['actual_finish'], anchor+previous[team]['total']-best) for team in teams}


def simulate_event_stage(season, event, relay_id):
    relay = event['relays'][relay_id]
    spec = event['config']['relays'][relay_id]
    if not relay['confirmed']:
        raise ValueError('Bekreft uttaket først.')
    report = selection_report(season, event, relay_id, relay['lineup'])
    if report['errors']:
        raise ValueError('\n'.join(report['errors']))
    starts = next_start_times(event, relay_id)
    index = len(relay['stages'])
    leg = spec['legs'][index]
    runners = {runner['id']: runner for runner in event['runners']}
    teams = {team: runners[relay['lineup'][team][index]] for team in relay['team_names']}
    # Check all player entries before any result is appended (failure is atomic).
    for team, runner in teams.items():
        validate_cross_entry_start(event, relay_id, runner['id'], starts[team])
    teams.update({team: roster[index] for team, roster in relay['opponents'].items()})
    previous = {row['team']: row for row in relay['stages'][-1]} if index else {}
    rows = []
    for team, runner in teams.items():
        result = profile_performance(runner, leg, event['config']['simulation'], event['seed'], [event['id'], relay_id, index])
        result['team'] = team
        rows.append(result)
    apply_pack_effects(rows, starts, event['config']['simulation'])
    stage_ranks = {row['team']: row['rank'] for row in ranked([dict(row) for row in rows])}
    for row in rows:
        before = previous.get(row['team'], {})
        row.update(total=before.get('total', 0)+row['seconds'],
                   expected_total=before.get('expected_total', 0)+row['expected_seconds'],
                   actual_start=starts[row['team']], actual_finish=starts[row['team']]+row['seconds'],
                   stage_rank=stage_ranks[row['team']], leg=index+1,
                   start_type='jaktstart (spillmodell)' if leg['pursuit'] else 'fellesstart' if not index else 'veksling')
    rows = ranked(rows, 'total')
    for row in rows:
        row['places_change'] = previous[row['team']]['rank']-row['rank'] if index else 0
        events = []
        dynamics = event['config']['simulation'].get('dynamics')
        if dynamics:
            delta = row['expected_seconds']-row['seconds']
            row['performance_delta_seconds'] = delta
            threshold = max(dynamics['comment_min_seconds'],round(row['reference_seconds']*dynamics['comment_fraction']))
            if delta >= threshold:
                events.append(f'Sterk overprestasjon: {delta} sekunder raskere enn modellforventningen.')
            elif delta <= -threshold:
                events.append(f'Under forventning: {-delta} sekunder langsommere enn modellforventningen.')
        if row['loss'] >= 90:
            events.append(f"Større orienteringsfeil: {row['loss']} sekunder tapt.")
        elif row['stage_rank'] == 1:
            events.append('Raskest på etappen.')
        if row['places_change'] > 0:
            events.append(f"Avanserer {row['places_change']} plasser.")
        elif row['places_change'] < 0:
            events.append(f"Faller {-row['places_change']} plasser.")
        if row['following_gain']:
            events.append(f"Klyngeløping: {row['following_gain']} sekunder spart.")
        if not events:
            events.append(f"Etappeplass {row['stage_rank']}, sammenlagt {row['rank']}.")
        row['events'] = events
        row['comment'] = f"{row['team']}: " + ' '.join(events)
    # Result clocks and race time are separate: a restart wait is never added to total.
    relay['stages'].append(rows)
    return rows
