"""Study records with type-specific action dates and JSON round trips."""
from __future__ import annotations
from datetime import date, timedelta
from uuid import uuid4
from typing import Any
from . import validators as v


class StudyItem:
    """Common validated state for an exam or assignment."""

    kind = 'base'

    def __init__(self, *, course: str, title: str, due_date: str,
                 estimated_hours: float, completed_hours: float = 0,
                 status: str = 'pending', id: str | None = None) -> None:
        """Validate a complete item before exposing it to persistence."""
        self.id = uuid4().hex if id is None else id
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError('id must be a nonempty string')
        self.course = v.validate_course(course)
        self.title = v.validate_title(title)
        self.due_date = v.validate_date(due_date)
        self.estimated_hours = v.validate_hours(estimated_hours, 'estimated_hours', True)
        self.completed_hours = v.validate_hours(completed_hours, 'completed_hours', False)
        if not self.is_valid_status(status):
            raise ValueError('status must be pending, in_progress, or completed')
        self.status = status

    @staticmethod
    def is_valid_status(value: str) -> bool:
        """Check an explicit workflow state; hours never change it."""
        return isinstance(value, str) and value in ('pending', 'in_progress', 'completed')

    def action_date(self) -> date:
        """Return the default start date, overridden by both record types."""
        return self.due_date

    def _start_before(self, days: int) -> date:
        """Subtract a validated offset with a clear calendar-bound error."""
        try:
            return self.due_date - timedelta(days=days)
        except OverflowError as exc:
            raise ValueError('action date falls before year 0001; reduce the day offset') from exc

    def remaining_hours(self) -> float:
        """Compute uncompleted effort, clamped at zero."""
        return 0.0 if self.status == 'completed' else max(self.estimated_hours - self.completed_hours, 0.0)

    def is_overdue(self, as_of: date) -> bool:
        """Exclude completed items and dates that are due today."""
        return self.status != 'completed' and self.due_date < as_of

    def __str__(self) -> str:
        """Describe enough state to identify a record in list/search output."""
        return (f'{self.id} | {self.kind} | {self.course} | {self.title} | '
                f'due {self.due_date.isoformat()} | {self.status} | '
                f'{self.remaining_hours():g}h remaining')

    def to_dict(self) -> dict:
        """Serialize public fields and the applicable subtype offset."""
        data = dict(id=self.id, kind=self.kind, course=self.course, title=self.title,
                    due_date=self.due_date.isoformat(), estimated_hours=self.estimated_hours,
                    completed_hours=self.completed_hours, status=self.status)
        if self.kind == 'exam':
            data['revision_days'] = self.revision_days
        elif self.kind == 'assignment':
            data['lead_days'] = self.lead_days
        return data

    @classmethod
    def from_dict(cls, data: dict) -> StudyItem:
        """Restore the right subtype, rejecting incomplete or unknown schemas."""
        if not isinstance(data, dict):
            raise ValueError('record must be an object')
        kind = data.get('kind')
        if not isinstance(kind, str) or kind not in ('exam', 'assignment'):
            raise ValueError(f'unknown kind: {kind!r}')
        specific = 'revision_days' if kind == 'exam' else 'lead_days'
        fields = {'id', 'kind', 'course', 'title', 'due_date', 'estimated_hours', 'completed_hours', 'status', specific}
        if set(data) != fields:
            missing, extra = fields - set(data), set(data) - fields
            raise ValueError(f'invalid record fields; missing={sorted(missing)}, extra={sorted(extra)}')
        if data['id'] is None:
            raise ValueError('saved record id must be a nonempty string')
        values = {key: value for key, value in data.items() if key != 'kind'}
        subtype = Exam if kind == 'exam' else Assignment
        return subtype(**values)


class Exam(StudyItem):
    """An exam that needs a revision period before its date."""

    kind = 'exam'

    def __init__(self, *, revision_days: int = 7, **kwargs: Any) -> None:
        """Initialize shared state with super and validate revision days."""
        super().__init__(**kwargs)
        self.revision_days = v.validate_days(revision_days, 'revision_days', 1)
        self.action_date()

    def action_date(self) -> date:
        """Start revision the specified number of days before the exam."""
        return self._start_before(self.revision_days)


class Assignment(StudyItem):
    """An assignment that should be started before the deadline."""

    kind = 'assignment'

    def __init__(self, *, lead_days: int = 3, **kwargs: Any) -> None:
        """Initialize shared state with super and validate the lead time."""
        super().__init__(**kwargs)
        self.lead_days = v.validate_days(lead_days, 'lead_days', 0)
        self.action_date()

    def action_date(self) -> date:
        """Start work the specified number of days before the deadline."""
        return self._start_before(self.lead_days)