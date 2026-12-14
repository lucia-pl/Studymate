"""Business logic: add, find, update, delete, import and purge tasks."""
from datetime import date
from pathlib import Path

from studymate import storage, validators
from studymate.models import Assignment, Exam, StudyItem

KINDS = {'exam': Exam, 'assignment': Assignment}
COMMON_FIELDS = {'course', 'title', 'due_date', 'estimated_hours', 'completed_hours', 'status', 'id'}


class StudyService:
    """Keeps the data file and its tasks together. The CLI and the menu both use it."""

    def __init__(self, path) -> None:
        """Load every task now, so a damaged file fails before any change."""
        self.path = Path(path)
        self.items = storage.load(self.path)

    def replace_items(self, items: list[StudyItem]) -> None:
        """Save first; if saving fails, the tasks in memory stay as they were."""
        storage.save(self.path, items)
        self.items = list(items)

    def _build(self, kind: str, fields: dict) -> StudyItem:
        """Create an Exam or Assignment, rejecting fields that belong to the other kind."""
        if kind not in KINDS:
            raise ValueError("kind must be 'exam' or 'assignment'")
        extra_field = 'revision_days' if kind == 'exam' else 'lead_days'
        unknown = set(fields) - COMMON_FIELDS - {extra_field}
        if unknown:
            raise ValueError(f'fields do not belong to {kind}: {", ".join(sorted(unknown))}')
        return KINDS[kind](**fields)

    def _duplicate_key(self, item: StudyItem) -> tuple:
        """Two tasks are the same if kind, course, title (any case) and due date match."""
        return (item.kind, item.course, item.title.lower(), item.due_date)

    def _find(self, item_id: str) -> StudyItem:
        """Return the task with this id, or raise ValueError."""
        by_id = {item.id: item for item in self.items}
        if item_id not in by_id:
            raise ValueError(f'unknown id: {item_id}')
        return by_id[item_id]

    def add(self, kind: str, **fields) -> StudyItem:
        """Validate a new task, add it and save."""
        item = self._build(kind, fields)
        self.replace_items(self.items + [item])
        return item

    def filter(self, search: str | None = None, kind: str | None = None,
               course: str | None = None, status: str | None = None) -> list[StudyItem]:
        """Return the tasks that match every given filter, soonest due date first."""
        if course is not None:
            course = validators.validate_course(course)
        text = search.strip().lower() if search else ''
        matches = [
            item for item in self.items
            if (kind is None or item.kind == kind)
            and (course is None or item.course == course)
            and (status is None or item.status == status)
            and (text in item.title.lower() or text in item.course.lower())
        ]
        return sorted(matches, key=lambda item: (item.due_date, item.id))

    def update(self, item_id: str, *, skip_unchanged: bool = False, **changes) -> StudyItem:
        """Change some fields of one task. The whole task is validated again before saving.

        With skip_unchanged=True, an edit that leaves every value the same returns the
        existing task without saving.
        """
        if not changes:
            raise ValueError('update requires at least one change')
        if 'id' in changes or 'kind' in changes:
            raise ValueError('id and kind cannot be changed')
        current = self._find(item_id)
        data = current.to_dict()
        data.update(changes)
        revised = StudyItem.from_dict(data)
        if skip_unchanged and revised.to_dict() == current.to_dict():
            return current
        self.replace_items([revised if item.id == item_id else item for item in self.items])
        return revised

    def delete(self, item_id: str) -> StudyItem:
        """Remove one task and save."""
        item = self._find(item_id)
        self.replace_items([other for other in self.items if other.id != item_id])
        return item

    def import_csv(self, path, dry_run: bool = False) -> dict:
        """Clean and import CSV rows. Bad rows and duplicates are skipped and counted."""
        rows = storage.read_csv_rows(Path(path))
        seen = {self._duplicate_key(item) for item in self.items}
        accepted, rejected = [], []
        duplicates = fixed = 0
        for row_number, raw in rows:
            try:
                fields, kind, was_fixed = validators.clean_import_row(raw)
                item = self._build(kind, fields)
            except (ValueError, TypeError, KeyError) as error:
                rejected.append({'row': row_number, 'reason': str(error)})
                continue
            key = self._duplicate_key(item)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            accepted.append(item)
            if was_fixed:
                fixed += 1
        if accepted and not dry_run:
            self.replace_items(self.items + accepted)
        return {'read': len(rows), 'imported': len(accepted), 'fixed': fixed,
                'duplicates': duplicates, 'rejected': rejected, 'dry_run': dry_run}

    def purge_overdue(self, as_of: date, kind: str | None = None, apply: bool = False):
        """Preview overdue tasks, or (apply=True) back up the file and delete them.

        Preview returns the list of overdue tasks. Apply returns (deleted_tasks, backup_path);
        backup_path is None when nothing was overdue, because nothing changed.
        """
        overdue = [item for item in self.filter(kind=kind) if item.is_overdue(as_of)]
        if not apply:
            return overdue
        if not overdue:
            return overdue, None
        backup_path = storage.backup(self.path)
        overdue_ids = {item.id for item in overdue}
        self.replace_items([item for item in self.items if item.id not in overdue_ids])
        return overdue, backup_path
