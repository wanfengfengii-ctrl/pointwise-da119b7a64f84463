import sqlite3

from app.bench.mounts import Mount
from app.marks.store import ActualMark, fetch_mark_for_request
from app.templates.geometry import Cell


class ReceiptConflict(ValueError):
    pass


class ReceiptNotFound(LookupError):
    pass


def build_receipt(
    mount: Mount, request_id: str, desk_cell: Cell, canonical_cell: Cell, sequence: int
) -> dict:
    return {
        'frame_id': mount.frame_id,
        'request_id': request_id,
        'desk_id': mount.desk_id,
        'face': mount.face,
        'desk_cell': desk_cell.pair(),
        'canonical_cell': canonical_cell.pair(),
        'actual_sequence': sequence,
    }


def resolve_replay(mark: ActualMark, desk_id: str, desk_cell: object) -> dict:
    try:
        submitted = Cell.from_pair(desk_cell)
    except ValueError as error:
        raise ReceiptConflict('request_id already names a different mark') from error
    if mark.desk_id != desk_id or mark.desk_cell != submitted:
        raise ReceiptConflict('request_id already names a different mark')
    return mark.receipt


def get_original_receipt(db: sqlite3.Connection, frame_id: str, request_id: str) -> dict:
    mark = fetch_mark_for_request(db, frame_id, request_id)
    if mark is None:
        raise ReceiptNotFound('no successful mark for this frame and request')
    return mark.receipt
