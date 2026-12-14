"""Hand-computed fixtures pin report membership, ordering and totals."""
from datetime import date
import unittest
from studymate import reports
from studymate.models import Assignment
from test_models import exam


class ReportTests(unittest.TestCase):
    def test_agenda_boundaries_overdue_and_polymorphic_start(self):
        items = [exam(id='past', due_date='2026-11-11'),
                 exam(id='today', due_date='2026-11-12'),
                 exam(id='end', due_date='2026-11-18'),
                 exam(id='started', due_date='2026-12-01', revision_days=19),
                 exam(id='edge-start', due_date='2026-12-01', revision_days=13),
                 exam(id='later', due_date='2026-12-01', revision_days=12),
                 exam(id='done', status='completed', due_date='2026-11-10'),
                 Assignment(id='assignment', course='PY101', title='Lab', due_date='2026-11-25', estimated_hours=3, lead_days=7)]
        result = reports.agenda(items, date(2026, 11, 12), 7)
        self.assertEqual([i.id for i in result['overdue']], ['past'])
        self.assertEqual([i.id for i in result['upcoming']], ['today', 'end', 'assignment', 'edge-start', 'started'])
        rendered = reports.render_agenda(result)
        for text in ('2026-11-18', 'assignment', 'PY101', 'Midterm', 'LEFT'):
            self.assertIn(text, rendered)

    def test_one_day_window_empty_results_and_sort_ties(self):
        items = [exam(id='z'), exam(id='a')]
        result = reports.agenda(items, date(2026, 11, 12), 1)
        self.assertEqual([i.id for i in result['upcoming']], ['a', 'z'])
        empty = reports.agenda([], date(2026, 11, 12), 7)
        self.assertEqual(empty, {'overdue': [], 'upcoming': []})
        self.assertIn('None', reports.render_agenda(empty))

    def test_invalid_window_and_calendar_overflow(self):
        for days in (0, 366, '1.2', True):
            with self.subTest(days=days), self.assertRaises(ValueError):
                reports.agenda([], date(2026, 11, 12), days)
        with self.assertRaises(ValueError):
            reports.agenda([], date(9999, 12, 31), 2)

    def test_workload_remaining_count_sort_and_total(self):
        items = [exam(course='BB101', estimated_hours=10, completed_hours=2),
                 exam(course='AA101', estimated_hours=8),
                 exam(course='CC101', completed_hours=9),
                 exam(course='BB101', status='completed'),
                 exam(course='DD101', status='completed')]
        self.assertEqual(reports.workload(items), {
            'courses': [{'course': 'AA101', 'remaining_hours': 8.0, 'count': 1},
                        {'course': 'BB101', 'remaining_hours': 8.0, 'count': 1},
                        {'course': 'CC101', 'remaining_hours': 0.0, 'count': 1}],
            'remaining_hours': 16.0, 'count': 3})
        self.assertIn('16h', reports.render_workload(reports.workload(items)))

    def test_empty_workload_is_zero(self):
        result = reports.workload([])
        self.assertEqual(result, {'courses': [], 'remaining_hours': 0.0, 'count': 0})
        self.assertRegex(reports.render_workload(result), r'(?m)^TOTAL +\| +0h +\| +0$')

    def test_workload_columns_align_for_long_courses_and_formatted_hours(self):
        items = [exam(course='LONGCODE1234', estimated_hours=1.234567e100),
                 exam(course='PY101', estimated_hours=12.3456),
                 exam(course='MA101', estimated_hours=0.1)]
        items.extend(exam(course='PY101', estimated_hours=1, completed_hours=1) for _ in range(10))
        result = reports.workload(items)
        table = reports.render_workload(result)
        expected = [
            ('COURSE', 'REMAINING', 'UNFINISHED'),
            ('LONGCODE1234', '1.23457e+100h', '1'),
            ('PY101', '12.3456h', '11'),
            ('MA101', '0.1h', '1'),
            ('TOTAL', '1.23457e+100h', '13'),
        ]
        lines = table.splitlines()
        self.assertEqual(len(lines), len(expected))
        for line, (course, hours, count) in zip(lines, expected):
            with self.subTest(course=course):
                self.assertEqual((line.index('|'), line.rindex('|')), (13, 29))
                self.assertEqual(len(line), 41)
                course_cell, hours_cell, count_cell = line.split('|')
                self.assertEqual(course_cell.rstrip(), course)
                self.assertEqual(hours_cell.strip(), hours)
                self.assertEqual(count_cell.strip(), count)
                self.assertTrue(hours_cell.endswith(f'{hours} '))
                self.assertTrue(count_cell.endswith(count))
        chart = reports.render_workload(result, chart=True, color=True)
        self.assertEqual(chart.split('\n\n', 1)[0], table)
        self.assertIn('CHART', chart)

    def test_workload_overflow_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            reports.workload([exam(estimated_hours=1e308), exam(estimated_hours=1e308)])
