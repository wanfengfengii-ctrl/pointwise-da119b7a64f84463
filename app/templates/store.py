import json
import sqlite3
from dataclasses import dataclass

from app.templates.geometry import Cell, Grid
from app.templates.requirements import HoleRequirements


@dataclass(frozen=True)
class IssuedPattern:
    release_id: str
    course_id: str
    grid: Grid
    holes: HoleRequirements

    def response(self) -> dict:
        return {
            'release_id': self.release_id,
            'course_id': self.course_id,
            'width': self.grid.width,
            'height': self.grid.height,
            'required': [cell.pair() for cell in sorted(self.holes.required)],
            'suggested': [cell.pair() for cell in self.holes.suggested],
        }


def initialize_template_store(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS releases (
            release_id TEXT PRIMARY KEY,
            course_id TEXT NOT NULL,
            grid_json TEXT NOT NULL,
            required_json TEXT NOT NULL,
            suggested_json TEXT NOT NULL
        )
    ''')


def insert_release(db: sqlite3.Connection, release: IssuedPattern) -> None:
    db.execute(
        '''INSERT INTO releases (release_id, course_id, grid_json, required_json, suggested_json)
           VALUES (?, ?, ?, ?, ?)''',
        (
            release.release_id,
            release.course_id,
            json.dumps([release.grid.width, release.grid.height]),
            json.dumps([cell.pair() for cell in sorted(release.holes.required)]),
            json.dumps([cell.pair() for cell in release.holes.suggested]),
        ),
    )


def fetch_release(db: sqlite3.Connection, release_id: str) -> IssuedPattern | None:
    row = db.execute('SELECT * FROM releases WHERE release_id = ?', (release_id,)).fetchone()
    if row is None:
        return None
    return IssuedPattern(
        row['release_id'],
        row['course_id'],
        Grid(*json.loads(row['grid_json'])),
        HoleRequirements(
            frozenset(Cell.from_pair(pair) for pair in json.loads(row['required_json'])),
            tuple(Cell.from_pair(pair) for pair in json.loads(row['suggested_json'])),
        ),
    )
