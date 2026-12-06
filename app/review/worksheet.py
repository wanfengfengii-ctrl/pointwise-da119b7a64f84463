from dataclasses import dataclass

from app.finish.store import FinishedPiece
from app.review.sequence import SequenceComparison, compare_sequences
from app.templates.store import IssuedPattern


@dataclass(frozen=True)
class ReviewWorksheet:
    piece_id: str
    course_id: str
    release_id: str
    comparison: SequenceComparison


def build_worksheet(piece: FinishedPiece, pattern: IssuedPattern) -> ReviewWorksheet:
    if (piece.release_id, piece.course_id) != (pattern.release_id, pattern.course_id):
        raise ValueError('worksheet must use the release recorded on the piece')
    actual = tuple(source.canonical_cell for source in piece.sources)
    return ReviewWorksheet(
        piece.piece_id,
        pattern.course_id,
        pattern.release_id,
        compare_sequences(pattern.holes.suggested, actual),
    )
