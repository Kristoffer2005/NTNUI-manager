import copy
from pathlib import Path
import tempfile
import unittest
from engine import examples, new_season, simulate_trial, performance, Store
from engine.competition import ensure_event
from engine.competition_racing import profile_performance
from engine.incidents import LIMITS, load_incidents, validate_incidents, pending_incident, draw_incident, resolve_incident

class IncidentTests(unittest.TestCase):
    def choose(self, season):
        incident = pending_incident(season)
        return resolve_incident(season, incident['after_trial'], incident['event']['choices'][0]['id'])

    def test_block_resume_and_exactly_once(self):
        season = new_season(examples(),10)
        simulate_trial(season)
        before = copy.deepcopy(season)
        with self.assertRaises(ValueError): simulate_trial(season)
        self.assertEqual(season,before)
        self.assertEqual(draw_incident(season),before['pending_incident'])
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder)/'test.sqlite3')
            store.put('season',season)
            season = Store(Path(folder)/'test.sqlite3').get('season')
        self.assertEqual(season,before)
        with self.assertRaises(ValueError): resolve_incident(season,1,'unknown')
        self.assertEqual(season,before)
        entry = self.choose(season)
        resolved = copy.deepcopy(season)
        with self.assertRaises(ValueError): resolve_incident(season,1,entry['choice_id'])
        self.assertEqual(season,resolved)
        self.assertEqual(season['races'],before['races'])
        self.assertIsNone(draw_incident(season))
        simulate_trial(season)
        with self.assertRaises(ValueError): resolve_incident(season,1,entry['choice_id'])

    def test_schedule_reproduction_variation_and_no_repeats(self):
        runs=[]
        for seed in (123,123,124,125,126):
            season=new_season(examples(),seed)
            for after_trial in range(1, 6):
                simulate_trial(season)
                self.assertEqual(pending_incident(season)['after_trial'], after_trial)
                self.choose(season)
            ids=[e['event']['id'] for e in season['incident_history']]
            self.assertEqual(len(ids),len(set(ids)))
            runs.append(season)
        self.assertEqual(runs[0],runs[1])
        self.assertGreater(len({tuple(e['event']['id'] for e in s['incident_history']) for s in runs}),1)

    def test_effects_targets_clamps_and_relay(self):
        season=new_season(examples(),4)
        runner=season['runners'][0]
        runner['night']=75.123
        event=ensure_event(season)
        original=copy.deepcopy(season['runners'])
        course={'terrain':'middle','minutes':35}
        before=performance(runner,course,4,'comparison')['seconds']
        definition=copy.deepcopy(season['incident_pool'][0])
        definition['choices'][0]['effects']={'form':30,'fatigue':100,'confidence':100,'night':0}
        season['pending_incident']={'after_trial':1,'event':definition,'runner_ids':[runner['id']],'target_name':runner['name']}
        resolve_incident(season,1,definition['choices'][0]['id'])
        self.assertEqual((runner['form'],runner['fatigue'],runner['confidence']),(15,100,100))
        self.assertEqual(runner['night'],original[0]['night'])
        self.assertEqual(season['runners'][1:],original[1:])
        self.assertEqual(next(r for r in event['runners'] if r['id']==runner['id']),runner)
        self.assertLess(performance(runner,course,4,'comparison')['seconds'],before)
        season['pending_incident']={'after_trial':2,'event':definition,'runner_ids':[runner['id']],'target_name':runner['name']}
        definition['choices'][0]['effects']={'form':-30,'fatigue':-100,'confidence':-100}
        resolve_incident(season,2,definition['choices'][0]['id'])
        self.assertEqual((runner['form'],runner['fatigue'],runner['confidence']),(-15,0,0))

    def test_azagrans_rev_builds_overskudd_for_trials_and_relay(self):
        season = new_season(examples(), 2026)
        relay = ensure_event(season)
        rev = next(event for event in season['incident_pool'] if event['id'] == 'reven')
        season['incident_pool'] = [rev]
        simulate_trial(season)
        incident = pending_incident(season)
        [runner_id] = incident['runner_ids']
        control = copy.deepcopy(season)
        control['pending_incident'] = None
        control['incident_pool'] = []

        resolve_incident(season, incident['after_trial'], 'rev_4')
        self.assertEqual(season['races'], control['races'])
        self.assertEqual({runner['id']: runner['fatigue'] for runner in season['runners']},
                         {runner['id']: -50 if runner['id'] == runner_id else 0 for runner in control['runners']})

        before = next(row for row in simulate_trial(control)['results'] if row['id'] == runner_id)
        after = next(row for row in simulate_trial(season)['results'] if row['id'] == runner_id)
        self.assertEqual(before['seconds'] - after['seconds'], 36)

        runner = next(runner for runner in relay['runners'] if runner['id'] == runner_id)
        self.assertEqual(runner['fatigue'], -50)
        leg = relay['config']['relays']['women']['legs'][0]
        simulation = relay['config']['simulation']
        baseline = profile_performance(dict(runner, fatigue=0), leg, simulation, 2026, 'relay-check')
        boosted = profile_performance(runner, leg, simulation, 2026, 'relay-check')
        self.assertLess(boosted['seconds'], baseline['seconds'])

    def test_team_excludes_inactive_and_other_clubs_and_repeats_when_exhausted(self):
        season=new_season(examples(),7)
        season['runners'][0]['active']=False
        season['runners'][1]['club']='Fiktiv motstander'
        definition=copy.deepcopy(season['incident_pool'][0])
        definition['target']='team'
        season['incident_pool']=[definition]
        original=copy.deepcopy(season['runners'])
        for _ in range(3):
            simulate_trial(season)
            self.assertEqual(set(pending_incident(season)['runner_ids']),{r['id'] for r in season['runners'][2:]})
            self.choose(season)
        self.assertEqual(season['runners'][:2],original[:2])
        self.assertEqual(len(season['incident_history']),3)

    def test_legacy_single_race_and_snapshot(self):
        season=new_season(examples(),8)
        season.pop('incident_pool')
        for _ in range(5): simulate_trial(season)
        self.assertIsNone(pending_incident(season))
        season=new_season(examples(),8)
        season['trial_courses']=season['trial_courses'][:1]
        simulate_trial(season)
        self.assertEqual(pending_incident(season)['after_trial'], 1)
        pool=load_incidents()
        pool[0]['title']='Edited'
        self.assertNotEqual(season['incident_pool'][0]['title'],'Edited')

    def test_validation(self):
        pool=load_incidents()
        self.assertGreaterEqual(len(pool),10)
        invalid=[[],[None],pool+[pool[0]]]
        for key,value in [('target','unknown'),('weight',0),('weight',float('nan')),('choices',[])]:
            changed=copy.deepcopy(pool); changed[0][key]=value; invalid.append(changed)
        for effects in ({'stability':1},{'form':float('inf')},{'confidence':True},{'fatigue':101}):
            changed=copy.deepcopy(pool); changed[0]['choices'][0]['effects']=effects; invalid.append(changed)
        for data in invalid:
            with self.assertRaises(ValueError): validate_incidents(data)

    def test_pair_draw_reproducible_distinct_eligible_and_effects(self):
        a=new_season(examples(),27)
        pair=next(e for e in load_incidents() if e['target']=='pair')
        a['incident_pool']=[pair]
        a['runners'][0]['active']=False
        a['runners'][1]['club']='Fiktiv annen klubb'
        b=copy.deepcopy(a)
        simulate_trial(a)
        simulate_trial(b)
        self.assertEqual(a,b)
        incident=pending_incident(a)
        self.assertEqual(len(set(incident['runner_ids'])),2)
        eligible={r['id'] for r in a['runners'][2:]}
        self.assertTrue(set(incident['runner_ids']) <= eligible)
        before=copy.deepcopy(a['runners'])
        choice=incident['event']['choices'][0]
        self.choose(a)
        for old,new in zip(before,a['runners']):
            if old['id'] in incident['runner_ids']:
                for key,delta in choice['effects'].items():
                    low, high = LIMITS[key]
                    self.assertEqual(new[key],round(max(low,min(high,old[key]+delta)),2))
            else:
                self.assertEqual(old,new)

    def test_pair_with_one_runner_is_skipped(self):
        season=new_season(examples(),27)
        pair=next(e for e in load_incidents() if e['target']=='pair')
        season['runners']=season['runners'][:1]
        season['incident_pool']=[pair]
        simulate_trial(season)
        self.assertIsNone(pending_incident(season))
        single=next(e for e in load_incidents() if e['target']=='runner')
        season['incident_pool']=[pair,single]
        simulate_trial(season)
        self.assertEqual(pending_incident(season)['event']['target'],'runner')

    def test_skill_effects_targets_bounds_snapshot_and_performance(self):
        for target in ('runner','pair','team'):
            with self.subTest(target=target):
                season=new_season(examples(),28)
                definition=copy.deepcopy(season['incident_pool'][0])
                definition['target']=target
                definition['choices'][0]['effects']={'running':100,'sprint':100,'technique':100,'night':100}
                season['incident_pool']=validate_incidents([definition])
                relay=ensure_event(season)
                simulate_trial(season)
                original=copy.deepcopy(season)
                targets=set(pending_incident(season)['runner_ids'])
                self.choose(season)
                for before,after in zip(original['runners'],season['runners']):
                    if after['id'] in targets:
                        self.assertEqual((after['running'],after['sprint'],after['technique'],after['night']),(100,100,100,100))
                        course={'terrain':'night','minutes':40}
                        self.assertLessEqual(performance(after,course,28,'skill')['seconds'],performance(before,course,28,'skill')['seconds'])
                    else:
                        self.assertEqual(before,after)
                self.assertEqual(relay['runners'],season['runners'])
                self.assertEqual(season['races'],original['races'])
                negative=copy.deepcopy(definition)
                negative['choices'][0]['effects']={'running':-100,'sprint':-100,'technique':-100,'night':-100}
                season['pending_incident']=dict(original['pending_incident'],event=negative)
                self.choose(season)
                for runner in season['runners']:
                    if runner['id'] in targets:
                        self.assertEqual((runner['running'],runner['sprint'],runner['technique'],runner['night']),(0,0,0,0))

    def test_skill_effect_validation(self):
        for key in ('running','sprint','technique','night'):
            for value in (True,float('nan'),101,-101):
                pool=load_incidents()
                pool[0]['choices'][0]['effects']={key:value}
                with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                    validate_incidents(pool)
