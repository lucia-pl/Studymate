"""Deterministic agenda, workload, next-up and import reports with text rendering."""
from datetime import date, timedelta
import math
from statistics import mean, median, pstdev
from .models import StudyItem
from .terminal import Table, paint
from .validators import validate_days

# ANSI colour codes: only used when a caller asks for colour (a real terminal)
BOLD = '\033[1m'
RED, GREEN, YELLOW, CYAN = '\033[31m', '\033[32m', '\033[33m', '\033[36m'


def agenda(items: list[StudyItem], as_of: date, days: int = 7) -> dict[str, list[StudyItem]]:
    """Group unfinished items into overdue and actionable within an inclusive window."""
    days = validate_days(days, 'days', 1)
    try:
        end = as_of + timedelta(days=days - 1)
    except OverflowError as exc:
        raise ValueError('agenda window extends beyond year 9999') from exc
    groups: dict[str, list[StudyItem]] = {'overdue': [], 'upcoming': []}
    for item in sorted(items, key=lambda item: (item.due_date, item.id)):
        if item.status == 'completed':
            continue
        if item.is_overdue(as_of):
            groups['overdue'].append(item)
        elif as_of <= item.due_date <= end or item.action_date() <= end:
            groups['upcoming'].append(item)
    return groups


def workload(items: list[StudyItem]) -> dict:
    """Sum remaining effort and count unfinished items for each course."""
    by_course: dict[str, dict] = {}
    for item in items:
        if item.status == 'completed':
            continue
        row = by_course.setdefault(item.course, dict(course=item.course, remaining_hours=0.0, count=0))
        row['remaining_hours'] += item.remaining_hours()
        row['count'] += 1
    courses = sorted(by_course.values(), key=lambda row: (-row['remaining_hours'], row['course']))
    total = sum(row['remaining_hours'] for row in courses)
    if not math.isfinite(total):
        raise ValueError('workload total exceeds the supported numeric range')
    return dict(courses=courses, remaining_hours=total, count=sum(row['count'] for row in courses))


def next_up(items: list[StudyItem], as_of: date, limit: int = 5) -> list[dict]:
    """Rank unfinished items: current work first, overdue items at the end."""
    limit = validate_days(limit, 'limit', 1)
    unfinished = [item for item in items if item.status != 'completed']
    ranked = sorted(unfinished, key=lambda item: (item.due_date < as_of, item.action_date(),
                                                  item.due_date, item.id))
    return [dict(item=item,
                 start_in=(item.action_date() - as_of).days,
                 overdue=item.due_date < as_of,
                 hours_per_day=item.remaining_hours() / max((item.due_date - as_of).days, 1))
            for item in ranked[:limit]]


def course_stats(items: list[StudyItem]) -> dict[str, dict[str, float]]:
    """Summarize remaining hours over each course's full set of unfinished tasks."""
    hours: dict[str, list[float]] = {}
    for item in items:
        if item.status != 'completed':
            hours.setdefault(item.course, []).append(item.remaining_hours())
    return {
        course: dict(mean=mean(values), median=median(values), maximum=max(values), pstdev=pstdev(values))
        for course, values in sorted(hours.items())
    }


def _record_table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> tuple[Table, bool]:
    """Keep long IDs on a detail line when the title needs more room."""
    right = (0, len(header) - 1) if header[0] == '#' else (len(header) - 1,)
    table = Table(header, rows, right=right, wrap=3)
    if header[0] == 'ID' and table.available(3) < min(table.natural_widths[3], 18):
        table = Table(header[1:], [row[1:] for row in rows], right=(len(header) - 2,), wrap=2)
        return table, True
    return table, False


def _record_line(table: Table, row: tuple[str, ...], compact: bool) -> str:
    """Move the ID below the row when horizontal space is limited."""
    if compact:
        return f'{table.row(row[1:])}\n{table.detail(f"ID: {row[0]}")}'
    return table.row(row)


def render_tasks(items: list[StudyItem], *, numbered: bool = False) -> str:
    """Render a task list used by search, selection and cleanup previews."""
    if not items:
        return 'No tasks found.' if numbered else 'No tasks.'
    header = ('#' if numbered else 'ID', 'TYPE', 'COURSE', 'TITLE', 'DUE', 'STATUS', 'LEFT')
    rows = [(str(number) if numbered else item.id, item.kind, item.course, item.title,
             item.due_date.isoformat(), item.status, f'{item.remaining_hours():g}h')
            for number, item in enumerate(items, start=1)]
    table, compact = _record_table(header, rows)
    return '\n'.join([table.row(table.header), *(_record_line(table, row, compact) for row in rows)])


def render_agenda(groups: dict[str, list[StudyItem]], color: bool = False) -> str:
    """Render upcoming and overdue tasks using the same column widths."""
    header = ('ID', 'TYPE', 'COURSE', 'TITLE', 'START', 'DUE', 'LEFT')
    sections = {
        key: [(item.id, item.kind, item.course, item.title, item.action_date().isoformat(),
               item.due_date.isoformat(), f'{item.remaining_hours():g}h') for item in groups[key]]
        for key in ('upcoming', 'overdue')
    }
    table, compact = _record_table(header, sections['upcoming'] + sections['overdue'])
    lines = []
    for key, heading, style in (('upcoming', 'UPCOMING / START BY WINDOW END', GREEN),
                                ('overdue', 'OVERDUE', RED)):
        lines.append(paint(heading, style, color))
        if sections[key]:
            lines.append(table.row(table.header))
            lines.extend(_record_line(table, row, compact) for row in sections[key])
        else:
            lines.append('  None.')
    return '\n'.join(lines)


def render_workload(result: dict, chart: bool = False, color: bool = False) -> str:
    """Render an aligned table of totals and an optional coloured bar chart."""
    courses = result['courses']
    header = ('COURSE', 'REMAINING', 'UNFINISHED')
    rows = [(row['course'], f"{row['remaining_hours']:g}h", str(row['count'])) for row in courses]
    rows.append(('TOTAL', f"{result['remaining_hours']:g}h", str(result['count'])))
    overview = Table(header, rows, right=(1, 2)).render(rows)
    if not chart or not courses:
        return overview

    top = max(row['remaining_hours'] for row in courses)
    chart_rows = []
    bar_styles = []
    for row in courses:
        share = row['remaining_hours'] / top if top > 0 else 0
        chart_rows.append((row['course'], '█' * round(share * 30), f"{row['remaining_hours']:g}h"))
        bar_styles.append(RED if share >= 0.9 else YELLOW if share >= 0.5 else GREEN)
    chart_table = Table(('COURSE', 'BAR', 'REMAINING'), chart_rows, right=(2,))
    lines = [overview, '', paint('CHART: remaining hours per course (longest bar = most work)', BOLD, color),
             chart_table.row(chart_table.header)]
    for row, style in zip(chart_rows, bar_styles, strict=True):
        lines.append(chart_table.row(row, styles={0: CYAN, 1: style} if color else None))
    return '\n'.join(lines)


def _decimal(value: float) -> str:
    """Format statistics to one decimal place with compact notation for large values."""
    return f'{value:.1f}' if abs(value) < 1e10 else f'{value:g}'


def render_stats(stats: dict[str, dict[str, float]], color: bool = False) -> str:
    """Render aligned per-course statistics under a short heading."""
    if not stats:
        return 'No unfinished items for statistics.'
    header = ('COURSE', 'MEAN', 'MEDIAN', 'MAX', 'POPULATION SD')
    rows = [(course, f"{_decimal(values['mean'])}h", f"{values['median']:g}h",
             f"{values['maximum']:g}h", f"{values['pstdev']:g}h") for course, values in stats.items()]
    table = Table(header, rows, right=(1, 2, 3, 4))
    lines = [paint('STATISTICS: Mean, Median, Max and SD of hours left per unfinished task', BOLD, color),
             table.row(header)]
    lines.extend(table.row(row, styles={0: CYAN} if color else None) for row in rows)
    return '\n'.join(lines)


def render_next(rows: list[dict], color: bool = False) -> str:
    """Render the ranked start list, or a message when nothing is pending."""
    if not rows:
        return 'Nothing to start.'

    tasks = []
    when_styles = []
    for rank, row in enumerate(rows, start=1):
        item = row['item']
        if row['overdue']:
            when, style = 'OVERDUE', RED
        elif row['start_in'] <= 0:
            when, style = 'START NOW', YELLOW
        else:
            when, style = f"start in {row['start_in']}d", GREEN
        per_day = '—' if row['overdue'] else f"~{_decimal(row['hours_per_day'])}h/day"
        tasks.append((str(rank), when, item.course, item.title, item.due_date.isoformat(),
                      f'{item.remaining_hours():g}h', per_day))
        when_styles.append(style)
    header = ('#', 'WHEN', 'COURSE', 'TITLE', 'DUE', 'LEFT', 'PER DAY')
    table = Table(header, tasks, right=(0, 5, 6), wrap=3)
    lines = [table.row(header)]
    lines.extend(table.row(row, styles={1: style} if color else None)
                 for row, style in zip(tasks, when_styles, strict=True))
    return '\n'.join(lines)


def render_import(report: dict, dry_run: bool = False) -> str:
    """Render the CSV cleaning totals and a table of rejected rows."""
    rejected = report['rejected']
    totals = [('Rows read', str(report['read'])), ('Imported', str(report['imported'])),
              ('Fixed', str(report['fixed'])), ('Duplicates', str(report['duplicates'])),
              ('Rejected', str(len(rejected)))]
    sections = ['DRY RUN (nothing saved).'] if dry_run else []
    sections.append(Table(('RESULT', 'COUNT'), totals, right=(1,)).render(totals))
    if rejected:
        rows = [(str(entry['row']), entry['reason']) for entry in rejected]
        sections.append(Table(('ROW', 'REASON'), rows, right=(0,), wrap=1).render(rows))
    return '\n\n'.join(sections)
