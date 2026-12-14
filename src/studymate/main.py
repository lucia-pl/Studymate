"""Command-line entry point: parse the command, call the right layer, print the result."""
import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from studymate import config, reports, storage, validators
from studymate.menu import run_menu
from studymate.services import KINDS, StudyService

KIND_CHOICES = tuple(KINDS)
STATUSES = ('pending', 'in_progress', 'completed')


def add_record_options(parser: argparse.ArgumentParser, required: bool) -> None:
    """Declare the task fields once. add requires them; update does not."""
    parser.add_argument('--course', required=required, help='course code, for example PY101')
    parser.add_argument('--title', required=required, help='task title, 1-120 characters')
    parser.add_argument('--due', required=required, help='due date as YYYY-MM-DD')
    parser.add_argument('--hours', required=required, help='estimated hours, more than zero')
    parser.add_argument('--completed-hours', help='hours already done, zero or more')
    parser.add_argument('--status', help='pending, in_progress or completed')
    parser.add_argument('--revision-days', help='exams only: days of revision before the exam')
    parser.add_argument('--lead-days', help='assignments only: days of work before the deadline')


def add_filters(parser: argparse.ArgumentParser) -> None:
    """Declare the filters shared by list and search."""
    parser.add_argument('--kind', choices=KIND_CHOICES, help='only exams or only assignments')
    parser.add_argument('--course', help='only this course')
    parser.add_argument('--status', choices=STATUSES, help='only this status')


def build_parser() -> argparse.ArgumentParser:
    """Declare every command, its options and its help text."""
    parser = argparse.ArgumentParser(prog='studymate', description='Track exams and assignments offline.')
    parser.add_argument('--data', help='data file to use this time (place it before the command)')
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('menu', help='open the interactive menu')

    add = sub.add_parser('add', help='add an exam or assignment')
    add.add_argument('--kind', required=True, choices=KIND_CHOICES)
    add_record_options(add, required=True)

    listing = sub.add_parser('list', help='list tasks, soonest due date first')
    add_filters(listing)

    search = sub.add_parser('search', help='find tasks by title or course')
    search.add_argument('query', help='text to look for in the title or course')
    add_filters(search)

    update = sub.add_parser('update', help='change fields of one task')
    update.add_argument('id', help='id of the task')
    add_record_options(update, required=False)

    delete = sub.add_parser('delete', help='delete one task')
    delete.add_argument('id', help='id of the task')

    report = sub.add_parser('report', help='show the agenda, workload or next report')
    report_sub = report.add_subparsers(dest='report_name', required=True)
    agenda = report_sub.add_parser('agenda', help='upcoming and overdue tasks')
    agenda.add_argument('--as-of', help='reference date as YYYY-MM-DD (default: today)')
    agenda.add_argument('--days', type=int, help='number of days to look ahead')
    workload = report_sub.add_parser('workload', help='remaining hours per course')
    workload.add_argument('--chart', action='store_true', help='draw a bar for each course')
    workload.add_argument('--stats', action='store_true', help='show mean, median, max and spread')
    next_report = report_sub.add_parser('next', help='what to start next')
    next_report.add_argument('--as-of', help='reference date as YYYY-MM-DD (default: today)')
    next_report.add_argument('--limit', type=int, help='how many tasks to show')

    export = sub.add_parser('export', help='write all tasks to a CSV file')
    export.add_argument('--output', required=True, help='CSV file to create')

    import_parser = sub.add_parser('import', help='import tasks from a CSV file')
    import_parser.add_argument('--input', required=True, help='CSV file to read')
    import_parser.add_argument('--dry-run', action='store_true', help='show the result without saving')

    purge = sub.add_parser('purge-overdue', help='preview or delete overdue tasks')
    purge.add_argument('--as-of', help='reference date as YYYY-MM-DD (default: today)')
    purge.add_argument('--kind', choices=KIND_CHOICES)
    purge.add_argument('--yes', action='store_true', help='back up the file, then delete')

    sub.add_parser('backup', help='make a timestamped copy of the data file')
    return parser


def record_values(args: argparse.Namespace) -> dict:
    """Return only the task fields the user typed, with the names the models use."""
    values = {
        'course': args.course,
        'title': args.title,
        'due_date': args.due,
        'estimated_hours': args.hours,
        'completed_hours': args.completed_hours,
        'status': args.status,
        'revision_days': args.revision_days,
        'lead_days': args.lead_days,
    }
    return {field: value for field, value in values.items() if value is not None}


def as_of_date(text: str | None) -> date:
    """Use the date the user typed, or today."""
    return validators.validate_date(text) if text else date.today()


def show_report(args: argparse.Namespace, service: StudyService, settings: config.Settings) -> None:
    """Print one of the three reports. Typed options win over saved settings."""
    if args.report_name == 'agenda':
        as_of = as_of_date(args.as_of)
        days = args.days if args.days is not None else settings.agenda_days
        print(reports.render_agenda(reports.agenda(service.items, as_of, days)))
    elif args.report_name == 'workload':
        summary = reports.workload(service.items)
        print(reports.render_workload(summary, chart=args.chart or settings.show_chart))
        if args.stats or settings.show_stats:
            print()
            print(reports.render_stats(reports.course_stats(service.items)))
    else:
        as_of = as_of_date(args.as_of)
        limit = args.limit if args.limit is not None else settings.next_limit
        print(reports.render_next(reports.next_up(service.items, as_of, limit)))


def run_command(args: argparse.Namespace, service: StudyService, settings: config.Settings) -> None:
    """Call the service, storage or reports function for one command and print the result."""
    if args.command == 'menu':
        run_menu(service, settings, config.CONFIG_PATH)
    elif args.command == 'add':
        values = record_values(args)
        if args.kind == 'exam' and 'revision_days' not in values:
            values['revision_days'] = settings.default_revision_days
        if args.kind == 'assignment' and 'lead_days' not in values:
            values['lead_days'] = settings.default_lead_days
        item = service.add(args.kind, **values)
        print(f'Added ID {item.id}')
    elif args.command in ('list', 'search'):
        query = args.query if args.command == 'search' else None
        print(reports.render_tasks(service.filter(query, args.kind, args.course, args.status)))
    elif args.command == 'update':
        item = service.update(args.id, **record_values(args))
        print(f'Updated ID {item.id}')
    elif args.command == 'delete':
        item = service.delete(args.id)
        print(f'Deleted ID {item.id}')
    elif args.command == 'report':
        show_report(args, service, settings)
    elif args.command == 'export':
        output = Path(args.output)
        config.check_separate_path(output, config.CONFIG_PATH)
        storage.export_csv(output, service.items, source=service.path)
        print(f'Exported {len(service.items)} tasks to {args.output}')
    elif args.command == 'import':
        report = service.import_csv(args.input, dry_run=args.dry_run)
        print(reports.render_import(report, dry_run=args.dry_run))
    elif args.command == 'purge-overdue':
        as_of = as_of_date(args.as_of)
        if args.yes:
            deleted, backup_path = service.purge_overdue(as_of, args.kind, apply=True)
            print(reports.render_tasks(deleted))
            if backup_path:
                print(f'Backed up to {backup_path}')
            print(f'Deleted {len(deleted)} tasks')
        else:
            preview = service.purge_overdue(as_of, args.kind)
            print(reports.render_tasks(preview))
            print(f'{len(preview)} tasks would be deleted')
    elif args.command == 'backup':
        print(storage.backup(service.path))


def main(argv: list[str] | None = None) -> None:
    """Run one command. Bad arguments exit with code 2 (argparse), other errors with code 1."""
    args = build_parser().parse_args(argv)
    try:
        settings = config.load_settings(config.CONFIG_PATH)
        data_text = str(settings.data_path) if args.data is None else args.data
        data_path = config.validate_data_path(data_text, config.CONFIG_PATH)
        run_command(args, StudyService(data_path), settings)
    except (ValueError, OSError, csv.Error) as error:
        sys.exit(f'Error: {error}')


if __name__ == '__main__':
    main()
