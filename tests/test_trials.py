from engine.incidents import pending_incident, resolve_incident
import copy
import json
from pathlib import Path
import tempfile
import unittest
from engine import examples, new_season, simulate_trial
from engine.trials import load_trials, trial_schedule, trial_results_by_category
from engine.analysis import comparison



def simulate_trial_with_choice(season):
    race = simulate_trial(season)
    incident = pending_incident(season)
    if incident:
        resolve_incident(season, incident['after_trial'], incident['event']['choices'][0]['id'])
    return race


class TrialTests(unittest.TestCase):
    def test_five_trials_and_class_rankings(self):
        season=new_season(examples(),123)
        self.assertEqual(len(trial_schedule(season)),5)
        for _ in range(5):
            race=simulate_trial_with_choice(season)
            original=copy.deepcopy(race)
            groups=trial_results_by_category(race,season['runners'])
            self.assertEqual(set(groups),{'dame','herre'})
            for rows in groups.values():
                self.assertEqual(rows[0]['rank'],1)
                self.assertEqual(rows[0]['behind'],0)
                for row in rows:
                    self.assertEqual(row['behind'],row['seconds']-rows[0]['seconds'])
            self.assertEqual(race,original)
        with self.assertRaises(ValueError):simulate_trial_with_choice(season)
        self.assertTrue(all(r['starts']==5 for r in comparison(season)))

    def test_custom_names_distances_and_snapshot(self):
        season=new_season(examples(),123)
        season['trial_courses']=[{'name':'Mitt nattlop','terrain':'night','km':8.2,'minutes':51}]
        race=simulate_trial_with_choice(season)
        self.assertEqual((race['name'],race['terrain'],race['km'],race['minutes']),('Mitt nattlop','night',8.2,51))
        self.assertNotIn('results',season['trial_courses'][0])
        legacy=new_season(examples(),123)
        del legacy['trial_courses']
        self.assertEqual(len(trial_schedule(legacy)),3)

    def test_invalid_trial_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'trials.json'
            for data in [[],[{'name':'X','terrain':'unknown','km':1,'minutes':10}],[{'name':'X','terrain':'night','km':-1,'minutes':10}]]:
                path.write_text(json.dumps(data),encoding='utf-8')
                with self.assertRaises(ValueError):load_trials(path)
