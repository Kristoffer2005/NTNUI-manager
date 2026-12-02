from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import tempfile
import unittest
from openpyxl import Workbook
from engine.models import Runner
from engine.season import new_season
from engine.excel import read_roster_excel
from engine.freidig import (
    create_freidig, confirm_freidig, prepare_freidig_incident, resolve_freidig_incident,
    simulate_freidig_stage,
)


class FreidigTests(unittest.TestCase):
    def season(self):
        roster = [asdict(Runner(f'{k}{i}', f'Fiktiv {k}{i}', category='dame' if i % 2 else 'herre', kitchen=k))
                  for k, count in [('A', 4), ('B', 4), ('C', 1), ('D', 2)] for i in range(count)]
        roster.append(asdict(Runner('inactive', 'Inaktiv', kitchen='X', active=False)))
        return new_season(roster, 2026)

    def test_excel_aliases_and_blank(self):
        for header in ('o-kjøkken', 'o-køkken', 'kitchen'):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'r.xlsx'
                book = Workbook()
                book.active.title = 'Runners'
                book.active.append(['id', 'name', header])
                book.active.append(['1', 'Fiktiv', ' Kjøkken A '])
                book.active.append(['2', 'Annen', None])
                book.save(path)
                book.close()
                rows = read_roster_excel(path)
                self.assertEqual(rows[0]['kitchen'], 'Kjøkken A')
                self.assertEqual(rows[1]['kitchen'], '')

    def test_draw_snapshot_and_repeatability(self):
        season = self.season()
        event = create_freidig(season, 'A')
        self.assertEqual(set(event['lineups']), {'B'})
        self.assertEqual(len(set(event['lineups']['B'])), 3)
        repeated = create_freidig(self.season(), 'A')
        self.assertEqual(event['lineups'], repeated['lineups'])
        self.assertEqual(event['incident'], repeated['incident'])
        self.assertEqual(event['incident']['event']['target'], 'kitchen')
        season['runners'][0]['running'] = 1
        self.assertEqual(event['runners'][0]['running'], 70)
        self.assertEqual([(l['km'], l['minutes']) for l in event['legs']], [(5,35),(5,35),(6,40)])

    def test_incident_applies_once_to_current_kitchen(self):
        season = self.season()
        season['incident_pool'] = [event for event in season['incident_pool'] if event['id'] == 'armfeldt']
        choice = next(choice for choice in season['incident_pool'][0]['choices'] if choice['id'] == 'join')
        choice['effects'] = {'running': 2, 'technique': 2}
        season['runners'][-1]['kitchen'] = 'A'
        baseline = deepcopy(season['runners'])

        relay = create_freidig(season, 'A')
        draw = deepcopy(relay['incident'])
        self.assertEqual(draw['runner_ids'], ['A0', 'A1', 'A2', 'A3'])
        with self.assertRaises(ValueError):
            resolve_freidig_incident(season, draw, 'unknown')
        self.assertEqual(relay['runners'], baseline)
        resolve_freidig_incident(season, draw, 'join')
        with self.assertRaises(ValueError):
            resolve_freidig_incident(season, draw, 'join')

        for kitchen in ('A', 'B', 'A'):
            relay = create_freidig(season, kitchen)
            self.assertEqual(relay['incident']['event'], draw['event'])
            self.assertEqual(relay['incident']['choice_id'], 'join')
            self.assertEqual(relay['incident']['target_name'], kitchen)
            for before, after in zip(baseline, relay['runners']):
                expected = before.copy()
                if before['active'] and before['kitchen'] == kitchen:
                    expected.update(running=72, technique=72)
                self.assertEqual(after, expected)
            self.assertEqual(season['runners'], baseline)

    def test_preparation_migrates_an_unstarted_relay_once(self):
        season = self.season()
        pool = season['incident_pool']
        used = next(event for event in pool if event['id'] == 'armfeldt')
        unused = next(event for event in pool if event['id'] == 'kitchen_breakfast')
        season['incident_pool'] = [used, unused]
        season['incident_history'] = [{'event': used}]
        relay = create_freidig(season, 'A')
        self.assertEqual(relay.pop('incident')['event'], unused)
        confirm_freidig(season, ['A0', 'A1', 'A2'])

        self.assertTrue(prepare_freidig_incident(season))
        self.assertFalse(prepare_freidig_incident(season))
        self.assertEqual(relay['lineups']['A'], ['A0', 'A1', 'A2'])
        draw = relay['incident']
        self.assertEqual(draw['event'], unused)
        simulate_freidig_stage(season)
        with self.assertRaises(ValueError):
            resolve_freidig_incident(season, draw, 'rest')
        del relay['incident']
        self.assertFalse(prepare_freidig_incident(season))

    def test_selection_validation(self):
        season = self.season()
        create_freidig(season, 'A')
        for lineup in (['A0']*3, ['A0','A1','B0'], ['A0',None,'A2']):
            with self.assertRaises(ValueError):
                confirm_freidig(season, lineup)
        confirm_freidig(season, ['A0','A1','A2'])
        for kitchen in ('C', 'D', 'X'):
            with self.assertRaises(ValueError):
                create_freidig(season, kitchen)
        self.assertTrue(season['freidig']['confirmed'])

    def test_three_stages_totals_and_locked_selection(self):
        season = self.season()
        create_freidig(season, 'A')
        with self.assertRaises(ValueError):
            simulate_freidig_stage(season)
        confirm_freidig(season, ['A0','A1','A2'])
        identical = deepcopy(season)
        for _ in range(3):
            self.assertEqual(simulate_freidig_stage(season), simulate_freidig_stage(identical))
        event = season['freidig']
        for row in event['stages'][-1]:
            self.assertEqual(row['total'], sum(next(r['seconds'] for r in stage if r['team'] == row['team']) for stage in event['stages']))
            self.assertIsInstance(row['total'], int)
        for operation in (lambda: simulate_freidig_stage(season), lambda: create_freidig(season,'B'), lambda: confirm_freidig(season,['A0','A1','A2'])):
            with self.assertRaises(ValueError):
                operation()

    def test_legacy_duplicate_opponents_cannot_start(self):
        season = self.season()
        event = create_freidig(season, 'A')
        confirm_freidig(season, ['A0', 'A1', 'A2'])
        event['lineups']['B'] = ['B0'] * 3
        with self.assertRaises(ValueError):
            simulate_freidig_stage(season)
        self.assertEqual(event['stages'], [])
