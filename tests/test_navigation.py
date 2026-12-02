import unittest
from engine import examples, new_season
from engine.competition import ensure_event
from engine.freidig import create_freidig, confirm_freidig, simulate_freidig_stage
from presentation.navigation import next_step


class NavigationTests(unittest.TestCase):
    def prepared(self):
        season = new_season(examples(), 123)
        ensure_event(season)
        return season

    def test_trials_and_pending_choice(self):
        season = self.prepared()
        self.assertEqual(next_step(season, {})['kind'], 'trial')
        season['pending_incident'] = {'after_trial': 1}
        self.assertFalse(next_step(season, {})['enabled'])

    def test_both_relays_follow_confirmation_and_completion(self):
        season = self.prepared()
        season['races'] = list(season['trial_courses'])
        event = season['events']['10mila_2027']
        for rid, spec in event['config']['relays'].items():
            step = next_step(season, {})
            self.assertEqual((step['tab'], step['relay']), ('10MILA uttak', rid))
            event['relays'][rid]['confirmed'] = True
            step = next_step(season, {})
            self.assertEqual((step['tab'], step['relay']), ('10MILA konkurranse', rid))
            self.assertEqual(step['kind'], 'stage')
            event['relays'][rid]['stages'] = [[] for _ in spec['legs']]
        self.assertFalse(next_step(season, {})['enabled'])

    def test_freidig_follows_tiomila_with_manual_selection(self):
        season = self.prepared()
        season['races'] = list(season['trial_courses'])
        event = season['events']['10mila_2027']
        for rid, spec in event['config']['relays'].items():
            event['relays'][rid]['stages'] = [[] for _ in spec['legs']]
        lineup = []
        for runner in season['runners'][:3]:
            runner['kitchen'] = 'Fiktivt O-kjokken'
            lineup.append(runner['id'])

        step = next_step(season, {})
        self.assertEqual((step['tab'], step['kind'], step['enabled']), ('Freidigstafetten', None, True))
        freidig = create_freidig(season, 'Fiktivt O-kjokken')
        self.assertIsNone(next_step(season, {})['kind'])
        confirm_freidig(season, lineup)
        for _ in freidig['legs']:
            step = next_step(season, {})
            self.assertEqual((step['tab'], step['kind']), ('Freidigstafetten', 'freidig_stage'))
            simulate_freidig_stage(season)
        self.assertFalse(next_step(season, {})['enabled'])

    def test_old_standard_relay_fields_do_not_block_tiomila(self):
        season = self.prepared()
        season['races'] = list(season['trial_courses'])
        season.update(confirmed=True, stages=[], legs=[{}], team_names=['NTNUI 1'])
        self.assertEqual(next_step(season, {})['tab'], '10MILA uttak')
