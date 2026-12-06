from dataclasses import dataclass

from app.templates.geometry import Grid, validate_grid
from app.templates.requirements import (
    HoleRequirements,
    validate_required_holes,
    validate_suggested_order,
)


class InvalidDraft(ValueError):
    pass


@dataclass(frozen=True)
class ReleaseDraft:
    course_id: str
    grid: Grid
    holes: HoleRequirements


def validate_draft(
    course_id: object, width: object, height: object, required: object, suggested: object
) -> ReleaseDraft:
    if not isinstance(course_id, str) or not course_id.strip():
        raise InvalidDraft('course_id must be a nonempty string')
    try:
        course_id.encode('utf-8')
        grid = validate_grid(width, height)
        required_cells = validate_required_holes(grid, required)
        suggested_order = validate_suggested_order(grid, required_cells, suggested)
    except ValueError as error:
        raise InvalidDraft(str(error)) from error
    return ReleaseDraft(course_id, grid, HoleRequirements(required_cells, suggested_order))
