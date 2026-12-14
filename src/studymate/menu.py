"""Interactive StudyMate commands and in-session change history."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
import sys
from typing import TypeVar
from . import reports, storage, validators
from .config import CONFIG_PATH, Settings, check_separate_path, save_settings, validate_data_path
from .models import StudyItem
from .services import StudyService
from .terminal import Table, display_text

T = TypeVar('T')
Snapshot = tuple[StudyItem, ...]
EDIT_FIELDS = (
    ('title', 'Title'),
    ('course', 'Course'),
    ('due_date', 'Due date'),
    ('estimated_hours', 'Estimated hours'),
    ('completed_hours', 'Completed hours'),
    ('status', 'Status'),
)
OFFSETS = {
    'assignment': ('lead_days', 'Lead days'),
    'exam': ('revision_days', 'Revision days'),
}
STATUS_HINT = 'pending, in_progress, completed'


@dataclass(frozen=True)
class Change:
    label: str
    before: Snapshot
    after: Snapshot


class _Back(Exception):
    """Return to the main menu without completing the current action."""


def _ask(prompt: str, *, default: str | None = None) -> str:
    hint = '' if default is None else f' [{default}]'
    answer = input(f'{prompt}{hint} (B to cancel): ').strip()
    if answer.casefold() == 'b':
        raise _Back
    if answer.casefold() == r'\b':
        return answer[1:]
    return answer if answer or default is None else default


def _validated(prompt: str, validate: Callable[[str], T], *, default: str | None = None) -> T:
    while True:
        value = _ask(prompt, default=default)
        try:
            return validate(value)
        except ValueError as exc:
            print(f'Error: {exc}')


def _choose(prompt: str, choices: tuple[str, ...] | Mapping[str, object],
            *, default: str | None = None) -> str:
    while True:
        answer = _ask(prompt, default=default).casefold()
        if answer in choices:
            return answer
        print('Choose one of the displayed options.')


def _confirm(prompt: str) -> bool:
    return _choose(f'{prompt} [y/N]', ('', 'y', 'yes', 'n', 'no')) in ('y', 'yes')


def _as_of() -> date:
    return _validated('As-of date (YYYY-MM-DD)', validators.validate_date,
                      default=date.today().isoformat())


def _path(prompt: str) -> Path:
    while True:
        value = _ask(prompt)
        if value:
            try:
                return Path(value).expanduser()
            except RuntimeError as exc:
                print(f'Error: {exc}')
        else:
            print('Enter a file path.')


def _status(value: str) -> str:
    value = value.casefold()
    if not StudyItem.is_valid_status(value):
        raise ValueError(f'Choose a status: {STATUS_HINT}')
    return value


def _value_text(value: str | float | int) -> str:
    return str(value).removesuffix('.0') if isinstance(value, float) else str(value)


def _count_tasks(count: int) -> str:
    return f'{count} {"task" if count == 1 else "tasks"}'


def _show_tasks(items: list[StudyItem]) -> None:
    print('\n' + reports.render_tasks(items, numbered=True))


def run_menu(service: StudyService, settings: Settings, config_path: Path) -> int:
    """Run the interactive command with the resolved settings."""
    StudyMenu(service, settings, config_path).run()
    return 0


class StudyMenu:
    """Run numbered workflows against a single store, with session-local history."""

    def __init__(self, service: StudyService, settings: Settings = Settings(),
                 config_path: Path = CONFIG_PATH) -> None:
        self.service = service
        self.settings = settings
        self.config_path = config_path
        self.undo_stack: list[Change] = []
        self.redo_stack: list[Change] = []

    def run(self) -> None:
        actions = {
            '1': self._view, '2': self._search, '3': self._add, '4': self._edit,
            '5': self._delete, '6': self._report, '7': self._transfer, '8': self._maintenance,
            '9': self._settings, 'u': self._undo, 'r': self._redo,
        }
        try:
            while True:
                self._show()
                choice = input('Choose an option > ').strip().casefold()
                if choice in ('q', '0'):
                    return
                if choice not in actions:
                    print('Choose 1–9, U, R, Q or 0.')
                    continue
                try:
                    self._check_store()
                    actions[choice]()
                except _Back:
                    pass
                except (ValueError, OSError) as exc:
                    print(f'Error: {exc}')
        except (EOFError, KeyboardInterrupt):
            print()

    def _show(self) -> None:
        undo = self.undo_stack[-1].label if self.undo_stack else 'nothing to undo'
        redo = self.redo_stack[-1].label if self.redo_stack else 'nothing to redo'
        print('\nStudyMate')
        print('──────────────────────────────────────────')
        print('1 View tasks         4 Edit task')
        print('2 Search tasks       5 Delete task')
        print('3 Add task           6 Reports')
        print()
        print('7 Import / export    8 Backup / clean up')
        print('9 Settings')
        print()
        print(f'U Undo    {display_text(undo)}')
        print(f'R Redo    {display_text(redo)}')
        print()
        print('Q Quit (or 0)')

    def _settings(self) -> None:
        draft = self.settings
        numbers = {
            '2': ('agenda_days', 'Agenda days', 1),
            '3': ('default_revision_days', 'Exam revision days', 1),
            '4': ('default_lead_days', 'Assignment lead days', 0),
            '5': ('next_limit', 'Upcoming task limit', 1),
        }
        while True:
            print('\nSettings')
            print(f'Active data file: {display_text(str(self.service.path))}')
            print(f'1 Default data file (next launch) [{display_text(str(draft.data_path))}]')
            for key, (field, label, _) in numbers.items():
                print(f'{key} {label} [{getattr(draft, field)}]')
            print(f"6 Show workload chart [{'ON' if draft.show_chart else 'OFF'}]")
            print(f"7 Show workload statistics [{'ON' if draft.show_stats else 'OFF'}]")
            print('8 Reset to defaults    9 Save settings    0 Back without saving')
            choice = _choose('Setting', tuple('0123456789'))
            if choice == '0':
                return
            if choice == '1':
                path = _validated('Default data file', lambda value: validate_data_path(value, self.config_path),
                                  default=str(draft.data_path))
                draft = replace(draft, data_path=path)
            elif choice in numbers:
                field, label, minimum = numbers[choice]
                value = _validated(f'{label} ({minimum}–365)',
                                   lambda raw: validators.validate_days(raw, field, minimum),
                                   default=str(getattr(draft, field)))
                draft = replace(draft, **{field: value})
            elif choice == '6':
                draft = replace(draft, show_chart=not draft.show_chart)
            elif choice == '7':
                draft = replace(draft, show_stats=not draft.show_stats)
            elif choice == '8':
                draft = Settings()
            else:
                save_settings(self.config_path, draft)
                self.settings = draft
                print('Settings saved. The active data file stays unchanged until restart.')
                return

    def _check_store(self) -> None:
        """Stop a pending action if another invocation has changed the records."""
        current = storage.load(self.service.path)
        if [item.to_dict() for item in current] != [item.to_dict() for item in self.service.items]:
            self.service.items = current
            self.undo_stack.clear()
            self.redo_stack.clear()
            print('Data changed outside this menu. Reloaded tasks and cleared undo/redo. Choose the action again.')
            raise _Back

    def _before_change(self) -> Snapshot:
        self._check_store()
        return tuple(self.service.items)

    def _remember(self, before: Snapshot, label: str) -> None:
        # Service mutations construct new records instead of editing saved objects in place.
        self.undo_stack.append(Change(label, before, tuple(self.service.items)))
        self.redo_stack.clear()

    def _undo(self) -> None:
        if not self.undo_stack:
            print('Nothing to undo.')
            return
        change = self.undo_stack[-1]
        self.service.replace_items(change.before)
        self.redo_stack.append(self.undo_stack.pop())
        print(f'Undid {display_text(change.label)}')

    def _redo(self) -> None:
        if not self.redo_stack:
            print('Nothing to redo.')
            return
        change = self.redo_stack[-1]
        self.service.replace_items(change.after)
        self.undo_stack.append(self.redo_stack.pop())
        print(f'Redid {display_text(change.label)}')

    def _view(self) -> None:
        _show_tasks(self.service.filter())

    def _search(self) -> None:
        _show_tasks(self.service.filter(text=_ask('Search title or course')))

    def _select_task(self) -> StudyItem:
        items = self.service.filter()
        _show_tasks(items)
        if not items:
            raise _Back
        by_number = {str(number): item for number, item in enumerate(items, start=1)}
        by_id = {item.id: item for item in items}
        while True:
            answer = _ask('Select a task number or ID (id: prefix for numeric IDs)')
            if answer.startswith('id:'):
                item = by_id.get(answer[3:])
            else:
                item = by_number.get(answer) or by_id.get(answer)
            if item is not None:
                return item
            print('Choose a displayed task number or enter its ID.')

    def _add(self) -> None:
        print('1 Exam    2 Assignment')
        kind = 'exam' if _choose('Task type', ('1', '2')) == '1' else 'assignment'
        fields = {
            'title': _validated('Title', validators.validate_title),
            'course': _validated('Course (e.g. PY101)', validators.validate_course),
            'due_date': _validated('Due date (YYYY-MM-DD)', validators.validate_date).isoformat(),
            'estimated_hours': _validated('Estimated hours', lambda value: validators.validate_hours(
                value, 'estimated_hours', True)),
            'completed_hours': _validated('Completed hours', lambda value: validators.validate_hours(
                value, 'completed_hours', False), default='0'),
            'status': _validated(f'Status ({STATUS_HINT})', _status, default='pending'),
        }
        offset, label = OFFSETS[kind]
        days = self.settings.default_revision_days if kind == 'exam' else self.settings.default_lead_days
        while True:
            fields[offset] = _ask(label, default=str(days))
            before = self._before_change()
            try:
                item = self.service.add(kind, fields)
            except ValueError as exc:
                print(f'Error: {exc}')
                continue
            break
        self._remember(before, f'Add “{item.title}”')
        print(f'Added “{display_text(item.title)}”')

    def _edit(self) -> None:
        item = self._select_task()
        offset, offset_label = OFFSETS[item.kind]
        fields = (*EDIT_FIELDS, (offset, offset_label))
        choices = {str(number): field for number, field in enumerate(fields, start=1)}
        current = item.to_dict()
        print(f'\nEdit “{display_text(item.title)}”')
        header = ('#', 'FIELD', 'CURRENT')
        rows = [(number, label, _value_text(current[field]))
                for number, (field, label) in choices.items()]
        table = Table(header, rows, right=(0,), wrap=2)
        print(table.row(header))
        for row, (field, _) in zip(rows, choices.values(), strict=True):
            right = (0, 2) if isinstance(current[field], (int, float)) else (0,)
            print(table.row(row, right=right))
        field, label = choices[_choose('Field number', choices)]
        old = _value_text(current[field])
        prompt = f'{label} (current: {display_text(old)})'
        if field == 'status':
            prompt += f' ({STATUS_HINT})'
        elif field == 'due_date':
            prompt += ' (YYYY-MM-DD)'
        prompt += ' (Enter to keep)'
        while True:
            entered = _ask(prompt)
            if not entered:
                print('No changes to save.')
                return
            before = self._before_change()
            try:
                updated = self.service.update(item.id, {field: entered}, skip_unchanged=True)
            except ValueError as exc:
                print(f'Error: {exc}')
                continue
            break
        if updated is item:
            print('No changes to save.')
            return
        new = _value_text(updated.to_dict()[field])
        change = f'{old} → {new}'
        if field == 'estimated_hours':
            detail = f'{change} hours'
        elif field == 'completed_hours':
            detail = f'{change} completed hours'
        else:
            detail = f'{label.lower()}: {change}'
        self._remember(before, f'Edit “{item.title}” ({detail})')
        print(f'Saved “{display_text(updated.title)}” · {label}: {display_text(change)}')

    def _delete(self) -> None:
        item = self._select_task()
        if not _confirm(f'Delete “{display_text(item.title)}” (ID: {display_text(item.id)})?'):
            print('Cancelled.')
            return
        before = self._before_change()
        self.service.delete(item.id)
        self._remember(before, f'Delete “{item.title}”')
        print(f'Deleted “{display_text(item.title)}”')

    def _report(self) -> None:
        print('1 Agenda    2 Workload    3 What to start next')
        choice = _choose('Select a report', ('1', '2', '3'))
        items = self.service.items
        color = sys.stdout.isatty()
        if choice == '1':
            days = _validated('Window in days', lambda value: validators.validate_days(value, 'days', 1),
                              default=str(self.settings.agenda_days))
            print('\n' + reports.render_agenda(reports.agenda(items, date.today(), days), color=color))
        elif choice == '2':
            chart, stats = self.settings.show_chart, self.settings.show_stats
            prompt = f'Chart: {chart}, statistics: {stats}. Show both? (Y both, N neither, Enter keeps defaults)'
            answer = _choose(prompt, ('', 'y', 'yes', 'n', 'no'))
            if answer:
                chart = stats = answer in ('y', 'yes')
            print('\n' + reports.render_workload(reports.workload(items), chart=chart, color=color))
            if stats:
                print('\n' + reports.render_stats(reports.course_stats(items), color=color))
        else:
            print('\n' + reports.render_next(reports.next_up(items, date.today(), self.settings.next_limit), color=color))

    def _transfer(self) -> None:
        print('1 Preview CSV import    2 Import CSV    3 Export CSV')
        choice = _choose('Select an import or export option', ('1', '2', '3'))
        if choice == '3':
            path = _path('CSV output path')
            check_separate_path(path, self.config_path)
            if path.exists() and not _confirm(f'Overwrite {path}?'):
                print('Cancelled.')
                return
            self._check_store()
            storage.export_csv(path, self.service.items, source=self.service.path)
            print(f'Exported {_count_tasks(len(self.service.items))} to {path}')
            return
        path = _path('CSV input path')
        if choice == '1':
            report = self.service.import_csv(path, dry_run=True)
            print('\n' + reports.render_import(report, dry_run=True))
            return
        before = self._before_change()
        report = self.service.import_csv(path)
        if report['imported']:
            self._remember(before, f"Import {_count_tasks(report['imported'])}")
        print('\n' + reports.render_import(report))

    def _maintenance(self) -> None:
        print('1 Create backup    2 Clean up overdue tasks')
        choice = _choose('Select a backup or cleanup option', ('1', '2'))
        if choice == '1':
            print(f'Backup saved to {storage.backup(self.service.path)}')
            return
        as_of = _as_of()
        print('1 All task types    2 Exam    3 Assignment')
        kinds = {'1': None, '2': 'exam', '3': 'assignment'}
        kind = kinds[_choose('Task type', kinds, default='1')]
        overdue, _ = self.service.purge_overdue(as_of, kind)
        if not overdue:
            print('No overdue tasks.')
            return
        noun = 'task' if len(overdue) == 1 else 'tasks'
        summary = f'{len(overdue)} overdue {noun}'
        print(f'Would delete {summary}:')
        _show_tasks(overdue)
        if not _confirm('Create a backup and delete these tasks?'):
            print('Cancelled.')
            return
        before = self._before_change()
        _, backup = self.service.purge_overdue(as_of, kind, apply=True)
        self._remember(before, f'Clean up {summary}')
        print(f'Deleted {summary}. Backup saved to {backup}')
