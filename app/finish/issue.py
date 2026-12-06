import sqlite3
from uuid import uuid4

from app.bench.intake import get_mount
from app.finish.inspection import inspect_required_holes
from app.finish.provenance import freeze_mark_sources
from app.finish.store import FinishedPiece, find_piece_for_frame, insert_piece
from app.marks.progress import read_progress
from app.templates.geometry import Cell
from app.templates.releases import get_release


class IncompletePiece(ValueError):
    def __init__(self, missing: tuple[Cell, ...]):
        super().__init__('required holes remain unmarked')
        self.missing = missing


def issue_piece(db: sqlite3.Connection, frame_id: str, request_id: str) -> FinishedPiece:
    with db:
        db.execute('BEGIN IMMEDIATE')
        mount = get_mount(db, frame_id)
        previous = find_piece_for_frame(db, frame_id)
        if previous is not None:
            return previous

        pattern = get_release(db, mount.release_id)
        progress = read_progress(db, frame_id)
        inspection = inspect_required_holes(pattern, progress)
        if not inspection.complete:
            raise IncompletePiece(inspection.missing)
        piece = FinishedPiece(
            f'piece-{uuid4().hex}',
            frame_id,
            request_id,
            pattern.release_id,
            pattern.course_id,
            mount.desk_id,
            mount.face,
            freeze_mark_sources(progress),
        )
        insert_piece(db, piece)
        return piece
