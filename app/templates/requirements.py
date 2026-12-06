from dataclasses import dataclass

from app.templates.geometry import Cell, Grid, require_cell_in_grid


class InvalidRequirements(ValueError):
    pass


@dataclass(frozen=True)
class HoleRequirements:
    required: frozenset[Cell]
    suggested: tuple[Cell, ...]


def validate_required_holes(grid: Grid, value: object) -> frozenset[Cell]:
    if not isinstance(value, list) or not value:
        raise InvalidRequirements('required must be a nonempty array of cells')
    try:
        cells = frozenset(require_cell_in_grid(grid, item) for item in value)
    except ValueError as error:
        raise InvalidRequirements(str(error)) from error
    if len(cells) != len(value):
        raise InvalidRequirements('required contains a duplicate cell')
    return cells


def validate_suggested_order(
    grid: Grid, required: frozenset[Cell], value: object
) -> tuple[Cell, ...]:
    if not isinstance(value, list):
        raise InvalidRequirements('suggested must be an array of cells')
    try:
        order = tuple(require_cell_in_grid(grid, item) for item in value)
    except ValueError as error:
        raise InvalidRequirements(str(error)) from error
    if len(order) != len(required) or frozenset(order) != required:
        raise InvalidRequirements('suggested must contain every required cell exactly once')
    return order
