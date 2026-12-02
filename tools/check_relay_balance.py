"""Reproducible synthetic balance comparison. Run python -m tools.check_relay_balance."""
import argparse
from copy import deepcopy
from dataclasses import asdict
import json
from statistics import mean, pstdev

from engine.incidents import pending_incident, resolve_incident
from engine import Runner, SKILLS, new_season, simulate_trial
from engine.competition import create_event, configure_teams, load_competition
from engine.competition_selection import confirm_event_lineup
from engine.competition_relay import simulate_event_stage


def compare_balance(seeds=60):
    if seeds < 1:
        raise ValueError('At least one seed is required.')
    config = load_competition()
    roster = [asdict(Runner(str(i),f'Fiktiv loper {i}',category='dame' if i<42 else 'herre',
                           **{skill:60+(i*7)%35 for skill in SKILLS})) for i in range(102)]
    result = {}
    for version in ('legacy','dynamic'):
        definition = deepcopy(config)
        if version == 'legacy': definition['simulation'].pop('dynamics',None)
        exchanges, deviations, leader_changes = [], [], []
        favorite_wins = 0
        upper_half_wins = 0
        ranked_teams=sorted(config['simulation']['opponents'],key=lambda t:t['level'],reverse=True)
        upper_half={t['name'] for t in ranked_teams[:max(1,len(ranked_teams)//2)]}
        favorites = {team['name'] for team in config['simulation']['opponents'][:2]}
        for seed in range(seeds):
            season = new_season(roster,seed)
            for _ in range(5):
                simulate_trial(season)
                incident = pending_incident(season)
                if incident:
                    resolve_incident(season, incident['after_trial'], incident['event']['choices'][0]['id'])
            event = create_event(season,definition)
            configure_teams(event,'men',1)
            confirm_event_lineup(season,event,'men',{'NTNUI 1':[str(i) for i in range(42,52)]})
            changes, leaders, previous = 0, 0, None
            for _ in definition['relays']['men']['legs']:
                rows = simulate_event_stage(season,event,'men')
                changes += sum(abs(row['places_change']) for row in rows)/2
                leaders += int(previous is not None and rows[0]['team'] != previous)
                previous = rows[0]['team']
                deviations.extend(row['clean_seconds']-row['expected_seconds'] for row in rows)
            exchanges.append(changes)
            leader_changes.append(leaders)
            favorite_wins += rows[0]['team'] in favorites
            upper_half_wins += rows[0]['team'] in upper_half
        result[version] = {'seeds':seeds, 'rank_exchange_measure':round(mean(exchanges),2),
                           'leader_changes':round(mean(leader_changes),2),
                           'clean_deviation_std_seconds':round(pstdev(deviations),1),
                           'favorite_wins':favorite_wins, 'upper_half_wins':upper_half_wins}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeds',type=int,default=60)
    print(json.dumps(compare_balance(parser.parse_args().seeds),indent=2))
