import sqlite3

from app.finish.lookup import get_finished_piece
from app.review.store import fetch_saved_review, save_worksheet
from app.review.worksheet import ReviewWorksheet, build_worksheet
from app.templates.releases import get_release


def get_piece_review(db: sqlite3.Connection, piece_id: str) -> ReviewWorksheet:
    with db:
        db.execute('BEGIN IMMEDIATE')
        previous = fetch_saved_review(db, piece_id)
        if previous is not None:
            return previous
        piece = get_finished_piece(db, piece_id)
        pattern = get_release(db, piece.release_id)
        worksheet = build_worksheet(piece, pattern)
        save_worksheet(db, worksheet)
        return worksheet


def review_response(worksheet: ReviewWorksheet) -> dict:
    comparison = worksheet.comparison
    return {
        'piece_id': worksheet.piece_id,
        'course_id': worksheet.course_id,
        'release_id': worksheet.release_id,
        'suggested': [cell.pair() for cell in comparison.suggested],
        'actual': [cell.pair() for cell in comparison.actual],
        'deviations': list(comparison.deviations),
    }
