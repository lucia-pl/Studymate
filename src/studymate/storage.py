"""JSON persistence, CSV exports and unique byte-preserving backups."""
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
from .models import StudyItem

CSV_FIELDS = ['id', 'kind', 'course', 'title', 'due_date', 'estimated_hours',
              'completed_hours', 'status', 'revision_days', 'lead_days',
              'action_date', 'remaining_hours']


def load(path: Path) -> list[StudyItem]:
    """Load all records or reject the whole file without changing it."""
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return []
    except UnicodeError as exc:
        raise ValueError(f'{path}: data is not valid UTF-8') from exc
    try:
        records = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f'{path}: corrupted JSON: {exc}') from exc
    if not isinstance(records, list):
        raise ValueError(f'{path}: JSON must contain a list of records')
    items, seen = [], set()
    for position, record in enumerate(records, start=1):
        try:
            item = StudyItem.from_dict(record)
            if item.id in seen:
                raise ValueError(f'duplicate id: {item.id}')
        except ValueError as exc:
            raise ValueError(f'{path}: record {position}: {exc}') from exc
        seen.add(item.id)
        items.append(item)
    return items


def save(path: Path, items: list[StudyItem]) -> None:
    """Write beside the destination, fsync, then atomically replace it."""
    save_json(path, [item.to_dict() for item in items])


def save_json(path: Path, values: list | dict) -> None:
    """Use the same atomic write for records and settings."""
    content = json.dumps(values, ensure_ascii=False,
                         indent=2, allow_nan=False) + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=path.parent, prefix='.records-',
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def export_csv(path: Path, items: list[StudyItem], *, source: Path) -> None:
    """Export a UTF-8 CSV without overwriting the JSON source or an alias."""
    if path.resolve() == source.resolve() or (path.exists() and source.exists() and path.samefile(source)):
        raise ValueError('CSV output must be different from the data file')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for item in items:
            row = item.to_dict()
            row.update(action_date=item.action_date().isoformat(), remaining_hours=item.remaining_hours())
            writer.writerow(row)


def read_csv_rows(path: Path) -> list[tuple[int, dict]]:
    """Read a CSV into (row number, dict) pairs; row 1 is the header."""
    try:
        with path.open(encoding='utf-8-sig', newline='') as stream:  # utf-8-sig accepts Excel's BOM
            reader = csv.DictReader(stream)
            if reader.fieldnames is None:
                raise ValueError(f'{path}: CSV is empty')
            return list(enumerate(reader, start=2))
    except UnicodeError as exc:
        raise ValueError(f'{path}: data is not valid UTF-8') from exc
    except csv.Error as exc:
        raise ValueError(f'{path}: malformed CSV: {exc}') from exc


def backup(path: Path) -> Path:
    """Copy the exact stored bytes into an exclusively created backup."""
    if not path.is_file():
        raise ValueError(f'No data file to back up: {path}')
    folder = path.parent / 'backups'
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = folder / f'{path.stem}_{stamp}_{uuid4().hex}.json'
    try:
        with path.open('rb') as source, target.open('xb') as output:
            shutil.copyfileobj(source, output)
    except OSError:
        target.unlink(missing_ok=True)
        raise
    return target