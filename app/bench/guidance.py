from dataclasses import dataclass

from app.bench.mounts import Mount, canonical_to_desk
from app.templates.geometry import Cell
from app.templates.store import IssuedPattern


@dataclass(frozen=True)
class GuidanceStep:
    canonical_cell: Cell
    desk_cell: Cell

    def response(self) -> dict:
        return {
            'canonical_cell': self.canonical_cell.pair(),
            'desk_cell': self.desk_cell.pair(),
        }


def build_guidance(pattern: IssuedPattern, mount: Mount) -> tuple[GuidanceStep, ...]:
    return tuple(
        GuidanceStep(cell, canonical_to_desk(pattern.grid, mount.face, cell))
        for cell in pattern.holes.suggested
    )
