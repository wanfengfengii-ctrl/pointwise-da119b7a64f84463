from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class Cell:
    row: int
    column: int

    @classmethod
    def from_pair(cls, value: object) -> 'Cell':
        if isinstance(value, cls):
            row, column = value.row, value.column
        elif isinstance(value, list) and len(value) == 2:
            row, column = value
        else:
            raise ValueError('a cell must be a [row, column] pair')
        if type(row) is not int or type(column) is not int:
            raise ValueError('cell coordinates must be integers')
        return cls(row, column)

    def pair(self) -> list[int]:
        return [self.row, self.column]


@dataclass(frozen=True)
class Grid:
    width: int
    height: int

    def contains(self, cell: Cell) -> bool:
        return 0 <= cell.row < self.height and 0 <= cell.column < self.width


def validate_grid(width: object, height: object) -> Grid:
    if type(width) is not int or type(height) is not int or width < 1 or height < 1:
        raise ValueError('width and height must be positive integers')
    return Grid(width, height)


def require_cell_in_grid(grid: Grid, value: object) -> Cell:
    cell = Cell.from_pair(value)
    if not grid.contains(cell):
        raise ValueError('cell is outside the rectangle')
    return cell
