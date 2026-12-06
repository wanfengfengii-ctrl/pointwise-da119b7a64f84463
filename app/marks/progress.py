import sqlite3
from dataclasses import dataclass

from app.marks.store import ActualMark, list_committed_marks
from app.templates.geometry import Cell


@dataclass(frozen=True)
class MarkProgress:
    actual: tuple[ActualMark, ...]
    occupied: frozenset[Cell]


def read_progress(db: sqlite3.Connection, frame_id: str) -> MarkProgress:
    actual = list_committed_marks(db, frame_id)
    return MarkProgress(actual, frozenset(mark.canonical_cell for mark in actual))


def next_actual_sequence(progress: MarkProgress) -> int:
    if not progress.actual:
        return 1
    return progress.actual[-1].actual_sequence + 1
