import copy
from statistics import mean, pstdev
import unittest

from engine import Runner, SKILLS
from engine.competition import load_competition, create_event, validate_competition
from engine.competition_dynamics import day_adjustment, opponent_team_level
from engine.randomization import rng
from test_competition import prepared, lineup
from engine.competition_selection import confirm_event_lineup
from engine.competition_relay import simulate_event_stage
from tools.check_relay_balance import compare_balance


class DynamicsTests(unittest.TestCase):
    def test_opponents_have_distinct_runner_quality_and_repeatable_profiles(self):
        season,event=prepared(123)
        original=copy.deepcopy(event['config'])
        original['simulation'].pop('dynamics')
        legacy=create_event(season,original)
        spreads={}
        for label,current in [('legacy',legacy),('dynamic',event)]:
            spreads[label]=mean(pstdev(mean(r[key] for key in SKILLS) for r in team) for relay in current['relays'].values() for team in relay['opponents'].values())
        self.assertGreater(spreads['dynamic'],spreads['legacy']*2)
        self.assertEqual(event,create_event(season,event['config']))
        for relay in event['relays'].values():
            for team in relay['opponents'].values():
                for runner in team:
                    Runner(**runner)
        self.assertNotEqual(event['relays']['men']['opponents'],prepared(124)[1]['relays']['men']['opponents'])

    def test_day_variation_is_symmetric_bounded_and_stability_matters(self):
        settings=load_competition()['simulation']['dynamics']
        stable=Runner('stable','Stable',stability=95)
        unstable=Runner('unstable','Unstable',stability=40)
        values={}
        for name,runner in [('stable',stable),('unstable',unstable)]:
            draws=[day_adjustment(runner,rng(seed,'day-test'),settings) for seed in range(2000)]
            self.assertTrue(all(abs(v)<=settings['max_day_points'] for v in draws))
            self.assertLess(abs(mean(draws)),.4)
            self.assertTrue(any(v>8 for v in draws))
            self.assertTrue(any(v<-8 for v in draws))
            values[name]=pstdev(draws)
        self.assertGreater(values['unstable'],values['stable']*1.5)

    def test_more_rank_changes_without_reversing_skill_hierarchy(self):
        report=compare_balance(seeds=24)
        self.assertGreater(report['dynamic']['rank_exchange_measure'],report['legacy']['rank_exchange_measure']*1.3)
        self.assertGreater(report['dynamic']['clean_deviation_std_seconds'],report['legacy']['clean_deviation_std_seconds']*1.5)
        self.assertGreaterEqual(report['dynamic']['upper_half_wins'],18)

    def test_legacy_draws_and_snapshots_are_unchanged(self):
        season,event=prepared(5)
        legacy_config=copy.deepcopy(event['config'])
        legacy_config['simulation'].pop('dynamics')
        legacy=create_event(season,legacy_config)
        before=copy.deepcopy(legacy)
        runner=Runner('test','Test',stability=72)
        self.assertEqual(day_adjustment(runner,rng(5,'test'),None),rng(5,'test').gauss(0,.8+28*.025))
        create_event(season)
        self.assertEqual(legacy,before)
        self.assertNotIn('dynamics',legacy['config']['simulation'])
        # Original v1 roster draw sequence, including its stored season form.
        spec=legacy_config['relays']['men']
        team=legacy_config['simulation']['opponents'][0]
        level=team['level']+rng(5,'men','club-form',0).gauss(0,1.8)
        g=rng(5,'men','opponent',0,1)
        skills={key:round(max(20,min(98,g.gauss(level,4))),2) for key in SKILLS}
        actual=legacy['relays']['men']['opponents'][team['name']][0]
        self.assertEqual({key:actual[key] for key in SKILLS},skills)
        self.assertEqual(actual['form'],round(g.uniform(-3,3),2))

    def test_performance_comments_use_actual_results(self):
        season,event=prepared(123)
        confirm_event_lineup(season,event,'men',lineup(event,'men'))
        settings=event['config']['simulation']['dynamics']
        comments=0
        for _ in range(10):
            for row in simulate_event_stage(season,event,'men'):
                delta=row['expected_seconds']-row['seconds']
                self.assertEqual(row['performance_delta_seconds'],delta)
                threshold=max(settings['comment_min_seconds'],round(row['reference_seconds']*settings['comment_fraction']))
                if delta>=threshold:
                    self.assertIn('overprestasjon',row['comment'])
                    comments+=1
                if delta<=-threshold:
                    self.assertIn('Under forventning',row['comment'])
                    comments+=1
        self.assertGreater(comments,0)

    def test_invalid_settings_are_rejected(self):
        for key,value in [('opponent_runner_spread',-1),('day_sigma_base',float('nan')),('exceptional_probability_base',2),('exceptional_max_points',99)]:
            config=load_competition()
            config['simulation']['dynamics'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): validate_competition(config)

    def test_twenty_one_opponents_and_seeded_team_level_variation(self):
        config=load_competition()
        simulation=config['simulation']
        teams=simulation['opponents']
        self.assertEqual(len(teams),21)
        self.assertEqual(len({t['name'] for t in teams}),21)
        team=teams[0]
        draws=[opponent_team_level(team,simulation,seed,'men',0) for seed in range(1000)]
        self.assertAlmostEqual(mean(draws),team['level'],delta=.5)
        self.assertAlmostEqual(pstdev(draws),4.5,delta=.5)
        self.assertEqual(draws[7],opponent_team_level(team,simulation,7,'men',0))
        changed=copy.deepcopy(simulation)
        changed['dynamics']['opponent_team_spread']=0
        self.assertEqual(opponent_team_level(team,changed,5,'men',0),team['level'])
        other=dict(team,level=team['level']-10)
        self.assertAlmostEqual(opponent_team_level(team,simulation,5,'men',0)-opponent_team_level(other,simulation,5,'men',0),10)
        for rid in ('women','men'):
            self.assertEqual(len(prepared()[1]['relays'][rid]['opponents']),21)
