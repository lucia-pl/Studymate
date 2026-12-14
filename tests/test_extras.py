"""Pure-function tests for report next, workload chart/stats and import cleaning."""
from datetime import date
import unittest
from studymate import reports
from studymate.models import Assignment
from studymate.validators import clean_import_row, normalize_date
from test_models import exam

AS_OF = date(2026, 11, 12)


class ExtrasTests(unittest.TestCase):
    def test_next_orders_by_action_date_and_skips_completed(self):
        items = [exam(id='exam', due_date='2026-11-20', revision_days=7),          # start 13th
                 Assignment(id='lab', course='PY101', title='Lab', due_date='2026-11-14',
                            estimated_hours=4, lead_days=3),                       # start 11th
                 exam(id='done', status='completed')]
        rows = reports.next_up(items, AS_OF)
        self.assertEqual([r['item'].id for r in rows], ['lab', 'exam'])
        self.assertLessEqual(rows[0]['start_in'], 0)
        self.assertIn('START NOW', reports.render_next(rows))
        self.assertEqual(len(reports.next_up(items, AS_OF, 1)), 1)

    def test_next_overdue_does_not_divide_by_zero_and_empty(self):
        rows = reports.next_up([exam(due_date='2026-11-01', revision_days=1)], AS_OF)
        self.assertEqual(rows[0]['hours_per_day'], 5.0)
        self.assertTrue(rows[0]['overdue'])
        self.assertIn('OVERDUE', reports.render_next(rows))
        self.assertNotIn('h/day', reports.render_next(rows))
        self.assertEqual(reports.render_next([]), 'Nothing to start.')
        with self.assertRaises(ValueError):
            reports.next_up([], AS_OF, 0)

    def test_next_puts_overdue_last(self):
        items = [exam(id='old', due_date='2026-11-01', revision_days=1),
                 exam(id='now', due_date='2026-11-20')]
        self.assertEqual([r['item'].id for r in reports.next_up(items, AS_OF)], ['now', 'old'])

    def test_colour_only_when_requested(self):
        result = reports.workload([exam()])
        self.assertNotIn('\033[', reports.render_workload(result, chart=True))
        self.assertIn('\033[', reports.render_workload(result, chart=True, color=True))
        stats = reports.course_stats([exam()])
        self.assertNotIn('\033[', reports.render_stats(stats))
        self.assertIn('\033[', reports.render_stats(stats, color=True))
        rows = reports.next_up([exam()], AS_OF)
        self.assertIn('\033[', reports.render_next(rows, color=True))

    def test_agenda_lists_upcoming_before_overdue(self):
        groups = reports.agenda([exam(id='old', due_date='2026-11-01', revision_days=1),
                                 exam(id='now', due_date='2026-11-14', revision_days=1)], AS_OF, 7)
        text = reports.render_agenda(groups)
        self.assertLess(text.index('UPCOMING'), text.index('OVERDUE'))

    def test_chart_is_optional(self):
        result = reports.workload([exam(course='AA101', estimated_hours=10), exam(course='BB101', estimated_hours=5)])
        self.assertNotIn('█', reports.render_workload(result))
        chart = reports.render_workload(result, chart=True)
        self.assertIn('█' * 30, chart)
        self.assertIn('█' * 15, chart)
        self.assertEqual(reports.render_workload(reports.workload([]), chart=True).count('█'), 0)

    def test_median_and_stats(self):
        self.assertEqual(reports.median([3, 1, 2]), 2)
        self.assertEqual(reports.median([4, 1, 2, 3]), 2.5)
        stats = reports.course_stats([exam(estimated_hours=2), exam(estimated_hours=6), exam(status='completed')])
        self.assertEqual(stats['PY101'], {'mean': 4.0, 'median': 4.0, 'maximum': 6.0, 'pstdev': 2.0})
        self.assertRegex(reports.render_stats(stats), r'(?m)^PY101 +\| +4\.0h +\| +4h +\| +6h +\| +2h$')
        self.assertEqual(reports.render_stats({}), 'No unfinished items for statistics.')

    def test_single_unfinished_task_has_zero_spread(self):
        items = [exam(estimated_hours=8, completed_hours=3), exam(course='MA101', status='completed')]
        self.assertEqual(reports.course_stats(items), {
            'PY101': {'mean': 5.0, 'median': 5.0, 'maximum': 5.0, 'pstdev': 0.0},
        })

    def test_normalizers(self):
        self.assertEqual(normalize_date('5/1/2026'), '2026-01-05')
        self.assertEqual(normalize_date('2026/11/5'), '2026-11-05')
        self.assertEqual(normalize_date('2026-02-30'), '2026-02-30')   # left for validate_date to reject
        fields, kind, fixed = clean_import_row(
            {' Kind ': 'EXAM', 'Course': 'py 101', 'Title': ' Final ', 'Due Date': '20/11/2026',
             'Estimated Hours': '2,5', 'status': 'In Progress', 'id': 'ignored'})
        self.assertEqual((kind, fields['course'], fields['due_date'], fields['estimated_hours'],
                          fields['status'], fixed),
                         ('exam', 'PY 101', '2026-11-20', '2.5', 'in_progress', True))
        _, _, fixed = clean_import_row({'kind': 'exam', 'course': 'PY101', 'title': 'A',
                                        'due_date': '2026-11-20', 'estimated_hours': '2'})
        self.assertFalse(fixed)
        for bad in ({'kind': 'exam'}, {None: ['extra'], 'kind': 'exam', 'course': 'PY101', 'title': 'A',
                                       'due_date': '2026-11-20', 'estimated_hours': '2'}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                clean_import_row(bad)


if __name__ == '__main__':
    unittest.main()
