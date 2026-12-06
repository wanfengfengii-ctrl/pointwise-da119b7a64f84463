from dataclasses import dataclass

from app.templates.geometry import Cell, Grid, require_cell_in_grid


class InvalidFace(ValueError):
    pass


def validate_face(face: str) -> None:
    if face not in ('front', 'back'):
        raise InvalidFace('face must be front or back')


@dataclass(frozen=True)
class Mount:
    frame_id: str
    release_id: str
    desk_id: str
    claim_id: str
    face: str


def _convert(grid: Grid, face: str, cell: Cell) -> Cell:
    validate_face(face)
    cell = require_cell_in_grid(grid, cell)
    if face == 'back':
        return Cell(cell.row, grid.width - 1 - cell.column)
    return cell


def canonical_to_desk(grid: Grid, face: str, cell: Cell) -> Cell:
    return _convert(grid, face, cell)


def desk_to_canonical(grid: Grid, face: str, cell: Cell) -> Cell:
    return _convert(grid, face, cell)
