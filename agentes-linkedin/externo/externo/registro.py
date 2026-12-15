"""Durable no-retry marker. A crash after this transaction can never authorize another submit."""
import sqlite3

class Ledger:
    def __init__(self,path):
        self.path=str(path)
        with self.connect() as db:db.execute('CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP)')
    def connect(self):return sqlite3.connect(self.path,timeout=10)
    def contains(self,identifier):
        with self.connect() as db:return db.execute('SELECT 1 FROM attempts WHERE id=?',(identifier,)).fetchone() is not None
    def claim(self,identifier):
        try:
            with self.connect() as db:db.execute('INSERT INTO attempts(id) VALUES (?)',(identifier,))
            return True
        except sqlite3.IntegrityError:return False
