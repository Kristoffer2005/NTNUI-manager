from engine.incidents import pending_incident, resolve_incident
import copy
import tempfile
import unittest
from pathlib import Path
from engine import *
from engine.season import replay_season
from engine.storage import PlayerStore
from dataclasses import asdict


def simulate_trial_with_choice(season):
    race = simulate_trial(season)
    incident = pending_incident(season)
    if incident:
        resolve_incident(season, incident['after_trial'], incident['event']['choices'][0]['id'])
    return race


class EngineTests(unittest.TestCase):
    def season(self):
        season = new_season(examples(), 123)
        for _ in range(5): simulate_trial_with_choice(season)
        return season

    def test_seed_and_sorting(self):
        a, b = self.season(), self.season()
        self.assertEqual(a, b)
        for race in a['races']:
            times = [r['seconds'] for r in race['results']]
            self.assertEqual(times, sorted(times))
            self.assertTrue(all(r['behind']==r['seconds']-times[0] for r in race['results']))

    def test_storage(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'test.sqlite3'
            store = Store(path)
            s = self.season()
            store.put('season', s)
            self.assertEqual(Store(path).get('season'), s)

    def test_player_isolation_resume_and_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'players.sqlite3'
            database = Store(path)
            database.put('season', self.season())  # Legacy save is not inherited.
            first = PlayerStore(database, 'first')
            initial = first.get('season')
            progressed = first.get('season')
            simulate_trial_with_choice(progressed)
            first.put('season', progressed)
            second = PlayerStore(database, 'second')
            self.assertNotEqual(second.get('season')['seed'], initial['seed'])
            self.assertEqual(second.get('season')['races'], [])
            self.assertEqual(PlayerStore(Store(path), 'first').get('season'), progressed)
            changed_roster = first.get('roster')
            changed_roster[0]['name'] = 'Endret navn'
            first.put('roster', changed_roster)
            first.put('archive', [progressed])
            second.put('season', progressed)
            first.reset()
            restored = PlayerStore(Store(path), 'first')
            self.assertNotEqual(restored.get('season')['seed'], initial['seed'])
            self.assertEqual(restored.get('season'), new_season(examples(), restored.get('season')['seed']))
            self.assertEqual(restored.get('roster'), examples())
            self.assertEqual(restored.get('archive'), [])
            self.assertEqual(second.get('season'), progressed)
            self.assertNotEqual(database.get('season'), initial)

    def test_skill_advantage(self):
        strong = asdict(Runner('strong', 'Strong', **{k:90 for k in SKILLS}))
        weak = asdict(Runner('weak', 'Weak', **{k:55 for k in SKILLS}))
        course = {'terrain':'middle', 'minutes':35}
        fast = [performance(strong, course, seed, 'test')['seconds'] for seed in range(500)]
        slow = [performance(weak, course, seed, 'test')['seconds'] for seed in range(500)]
        self.assertLess(sum(fast)/500, .9*sum(slow)/500)

    def test_replay_archives_without_mutating_previous(self):
        previous = self.season()
        snapshot = copy.deepcopy(previous)
        updated = replay_season(previous, examples())
        self.assertNotEqual(updated['seed'], previous['seed'])
        self.assertEqual(updated['races'], [])
        self.assertEqual(updated['events'], {})
        self.assertFalse({'legs', 'stages', 'lineup', 'confirmed', 'team_names'} & updated.keys())
        self.assertEqual(previous, snapshot)

    def test_invalid_roster(self):
        with self.assertRaises(ValueError): validate_roster([asdict(Runner('a','A')), asdict(Runner('a','B'))])
        with self.assertRaises(ValueError): Runner('a','A', running=101)

    def test_fresh_rounds_redraw_same_runner_and_explicit_seed_reproduces(self):
        from engine.competition import create_event
        from engine.competition_racing import profile_performance
        from unittest.mock import patch
        with patch('engine.season.randbits', side_effect=range(40)):
            rounds = [new_season(examples()) for _ in range(40)]
        self.assertEqual(len({s['seed'] for s in rounds}), len(rounds))
        results = []
        for season in rounds:
            event = create_event(season)
            leg = event['config']['relays']['men']['legs'][0]
            runner = season['runners'][0]
            result = profile_performance(runner, leg, event['config']['simulation'],season['seed'],'repeat-stage')
            self.assertEqual(result,profile_performance(runner, leg,event['config']['simulation'],season['seed'],'repeat-stage'))
            results.append(result)
        self.assertGreater(len({r['seconds'] for r in results}), 10)
        self.assertGreater(len({r['loss'] for r in results}), 1)
        self.assertTrue(any(r['mistakes'] == 0 for r in results))
        self.assertEqual(new_season(examples(),123),new_season(examples(),123))

if __name__ == '__main__': unittest.main()

