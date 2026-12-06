import sqlite3

from app.bench.intake import get_mount
from app.marks.admission import require_own_desk, resolve_required_hole
from app.marks.progress import next_actual_sequence, read_progress
from app.marks.receipts import build_receipt, resolve_replay
from app.marks.store import ActualMark, fetch_mark_for_request, insert_mark
from app.templates.releases import get_release


class OccupiedHole(ValueError):
    pass


def record_mark(
    db: sqlite3.Connection, frame_id: str, request_id: str, desk_id: str, desk_cell: object
) -> dict:
    with db:
        db.execute('BEGIN IMMEDIATE')
        mount = get_mount(db, frame_id)
        require_own_desk(mount.desk_id, desk_id)
        previous = fetch_mark_for_request(db, frame_id, request_id)
        if previous is not None:
            return resolve_replay(previous, desk_id, desk_cell)

        pattern = get_release(db, mount.release_id)
        local, canonical = resolve_required_hole(mount, pattern, desk_cell)
        progress = read_progress(db, frame_id)
        if canonical in progress.occupied:
            raise OccupiedHole('this physical hole already has a successful mark')
        sequence = next_actual_sequence(progress)
        receipt = build_receipt(mount, request_id, local, canonical, sequence)
        insert_mark(db, ActualMark(frame_id, request_id, desk_id, local, canonical, sequence, receipt))
        return receipt
