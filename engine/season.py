from secrets import randbits
from .database import validate_roster
from .randomization import rng
from .trials import load_trials
from .incidents import load_incidents
from .freidig import load_freidig_legs

def new_season(roster, seed=None):
    """A fresh round gets OS entropy once; explicit seeds reproduce a round.

    All race draws still use local seeded generators. The stored seed survives
    reload/resume, while new games and resets get fresh draws.
    """
    if seed is None:
        # Stay exactly representable in the browser seed input.
        seed = randbits(52)
    runners = validate_roster(roster)
    for runner in runners:
        runner['form'] = round(max(-10, min(10, rng(seed, 'season', runner['id']).gauss(0, 3))), 2)
    return {'seed': int(seed), 'runners': runners, 'races': [], 'events': {},
            'trial_courses': load_trials(), 'freidig_legs': load_freidig_legs(), 'incident_pool': load_incidents(),
            'incident_history': [], 'pending_incident': None}


def season_score(season):
    """Integer points from 0 to 100, based on completed competitive relays.

    Each contested relay contributes equally. A team's percentage is the share
    of rivals it beat or tied in the final standings. Use the best own team
    in each 10MILA relay and the player's kitchen in Freidig. Skip solo fields.
    """
    scores = []

    def count_result(relay, legs, own_teams):
        if not legs or len(relay['stages']) != len(legs):
            return
        final = relay['stages'][-1]
        own_times = [row['total'] for row in final if row['team'] in own_teams]
        rivals = [row['total'] for row in final if row['team'] not in own_teams]
        if own_times and rivals:
            best = min(own_times)
            scores.append(sum(best <= rival for rival in rivals) / len(rivals))

    for event in season.get('events', {}).values():
        for relay_id, relay in event['relays'].items():
            count_result(relay, event['config']['relays'][relay_id]['legs'], relay['team_names'])
    freidig = season.get('freidig')
    if freidig:
        count_result(freidig, freidig['legs'], [freidig['kitchen']])
    return round(100 * sum(scores) / len(scores)) if scores else 0


def replay_season(previous, roster):
    """Start a fresh 10MILA season; the caller archives the previous snapshot."""
    return new_season(roster)
