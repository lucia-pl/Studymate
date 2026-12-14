"""Fit terminal tables to display columns and quote text that could break a row."""
from collections.abc import Sequence
from shutil import get_terminal_size
from unicodedata import category, east_asian_width


def display_text(text: str) -> str:
    """Keep record text on its row without executing terminal control characters."""
    escapes = {'|': r'\x7c', '\\': r'\\', '\n': r'\n', '\r': r'\r', '\t': r'\t'}
    return ''.join(escapes.get(char, char if char.isprintable() else ascii(char)[1:-1])
                   for char in text)


def _char_width(char: str) -> int:
    """Estimate the terminal cells occupied by one Unicode character."""
    if category(char).startswith('M'):
        return 0
    return 2 if east_asian_width(char) in ('W', 'F') else 1


def _width(text: str) -> int:
    """Count display cells rather than Unicode code points."""
    return sum(map(_char_width, text))


def _wrap(text: str, width: int) -> list[str]:
    """Wrap without splitting a base character from adjoining marks."""
    lines = []
    while True:
        used = 0
        for end, char in enumerate(text):
            used += _char_width(char)
            if used > width:
                break
        else:
            lines.append(text)
            return lines
        boundary = text.rfind(' ', 0, end + 1)
        if boundary > 0:
            lines.append(text[:boundary])
            text = text[boundary + 1:]
        else:
            lines.append(text[:end])
            text = text[end:]


def paint(text: str, style: str, color: bool) -> str:
    """Add trusted terminal colour after text has been measured."""
    return f'{style}{text}\033[0m' if style and color else text


class Table:
    """Share display widths across all rows, including rows in different sections."""

    def __init__(self, header: Sequence[str], rows: Sequence[Sequence[str]], *,
                 right: tuple[int, ...] = (), wrap: int | None = None) -> None:
        """Measure the header and rows against the terminal width."""
        self.header = header
        self.right = right
        self.columns = get_terminal_size(fallback=(80, 24)).columns
        self.natural_widths = [max(_width(display_text(value)) for value in column)
                               for column in zip(header, *rows, strict=True)]
        self.widths = self.natural_widths.copy()
        if wrap is not None:
            self.widths[wrap] = min(self.widths[wrap], max(12, self.available(wrap)))
        self._fit_columns()

    def _fit_columns(self) -> None:
        """Shrink the widest columns first, leaving room for wide characters."""
        budget = max(2, self.columns - 3 * (len(self.header) - 1))
        self.widths = [min(width, budget) for width in self.widths]
        excess = sum(self.widths) - budget
        while excess > 0:
            widest = self.widths.index(max(self.widths))
            if self.widths[widest] <= 2:
                # Each remaining column needs room for a double-width character.
                break
            self.widths[widest] -= 1
            excess -= 1

    def available(self, column: int) -> int:
        """Return the column's width budget after accounting for its neighbours."""
        other_width = sum(self.natural_widths) - self.natural_widths[column]
        return self.columns - other_width - 3 * (len(self.header) - 1)

    def detail(self, text: str) -> str:
        """Indent supplemental record text without losing long values."""
        return '\n'.join('  ' + line for line in _wrap(display_text(text), max(2, self.columns - 2)))

    def row(self, values: Sequence[str], *, styles: dict[int, str] | None = None,
            right: tuple[int, ...] | None = None) -> str:
        """Wrap and align cells before applying optional styles."""
        right = self.right if right is None else right
        cells = []
        for value, width in zip(values, self.widths, strict=True):
            text = display_text(value)
            cells.append(_wrap(text, width))
        lines = []
        for index in range(max(map(len, cells))):
            fields = []
            for column, (chunks, width) in enumerate(zip(cells, self.widths, strict=True)):
                text = chunks[index] if index < len(chunks) else ''
                padding = ' ' * (width - _width(text))
                if styles:
                    text = paint(text, styles.get(column, ''), bool(text))
                fields.append(padding + text if column in right else text + padding)
            lines.append(' | '.join(fields).rstrip())
        return '\n'.join(lines)

    def render(self, rows: Sequence[Sequence[str]]) -> str:
        """Format a header and its rows with shared column widths."""
        return '\n'.join([self.row(self.header), *(self.row(row) for row in rows)])
