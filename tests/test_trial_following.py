import unittest
from unittest.mock import patch

from engine import examples, new_season, simulate_trial
from engine.racing import performance, trial_performance
from engine.randomization import rng


class TrialFollowingTests(unittest.TestCase):
    def test_probability_boundary_and_bonus(self):
        runner = examples()[0]
        course = {'terrain': 'middle', 'minutes': 35}
        for draw, bonus in [(0.0, 120), (0.029999, 120), (0.03, 0), (0.99, 0)]:
            with self.subTest(draw=draw):
                with patch('engine.racing.performance', return_value={'seconds': 1000}), patch('engine.racing.rng') as random_source:
                    random_source.return_value.random.return_value = draw
                    result = trial_performance(runner, course, 123, 'trial-0')
                    self.assertEqual(result['seconds'], 1000 - bonus)
                    self.assertEqual(result['following_bonus'], bonus)
                    random_source.assert_called_once_with(123, 'trial-0', runner['id'], 'following')

    def test_time_stays_positive(self):
        with patch('engine.racing.performance', return_value={'seconds': 90}), patch('engine.racing.rng') as random_source:
            random_source.return_value.random.return_value = 0
            result = trial_performance(examples()[0], {}, 123, 'trial-0')
            self.assertEqual(result, {'seconds': 1, 'following_bonus': 89})

    def test_trial_integration_and_reproducibility(self):
        season = new_season(examples(), 123)
        race = simulate_trial(season)
        self.assertEqual(race, simulate_trial(new_season(examples(), 123)))
        runners = {r['id']: r for r in season['runners']}
        for result in race['results']:
            baseline = performance(runners[result['id']], race, 123, 'trial-0')
            bonus = 120 if rng(123, 'trial-0', result['id'], 'following').random() < .03 else 0
            self.assertEqual(result['seconds'], baseline['seconds'] - bonus)
            self.assertNotIn('following_bonus', baseline)
        self.assertEqual([r['seconds'] for r in race['results']], sorted(r['seconds'] for r in race['results']))
        self.assertTrue(all(r['behind'] == r['seconds'] - race['results'][0]['seconds'] for r in race['results']))
