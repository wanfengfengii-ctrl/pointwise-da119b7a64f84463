import sqlite3
from dataclasses import dataclass

from app.finish.provenance import PieceSource, decode_piece_sources, encode_piece_sources


@dataclass(frozen=True)
class FinishedPiece:
    piece_id: str
    frame_id: str
    request_id: str
    release_id: str
    course_id: str
    desk_id: str
    face: str
    sources: tuple[PieceSource, ...]


def initialize_finish_store(db: sqlite3.Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS pieces (
            piece_id TEXT PRIMARY KEY,
            frame_id TEXT NOT NULL UNIQUE REFERENCES mounts(frame_id),
            request_id TEXT NOT NULL,
            release_id TEXT NOT NULL REFERENCES releases(release_id),
            course_id TEXT NOT NULL,
            desk_id TEXT NOT NULL,
            face TEXT NOT NULL,
            sources_json TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS pieces_by_course ON pieces (course_id)')


def _piece(row: sqlite3.Row | None) -> FinishedPiece | None:
    if row is None:
        return None
    return FinishedPiece(
        row['piece_id'],
        row['frame_id'],
        row['request_id'],
        row['release_id'],
        row['course_id'],
        row['desk_id'],
        row['face'],
        decode_piece_sources(row['sources_json']),
    )


def find_piece_for_frame(db: sqlite3.Connection, frame_id: str) -> FinishedPiece | None:
    row = db.execute('SELECT * FROM pieces WHERE frame_id = ?', (frame_id,)).fetchone()
    return _piece(row)


def fetch_piece(db: sqlite3.Connection, piece_id: str) -> FinishedPiece | None:
    row = db.execute('SELECT * FROM pieces WHERE piece_id = ?', (piece_id,)).fetchone()
    return _piece(row)


def list_piece_ids(db: sqlite3.Connection, course_id: str) -> list[str]:
    rows = db.execute('SELECT piece_id FROM pieces WHERE course_id = ? ORDER BY rowid', (course_id,))
    return [row['piece_id'] for row in rows]


def insert_piece(db: sqlite3.Connection, piece: FinishedPiece) -> None:
    db.execute(
        '''INSERT INTO pieces
           (piece_id, frame_id, request_id, release_id, course_id, desk_id, face, sources_json)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (
            piece.piece_id,
            piece.frame_id,
            piece.request_id,
            piece.release_id,
            piece.course_id,
            piece.desk_id,
            piece.face,
            encode_piece_sources(piece.sources),
        ),
    )
