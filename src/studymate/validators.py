"""Normalize user input and enforce the shared record rules."""
import math
import re
from datetime import date

IMPORT_REQUIRED = ('kind', 'course', 'title', 'due_date', 'estimated_hours')
IMPORT_OPTIONAL = ('completed_hours', 'status', 'revision_days', 'lead_days')


def validate_date(value: str) -> date:
    """Parse an exact ISO calendar date, including historical dates."""
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        raise ValueError('due/as-of date must use YYYY-MM-DD')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'invalid calendar date: {value}') from exc


def validate_course(value: str) -> str:
    """Validate and normalize a course name or code."""
    if not isinstance(value, str):
        raise ValueError('course must be text')

    value = ' '.join(value.split()).upper()

    if not re.fullmatch(r'[\w &()./\-]{1,50}', value):
        raise ValueError('Course must contain 1–50 valid characters')

    if not any(char.isalnum() for char in value):
        raise ValueError('Course must contain letters or numbers')

    return value


def validate_title(value: str) -> str:
    """Return a nonempty, trimmed title of at most 120 characters."""
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 120:
        raise ValueError('title must contain 1–120 characters after trimming')
    return value.strip()


def validate_hours(value: float | str, field: str, positive: bool) -> float:
    """Accept only finite numeric hours with the specified lower bound."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f'{field} must be a finite number')
    try:
        result = float(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(f'{field} must be a finite number') from exc
    if not math.isfinite(result) or result < 0 or (positive and result == 0):
        bound = 'positive' if positive else 'nonnegative'
        raise ValueError(f'{field} must be a finite {bound} number')
    return result


def validate_days(value: int | str, field: str, minimum: int) -> int:
    """Validate an integer offset or window without truncating decimals."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f'{field} must be an integer from {minimum} to 365')
    if isinstance(value, str) and not re.fullmatch(r'[0-9]+', value):
        raise ValueError(f'{field} must be an integer from {minimum} to 365')
    try:
        result = int(value)
    except ValueError as exc:
        raise ValueError(f'{field} must be an integer from {minimum} to 365') from exc
    if not minimum <= result <= 365:
        raise ValueError(f'{field} must be an integer from {minimum} to 365')
    return result


def normalize_date(value: str) -> str:
    """Turn DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY or YYYY/MM/DD into YYYY-MM-DD.

    Day-first is assumed for the first form; anything else is returned unchanged
    so validate_date can reject it with its usual message.
    """
    value = value.strip()
    day_first = re.fullmatch(r'([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})', value)
    if day_first:
        day, month, year = day_first.groups()
        return f'{year}-{int(month):02d}-{int(day):02d}'
    year_first = re.fullmatch(r'([0-9]{4})[/.]([0-9]{1,2})[/.]([0-9]{1,2})', value)
    if year_first:
        year, month, day = year_first.groups()
        return f'{year}-{int(month):02d}-{int(day):02d}'
    return value


def clean_import_row(raw: dict) -> tuple[dict, str, bool]:
    """Normalize one messy CSV row; return (fields, kind, was_fixed)."""
    if None in raw:
        raise ValueError('row has more values than header columns')
    seen = {}
    for key, value in raw.items():
        name = (key or '').strip().lower().replace(' ', '_')
        seen[name] = (value or '').strip()
    row = {key: value for key, value in seen.items()
           if key in IMPORT_REQUIRED + IMPORT_OPTIONAL and value != ''}
    missing = [key for key in IMPORT_REQUIRED if key not in row]
    if missing:
        raise ValueError(f"missing values: {', '.join(missing)}")
    before = dict(row)
    row['kind'] = row['kind'].casefold()
    row['course'] = validate_course(row['course'])
    row['due_date'] = normalize_date(row['due_date'])
    for field in ('estimated_hours', 'completed_hours'):
        if field in row:
            row[field] = row[field].replace(',', '.')
    if 'status' in row:
        row['status'] = re.sub(r'[\s-]+', '_', row['status'].casefold())
    fixed = row != before
    kind = row.pop('kind')
    return row, kind, fixed
