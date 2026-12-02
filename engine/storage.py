from contextlib import closing
import sqlite3
import json
from pathlib import Path

class Store:
    def __init__(self, path='data/game.sqlite3'):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)')

    def get(self, key, default=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute('SELECT value FROM state WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT OR REPLACE INTO state VALUES (?,?)', (key, json.dumps(value, ensure_ascii=False)))


class PlayerStore:
    """Isolated browser save; legacy shared saves are left untouched.

    Reset reloads the shared starting roster and a fresh random seed, including roster and archive.
    A player's complete save is replaced in one SQLite transaction.
    """

    def __init__(self, store, player_id, *, private_roster_path=None):
        if not isinstance(player_id, str) or not player_id:
            raise ValueError('Player ID is required.')
        self.store = store
        self.private_roster_path = private_roster_path
        self.key = 'player:' + player_id
        if self.store.get(self.key) is None:
            self.reset()

    def get(self, key, default=None):
        return self.store.get(self.key).get(key, default)

    def put(self, key, value):
        state = self.store.get(self.key)
        state[key] = value
        self.store.put(self.key, state)

    def reset(self):
        from .excel import starting_roster
        from .season import new_season
        roster = starting_roster(Path(self.store.path).parent, self.private_roster_path)
        self.store.put(self.key, {
            'roster': roster,
            'season': new_season(roster),
            'archive': [],
        })
