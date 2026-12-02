from engine.incidents import pending_incident, resolve_incident
import copy
from dataclasses import asdict
from pathlib import Path
import tempfile
import unittest

from engine import Runner, SKILLS, new_season, simulate_trial, Store
from engine.competition import (create_event, load_competition, configure_teams, clock_seconds,
                                ensure_event, validate_competition)
from engine.competition_selection import (confirm_event_lineup, selection_report, draft_lineup,
                                           assign_runner, swap_runners)
from engine.competition_relay import simulate_event_stage, next_start_times
from engine.competition_racing import profile_performance, apply_pack_effects, skill_weights
from engine.competition_analysis import relay_analysis, runner_results, event_results
from engine.season import replay_season



def simulate_trial_with_choice(season):
    race = simulate_trial(season)
    incident = pending_incident(season)
    if incident:
        resolve_incident(season, incident['after_trial'], incident['event']['choices'][0]['id'])
    return race


def prepared(seed=2027):
    roster = [asdict(Runner(str(i), f'Fiktiv loper {i}', category='dame' if i < 42 else 'herre',
                           **{skill:60+(i*7)%35 for skill in SKILLS})) for i in range(102)]
    season = new_season(roster, seed)
    for _ in range(5):
        simulate_trial_with_choice(season)
    return season, create_event(season)


def lineup(event, rid, teams=1, ids=None):
    configure_teams(event,rid,teams)
    if ids is None:
        ids = [r['id'] for r in event['runners'] if r['category'] == ('dame' if rid=='women' else 'herre')]
    size = len(event['config']['relays'][rid]['legs'])
    return {team:ids[i*size:(i+1)*size] for i,team in enumerate(event['relays'][rid]['team_names'])}


class CompetitionTests(unittest.TestCase):
    def test_official_stage_data(self):
        config = load_competition()
        self.assertEqual(set(config['relays']), {'women','men'})
        women, men = (config['relays'][rid]['legs'] for rid in ('women','men'))
        self.assertEqual([r['km'] for r in women],[6.7,6.7,4.7,11,7.5,5.5,8.5])
        self.assertEqual([r['minutes'] for r in women],[51,51,42,80,52,40,60])
        self.assertEqual([r['km'] for r in men],[10.2,10.2,10.2,7,7,14.5,10,10,7.4,13.5])
        self.assertEqual([r['minutes'] for r in men],[56,56,56,43,43,90,62,62,40,74])
        self.assertEqual([r['number'] for r in women if not r['forked']],[4])
        self.assertEqual([r['number'] for r in men if not r['forked']],[6])
        self.assertEqual([r['light'] for r in women],['Natt']*3+['Dag']*4)
        self.assertEqual([r['light'] for r in men],['Dag']*3+['Natt']*5+['Gryning','Dag'])
        self.assertEqual([r['number'] for r in women if r['pursuit']],[4])
        self.assertEqual([r['number'] for r in men if r['pursuit']],[4])
        self.assertEqual(config['relays']['women']['start'][11:16],'21:10')
        self.assertEqual(config['relays']['women']['pursuit_at'][11:16],'05:45')
        self.assertEqual(config['relays']['men']['start'][11:16],'17:30')
        self.assertEqual(config['relays']['men']['pursuit_at'][11:16],'23:00')

    def test_lineup_rules_and_multiple_teams(self):
        season,event=prepared()
        for rid,teams in [('women',2),('men',3)]:
            selected=lineup(event,rid,teams)
            confirm_event_lineup(season,event,rid,selected)
            bad=copy.deepcopy(selected)
            names=list(bad)
            bad[names[1]][0]=bad[names[0]][0]
            self.assertTrue(any('flere ganger' in e for e in selection_report(season,event,rid,bad)['errors']))
            bad=copy.deepcopy(selected)
            bad[names[0]].pop()
            self.assertTrue(selection_report(season,event,rid,bad)['errors'])
            bad=copy.deepcopy(selected)
            bad[names[0]][0]=None
            self.assertTrue(selection_report(season,event,rid,bad)['errors'])
        with self.assertRaises(ValueError):
            configure_teams(event,'women',100)

    def test_active_club_category_unknown_and_extra_team(self):
        season,event=prepared()
        selected=lineup(event,'women')
        for change in ('male','inactive','club','unknown','extra'):
            bad_event=copy.deepcopy(event)
            bad=copy.deepcopy(selected)
            if change=='male': bad['NTNUI 1'][0]='42'
            if change=='inactive': bad_event['runners'][0]['active']=False
            if change=='club': bad_event['runners'][0]['club']='Other'
            if change=='unknown': bad['NTNUI 1'][0]='does-not-exist'
            if change=='extra': bad['Extra']=list(bad['NTNUI 1'])
            with self.subTest(change=change),self.assertRaises(ValueError):
                confirm_event_lineup(season,bad_event,'women',bad)
        mixed=lineup(event,'men',ids=['0']+[str(i) for i in range(42,51)])
        with self.assertRaisesRegex(ValueError, 'ikke kvalifisert'):
            confirm_event_lineup(season,event,'men',mixed)

    def test_trials_required_and_confirmation_required(self):
        season,event=prepared()
        selected=lineup(event,'women')
        with self.assertRaises(ValueError): simulate_event_stage(season,event,'women')
        season['races']=[]
        with self.assertRaises(ValueError): confirm_event_lineup(season,event,'women',selected)

    def test_full_relays_totals_clock_and_history(self):
        season,event=prepared()
        for rid,count in [('women',2),('men',3)]:
            selected=lineup(event,rid,count)
            confirm_event_lineup(season,event,rid,selected)
            totals={}
            for index,leg in enumerate(event['config']['relays'][rid]['legs']):
                starts=next_start_times(event,rid)
                stage=simulate_event_stage(season,event,rid)
                self.assertEqual([r['total'] for r in stage], sorted(r['total'] for r in stage))
                for row in stage:
                    self.assertIsInstance(row['seconds'],int)
                    self.assertEqual(row['actual_start'],starts[row['team']])
                    self.assertEqual(row['actual_finish']-row['actual_start'],row['seconds'])
                    self.assertEqual(row['total'],totals.get(row['team'],0)+row['seconds'])
                    self.assertEqual(row['behind'],row['total']-stage[0]['total'])
                    self.assertEqual(row['rank'],1+sum(r['total']<row['total'] for r in stage))
                    self.assertEqual(row['stage_rank'],1+sum(r['seconds']<row['seconds'] for r in stage))
                    if row['team'] in selected:
                        self.assertEqual(row['id'],selected[row['team']][index])
                    if index:
                        old=next(r for r in event['relays'][rid]['stages'][-2] if r['team']==row['team'])
                        self.assertGreaterEqual(row['actual_start'],old['actual_finish'])
                        self.assertEqual(row['places_change'],old['rank']-row['rank'])
                        if not leg['pursuit']: self.assertEqual(row['actual_start'],old['actual_finish'])
                    totals[row['team']]=row['total']
                self.assertEqual({r['reference_seconds'] for r in stage},{round(leg['minutes']*60)})
                if not leg['forked']: self.assertEqual({r['variant'] for r in stage},{0})
            with self.assertRaises(ValueError): simulate_event_stage(season,event,rid)
            with self.assertRaises(ValueError): configure_teams(event,rid,1)
            with self.assertRaises(ValueError): confirm_event_lineup(season,event,rid,selected)
            reports=relay_analysis(event,rid)
            self.assertEqual(len(reports),count)
            for report in reports:
                self.assertEqual(len(report['places']),len(event['config']['relays'][rid]['legs']))
            self.assertTrue(runner_results(season,event,selected['NTNUI 1'][0]))

    def test_seed_reproducible_and_click_order_independent(self):
        season,a=prepared()
        b=copy.deepcopy(a)
        for rid in ('women','men'):
            selected=lineup(a,rid)
            lineup(b,rid)
            confirm_event_lineup(season,a,rid,selected)
            confirm_event_lineup(season,b,rid,selected)
        for rid in ('women','men'):
            for _ in a['config']['relays'][rid]['legs']: simulate_event_stage(season,a,rid)
        for rid in ('men','women'):
            for _ in b['config']['relays'][rid]['legs']: simulate_event_stage(season,b,rid)
        self.assertEqual(a,b)
        _,other=prepared(2028)
        self.assertNotEqual(a['relays']['women']['opponents'],other['relays']['women']['opponents'])

    def test_pursuit_preserves_gaps_and_previous_losses(self):
        season,event=prepared()
        confirm_event_lineup(season,event,'women',lineup(event,'women'))
        for _ in range(3): simulate_event_stage(season,event,'women')
        previous=copy.deepcopy(event['relays']['women']['stages'][-1])
        starts=next_start_times(event,'women')
        anchor=clock_seconds(event,event['config']['relays']['women']['pursuit_at'])
        for row in previous:
            self.assertEqual(starts[row['team']],max(row['actual_finish'],anchor+row['behind']))
        stage=simulate_event_stage(season,event,'women')
        for row in stage:
            old=next(r for r in previous if r['team']==row['team'])
            self.assertEqual(row['total'],old['total']+row['seconds'])
            self.assertEqual(row['start_type'],'jaktstart (spillmodell)')
            self.assertNotEqual(row['actual_finish']-clock_seconds(event,event['config']['relays']['women']['start']),row['total'])

    def test_unresolved_pursuit_policy_stops_atomically(self):
        season,event=prepared()
        confirm_event_lineup(season,event,'men',lineup(event,'men'))
        for _ in range(3): simulate_event_stage(season,event,'men')
        event['config']['relays']['men']['pursuit_model']['policy']='unknown'
        before=copy.deepcopy(event)
        with self.assertRaisesRegex(ValueError,'uavklart'): simulate_event_stage(season,event,'men')
        self.assertEqual(event,before)

    def test_double_entry_valid_when_women_finish_before_late_men(self):
        season,event=prepared()
        event['config']['relays']['men']['eligible_categories']=[]  # Generic open-category model.
        women=lineup(event,'women')
        men=lineup(event,'men')
        men['NTNUI 1'][5]=women['NTNUI 1'][0]
        confirm_event_lineup(season,event,'women',women)
        warnings=confirm_event_lineup(season,event,'men',men)
        self.assertTrue(warnings)
        female=next(r for r in simulate_event_stage(season,event,'women') if r['id']==women['NTNUI 1'][0])
        for _ in range(10): simulate_event_stage(season,event,'men')
        male=next(r for r in event['relays']['men']['stages'][5] if r['id']==female['id'])
        self.assertGreaterEqual(male['actual_start'],female['actual_finish'])

    def test_double_entry_unknown_or_overlap_is_blocked(self):
        for simulate_woman in (False,True):
            with self.subTest(actual=simulate_woman):
                season,event=prepared()
                event['config']['relays']['men']['eligible_categories']=[]
                women=lineup(event,'women')
                men=lineup(event,'men')
                men['NTNUI 1'][0]=women['NTNUI 1'][0]
                confirm_event_lineup(season,event,'women',women)
                confirm_event_lineup(season,event,'men',men)
                if simulate_woman: simulate_event_stage(season,event,'women')
                before=copy.deepcopy(event)
                with self.assertRaises(ValueError): simulate_event_stage(season,event,'men')
                self.assertEqual(event,before)

    def test_men_first_cannot_be_assigned_to_women_afterwards(self):
        season,event=prepared()
        event['config']['relays']['men']['eligible_categories']=[]  # Generic open-category model.
        men=lineup(event,'men',ids=['0']+[str(i) for i in range(42,51)])
        confirm_event_lineup(season,event,'men',men)
        simulate_event_stage(season,event,'men')
        women=lineup(event,'women')
        with self.assertRaisesRegex(ValueError,'rekkef'): confirm_event_lineup(season,event,'women',women)

    def test_forking_has_no_reference_bias_and_unforked_has_contact(self):
        season,event=prepared()
        sim=event['config']['simulation']
        leg=event['config']['relays']['men']['legs'][0]
        rows=[profile_performance(r,leg,sim,123,['test']) for r in event['runners'][:40]]
        self.assertEqual(len({r['reference_seconds'] for r in rows}),1)
        self.assertGreater(len({r['variant'] for r in rows}),1)
        rows=[dict(rows[0],team='A',clean_seconds=3000,seconds=3120,loss=120,variant=0),dict(rows[1],team='B',clean_seconds=3100,seconds=3100,loss=0,variant=0)]
        starts={'A':0,'B':0}
        apply_pack_effects(rows,starts,sim)
        self.assertEqual(rows[0]['loss'],120)
        self.assertGreater(rows[1]['following_gain'],0)
        self.assertEqual(rows[1]['pack_size'],2)
        alone=[dict(rows[0],variant=0),dict(rows[1],variant=1,following_gain=0)]
        apply_pack_effects(alone,starts,sim)
        self.assertEqual(alone[1]['following_gain'],0)

    def test_weights_and_skill_advantage(self):
        season,event=prepared()
        sim=event['config']['simulation']
        leg=event['config']['relays']['men']['legs'][5]
        weights=skill_weights(leg,sim)
        self.assertGreater(weights['night'],weights.get('relay',0))
        self.assertGreater(weights['long'],weights.get('middle',0))
        strong=asdict(Runner('strong','Strong',**{k:90 for k in SKILLS}))
        weak=asdict(Runner('weak','Weak',**{k:55 for k in SKILLS}))
        for seed in range(30):
            a=profile_performance(strong,leg,sim,seed,'test')
            b=profile_performance(weak,leg,sim,seed,'test')
            self.assertLess(a['seconds'],b['seconds'])

    def test_save_resume_archive_and_fresh_season(self):
        season,event=prepared()
        season['events'][event['id']]=event
        confirm_event_lineup(season,event,'men',lineup(event,'men'))
        simulate_event_stage(season,event,'men')
        with tempfile.TemporaryDirectory() as directory:
            store=Store(Path(directory)/'test.sqlite3')
            store.put('season',season)
            resumed=store.get('season')
            expected=simulate_event_stage(season,event,'men')
            actual=simulate_event_stage(resumed,ensure_event(resumed),'men')
            self.assertEqual(actual,expected)
            store.put('archive',[season])
            self.assertEqual(store.get('archive')[0]['events'][event['id']],event)
            fresh=replay_season(season,season['runners'])
            self.assertEqual(fresh['events'],{})
            self.assertEqual(ensure_event(fresh)['relays']['men']['stages'],[])

    def test_configuration_snapshot_and_generic_relay_length(self):
        season,event=prepared()
        config=load_competition()
        config['relays']['women']['legs'][0]['km']=99
        self.assertEqual(event['config']['relays']['women']['legs'][0]['km'],6.7)
        config['relays']['women']['legs']=config['relays']['women']['legs'][:2]
        short=create_event(season,config)
        selected=lineup(short,'women')
        confirm_event_lineup(season,short,'women',selected)
        simulate_event_stage(season,short,'women')
        simulate_event_stage(season,short,'women')
        with self.assertRaises(ValueError): simulate_event_stage(season,short,'women')
        config['relays']['women']['legs'][0]['profile']='unknown'
        with self.assertRaises(ValueError): validate_competition(config)

    def test_draft_swap_is_manual_and_invalidates_confirmation(self):
        season,event=prepared()
        selected=lineup(event,'women',2)
        confirm_event_lineup(season,event,'women',selected)
        swap_runners(event,'women',('NTNUI 1',0),('NTNUI 2',6))
        draft=draft_lineup(event,'women')
        self.assertEqual(draft['NTNUI 1'][0],selected['NTNUI 2'][6])
        self.assertFalse(event['relays']['women']['confirmed'])
        assign_runner(event,'women','NTNUI 1',0,None)
        self.assertIsNone(draft_lineup(event,'women')['NTNUI 1'][0])

    def test_results_export_excludes_hidden_skills(self):
        season,event=prepared()
        confirm_event_lineup(season,event,'women',lineup(event,'women'))
        simulate_event_stage(season,event,'women')
        exported=event_results(event)
        self.assertNotIn('runners',exported)
        self.assertNotIn('opponents',exported['relays']['women'])
        self.assertNotIn('simulation',exported)
        exported['relays']['women']['stages'].clear()
        self.assertEqual(len(event['relays']['women']['stages']),1)

    def test_late_arrival_is_not_sent_back_in_time(self):
        season,event=prepared()
        confirm_event_lineup(season,event,'men',lineup(event,'men'))
        for _ in range(3): simulate_event_stage(season,event,'men')
        previous=event['relays']['men']['stages'][-1]
        previous[0]['actual_finish']=clock_seconds(event,event['config']['relays']['men']['pursuit_at'])+10000
        starts=next_start_times(event,'men')
        self.assertEqual(starts[previous[0]['team']],previous[0]['actual_finish'])

    def test_saved_unstarted_event_gets_separate_categories(self):
        season,event=prepared()
        season['events'][event['id']]=event
        del event['config']['rules']['selection_revision']
        event['config']['relays']['men']['eligible_categories']=[]
        selected=lineup(event,'men',ids=['0']+[str(i) for i in range(42,51)])
        confirm_event_lineup(season,event,'men',selected)
        updated=ensure_event(season)
        self.assertEqual(updated['config']['relays']['men']['eligible_categories'],['herre'])
        self.assertFalse(updated['relays']['men']['confirmed'])
        self.assertIsNone(updated['relays']['men']['draft']['NTNUI 1'][0])
        self.assertEqual(updated['relays']['men']['draft']['NTNUI 1'][1],selected['NTNUI 1'][1])

    def test_started_event_history_is_preserved_on_category_update(self):
        season,event=prepared()
        season['events'][event['id']]=event
        del event['config']['rules']['selection_revision']
        event['config']['relays']['men']['eligible_categories']=[]
        selected=lineup(event,'men',ids=['0']+[str(i) for i in range(42,51)])
        confirm_event_lineup(season,event,'men',selected)
        simulate_event_stage(season,event,'men')
        before=copy.deepcopy(event['relays']['men'])
        ensure_event(season)
        self.assertEqual(event['relays']['men'],before)
