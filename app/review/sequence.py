from dataclasses import dataclass
from itertools import zip_longest

from app.templates.geometry import Cell


@dataclass(frozen=True)
class SequenceComparison:
    suggested: tuple[Cell, ...]
    actual: tuple[Cell, ...]
    deviations: tuple[int, ...]


def compare_sequences(suggested: tuple[Cell, ...], actual: tuple[Cell, ...]) -> SequenceComparison:
    deviations = tuple(
        position
        for position, (expected, observed) in enumerate(zip_longest(suggested, actual), 1)
        if expected != observed
    )
    return SequenceComparison(suggested, actual, deviations)
