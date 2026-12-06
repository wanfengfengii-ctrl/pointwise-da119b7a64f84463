import json
from dataclasses import dataclass

from app.marks.progress import MarkProgress
from app.templates.geometry import Cell


@dataclass(frozen=True)
class PieceSource:
    actual_sequence: int
    canonical_cell: Cell
    desk_cell: Cell
    receipt: dict

    def response(self) -> dict:
        return {
            'actual_sequence': self.actual_sequence,
            'canonical_cell': self.canonical_cell.pair(),
            'desk_cell': self.desk_cell.pair(),
            'receipt': self.receipt,
        }


def freeze_mark_sources(progress: MarkProgress) -> tuple[PieceSource, ...]:
    return tuple(
        PieceSource(mark.actual_sequence, mark.canonical_cell, mark.desk_cell, mark.receipt)
        for mark in progress.actual
    )


def encode_piece_sources(sources: tuple[PieceSource, ...]) -> str:
    return json.dumps([source.response() for source in sources])


def decode_piece_sources(value: str) -> tuple[PieceSource, ...]:
    return tuple(
        PieceSource(
            item['actual_sequence'],
            Cell.from_pair(item['canonical_cell']),
            Cell.from_pair(item['desk_cell']),
            item['receipt'],
        )
        for item in json.loads(value)
    )
