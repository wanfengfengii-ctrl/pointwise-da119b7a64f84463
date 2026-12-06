from app.bench.mounts import Mount, desk_to_canonical
from app.templates.geometry import Cell, require_cell_in_grid
from app.templates.store import IssuedPattern


class WrongDesk(ValueError):
    pass


class OutsidePattern(ValueError):
    pass


def require_own_desk(expected_desk: str, supplied_desk: str) -> None:
    if expected_desk != supplied_desk:
        raise WrongDesk('request belongs to a different desk')


def resolve_required_hole(
    mount: Mount, pattern: IssuedPattern, value: object
) -> tuple[Cell, Cell]:
    try:
        desk_cell = require_cell_in_grid(pattern.grid, value)
    except ValueError as error:
        raise OutsidePattern(str(error)) from error
    canonical_cell = desk_to_canonical(pattern.grid, mount.face, desk_cell)
    if canonical_cell not in pattern.holes.required:
        raise OutsidePattern('cell is outside the required holes for this release')
    return desk_cell, canonical_cell
