"""Result-based manager analysis; exact skills remain in administration."""


def relay_analysis(event, relay_id):
    relay = event['relays'][relay_id]
    output = []
    if not relay['stages']:
        return output
    for team in relay['team_names']:
        history = [next(row for row in stage if row['team'] == team) for stage in relay['stages']]
        best = min(history, key=lambda row: (row['stage_rank'], row['seconds']/row['reference_seconds']))
        surprise = min(history, key=lambda row: row['seconds']-row['expected_seconds'])
        loss = max(history, key=lambda row: row['loss'])
        last = history[-1]
        output.append({'team':team, 'best_leg':best['leg'], 'best_runner':best['name'],
                       'best_stage_rank':best['stage_rank'], 'surprise_leg':surprise['leg'],
                       'surprise_seconds':surprise['expected_seconds']-surprise['seconds'],
                       'largest_loss_leg':loss['leg'], 'largest_loss_seconds':loss['loss'],
                       'places':[row['rank'] for row in history], 'total':last['total'],
                       'expected_total':last['expected_total'],
                       'performance_seconds':last['expected_total']-last['total'],
                       'major_errors':sum(row['mistakes'] for row in history)})
    return output


def runner_results(season, event, runner_id, *, include_freidig=False):
    """Observed trial and relay history only; no hidden skill ratings."""
    rows = []
    from .trials import trial_results_by_category
    for race in season['races']:
        for row in [r for rows in trial_results_by_category(race, season['runners']).values() for r in rows]:
            if row['id'] == runner_id:
                rows.append({'competition':race['name'], 'leg':'', 'rank':row['rank'], 'seconds':row['seconds'], 'loss':row['loss']})
    for relay_id, relay in (event or {}).get('relays', {}).items():
        for index, stage in enumerate(relay['stages'], 1):
            for row in stage:
                if row['id'] == runner_id and row['team'] in relay['team_names']:
                    rows.append({'competition':event['config']['relays'][relay_id]['name'], 'leg':index,
                                 'rank':row['stage_rank'], 'seconds':row['seconds'], 'loss':row['loss']})
    if include_freidig:
        for index, stage in enumerate(season.get('freidig', {}).get('stages', []), 1):
            for row in stage:
                if row['id'] == runner_id:
                    rank = 1 + sum(other['seconds'] < row['seconds'] for other in stage)
                    rows.append({'competition': 'Freidigstafetten', 'leg': index, 'rank': rank,
                                 'seconds': row['seconds'], 'loss': row['loss']})
    return rows


def event_results(event):
    """Export observed results without the hidden runner skill database."""
    from copy import deepcopy
    return {'event':deepcopy(event['config']['facts']), 'seed':event['seed'],
            'relays':{rid:{'name':event['config']['relays'][rid]['name'],
                           'pursuit_notice':event['config']['relays'][rid]['pursuit_model']['notice'],
                           'stages':deepcopy(relay['stages']), 'analysis':relay_analysis(event,rid)}
                      for rid,relay in event['relays'].items()}}


def solo_ntnui_leader(event, relay_id):
    relay = event['relays'][relay_id]
    if not relay['stages'] or len(relay['stages'][-1]) < 2:
        return False
    rows = sorted(relay['stages'][-1], key=lambda row: row['total'])
    return rows[0]['team'] in relay['team_names'] and rows[1]['total']-rows[0]['total'] > 30


def victory_diplomas(event, relay_id):
    from copy import deepcopy
    relay = event['relays'][relay_id]
    spec = event['config']['relays'][relay_id]
    if len(relay['stages']) != len(spec['legs']):
        return []
    final = relay['stages'][-1]
    winning_time = min(row['total'] for row in final)
    diplomas = []
    for winner in final:
        if winner['total'] != winning_time or winner['team'] not in relay['team_names']:
            continue
        others = [row['total'] for row in final if row['team'] != winner['team']]
        legs = []
        for leg, stage in zip(spec['legs'], relay['stages']):
            row = next(row for row in stage if row['team'] == winner['team'])
            legs.append({'number':leg['number'], 'km':leg['km'], 'light':leg['light'],
                         'runner':row['name'], 'seconds':row['seconds'], 'total':row['total'],
                         'stage_rank':row['stage_rank'], 'rank':row['rank']})
        diplomas.append({'event':event['config']['facts']['name'], 'relay':spec['name'],
                         'arena':event['config']['facts']['arena'], 'dates':event['config']['facts']['dates'],
                         'team':winner['team'], 'total':winner['total'],
                         'margin':min(others)-winning_time if others else 0, 'legs':deepcopy(legs)})
    return diplomas


def ultimate_champion_diploma(event):
    """Both completed relays must have an NTNUI winner in this event snapshot.

    Tied victories count, consistently with ordinary victory diplomas.
    Different NTNUI team numbers may win the two relays.
    """
    if not all(rid in event['relays'] and rid in event['config']['relays'] for rid in ('women', 'men')):
        return None
    winners = {rid: victory_diplomas(event, rid) for rid in ('women', 'men')}
    if not all(winners.values()):
        return None
    return {'event': event['config']['facts']['name'],
            'arena': event['config']['facts']['arena'],
            'dates': event['config']['facts']['dates'], 'winners': winners}
