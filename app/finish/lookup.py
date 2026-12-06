import sqlite3

from app.finish.store import FinishedPiece, fetch_piece, list_piece_ids


class PieceNotFound(LookupError):
    pass


def get_finished_piece(db: sqlite3.Connection, piece_id: str) -> FinishedPiece:
    piece = fetch_piece(db, piece_id)
    if piece is None:
        raise PieceNotFound('piece has not been issued on this desk')
    return piece


def piece_response(piece: FinishedPiece) -> dict:
    return {
        'piece_id': piece.piece_id,
        'frame_id': piece.frame_id,
        'request_id': piece.request_id,
        'release_id': piece.release_id,
        'course_id': piece.course_id,
        'desk_id': piece.desk_id,
        'face': piece.face,
        'sources': [source.response() for source in piece.sources],
    }


def course_pieces_response(db: sqlite3.Connection, course_id: str) -> dict:
    return {'course_id': course_id, 'piece_ids': list_piece_ids(db, course_id)}
