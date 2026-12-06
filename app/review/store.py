import json
import sqlite3

from app.review.sequence import SequenceComparison
from app.review.worksheet import ReviewWorksheet
from app.templates.geometry import Cell


def initialize_review_store(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            piece_id TEXT PRIMARY KEY REFERENCES pieces(piece_id),
            course_id TEXT NOT NULL,
            release_id TEXT NOT NULL REFERENCES releases(release_id),
            suggested_json TEXT NOT NULL,
            actual_json TEXT NOT NULL,
            deviations_json TEXT NOT NULL
        )
    ''')


def fetch_saved_review(db: sqlite3.Connection, piece_id: str) -> ReviewWorksheet | None:
    row = db.execute('SELECT * FROM reviews WHERE piece_id = ?', (piece_id,)).fetchone()
    if row is None:
        return None
    return ReviewWorksheet(
        row['piece_id'],
        row['course_id'],
        row['release_id'],
        SequenceComparison(
            tuple(Cell.from_pair(pair) for pair in json.loads(row['suggested_json'])),
            tuple(Cell.from_pair(pair) for pair in json.loads(row['actual_json'])),
            tuple(json.loads(row['deviations_json'])),
        ),
    )


def save_worksheet(db: sqlite3.Connection, worksheet: ReviewWorksheet) -> None:
    comparison = worksheet.comparison
    db.execute(
        '''INSERT INTO reviews
           (piece_id, course_id, release_id, suggested_json, actual_json, deviations_json)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (
            worksheet.piece_id,
            worksheet.course_id,
            worksheet.release_id,
            json.dumps([cell.pair() for cell in comparison.suggested]),
            json.dumps([cell.pair() for cell in comparison.actual]),
            json.dumps(comparison.deviations),
        ),
    )
