from base64 import b64encode
from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook

from engine import Store, examples, simulate_trial
from engine.storage import PlayerStore
from engine.excel import create_roster_template, read_roster_excel


class ExcelTests(unittest.TestCase):
    def write(self, path, rows):
        book = Workbook()
        book.active.title = 'Runners'
        for row in rows:
            book.active.append(row)
        book.save(path)
        book.close()

    def test_template_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'runners.xlsx'
            create_roster_template(path)
            self.assertEqual(read_roster_excel(path), examples())

    def test_defaults_numeric_ids_and_norwegian_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'runners.xlsx'
            self.write(path, [['id', 'name', 'active', 'running'], [12, ' Test ', 'nei', '82,5'], [None]*4, ['013', 'Andre', None, None]])
            runners = read_roster_excel(path)
            self.assertEqual(runners[0]['id'], '12')
            self.assertEqual(runners[0]['name'], 'Test')
            self.assertFalse(runners[0]['active'])
            self.assertEqual(runners[0]['running'], 82.5)
            self.assertEqual(runners[1]['id'], '013')
            self.assertTrue(runners[1]['active'])
            self.assertEqual(runners[1]['running'], 70)

    def test_invalid_workbooks(self):
        cases = [
            ([['name'], ['Test']], 'id og name'),
            ([['id', 'name', 'name']], 'dupliserte'),
            ([['id', 'name', 'unknown']], 'Ukjente'),
            ([['id', 'name'], [1, 'Test'], ['1', 'Andre']], 'rad 3'),
            ([['id', 'name', 'running'], [1, 'Test', 101]], 'rad 2'),
            ([['id', 'name', 'active'], [1, 'Test', 'kanskje']], 'rad 2'),
            ([['id', 'name'], [None, 'Test']], 'rad 2'),
            ([['id', 'name', 'running'], [1, 'Test', '=70+5']], 'formel'),
            ([['id', 'name']], 'ikke-tom'),
        ]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'runners.xlsx'
            for rows, message in cases:
                with self.subTest(rows=rows):
                    self.write(path, rows)
                    with self.assertRaisesRegex(ValueError, message):
                        read_roster_excel(path)
            path.write_bytes(b'not an xlsx file')
            with self.assertRaisesRegex(ValueError, 'Kan ikke lese'):
                read_roster_excel(path)

    def test_server_can_seed_from_private_workbook(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            workbook = root / 'source.xlsx'
            self.write(workbook, [['id', 'name'], ['private', 'Fiktiv privat løper']])
            secret = root / 'runners.xlsx.b64'
            secret.write_bytes(b64encode(workbook.read_bytes()))
            database = Store(root / 'game.sqlite3')
            player = PlayerStore(database, 'first', private_roster_path=secret)
            self.assertEqual(player.get('roster'), read_roster_excel(workbook))

            secret.write_bytes(b'invalid!')
            with self.assertRaisesRegex(ValueError, 'private løperfila'):
                player.reset()
            self.assertEqual(player.get('roster'), read_roster_excel(workbook))

            self.write(root / 'runners.xlsx', [['id', 'name'], ['local', 'Fiktiv lokal løper']])
            player.reset()
            self.assertEqual(player.get('roster')[0]['name'], 'Fiktiv lokal løper')

    def test_shared_source_snapshots_reset_and_failed_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'runners.xlsx'
            database = Store(Path(folder) / 'game.sqlite3')
            self.write(path, [['id', 'name'], ['a', 'Original']])
            first = PlayerStore(database, 'first')
            season = first.get('season')
            simulate_trial(season)
            first.put('season', season)
            self.write(path, [['id', 'name'], ['b', 'Updated']])
            second = PlayerStore(database, 'second')
            self.assertEqual(second.get('roster')[0]['name'], 'Updated')
            self.assertEqual(PlayerStore(database, 'first').get('season'), season)
            self.write(path, [['id', 'name', 'running'], ['b', 'Bad', 999]])
            with self.assertRaises(ValueError):
                first.reset()
            self.assertEqual(first.get('season'), season)
            self.write(path, [['id', 'name'], ['b', 'Updated']])
            first.reset()
            self.assertEqual(first.get('roster'), second.get('roster'))
            self.assertEqual(first.get('season')['races'], [])
            self.assertNotEqual(first.get('season')['seed'], season['seed'])
