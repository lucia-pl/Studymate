"""Input rules that must reject malformed or unsafe values."""
import unittest
from datetime import date
from studymate import validators as v


class ValidatorTests(unittest.TestCase):
    def test_calendar_and_exact_date_format(self):
        self.assertEqual(v.validate_date('2024-02-29'), date(2024, 2, 29))
        for value in ('2026-02-29', '2026-11-31', '2026-1-01', '20261112', ' 2026-11-12', None, 123):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_date(value)

    def test_normalize_course_and_title(self):
        self.assertEqual(v.validate_course(' py101 '), 'PY101')
        self.assertEqual(v.validate_title('  Café data, "lab"  '), 'Café data, "lab"')
        for value in ('P101', 'PY1', 'PY101X', 'ABCDEFGHI12', '', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_course(value)
        for value in (' ', 'x' * 121, None, 2):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_title(value)

    def test_hours_are_finite_and_signed_correctly(self):
        self.assertEqual(v.validate_hours('2.5', 'estimated_hours', True), 2.5)
        self.assertEqual(v.validate_hours(0, 'completed_hours', False), 0)
        for value in (-1, 'nan', 'inf', '-inf', True, None, [], {}, 10**400):
            with self.subTest(value=str(value)), self.assertRaises(ValueError):
                v.validate_hours(value, 'estimated_hours', True)
        with self.assertRaises(ValueError):
            v.validate_hours(0, 'estimated_hours', True)

    def test_day_offsets_reject_fractional_bool_and_out_of_bounds(self):
        self.assertEqual(v.validate_days('365', 'revision_days', 1), 365)
        self.assertEqual(v.validate_days(0, 'lead_days', 0), 0)
        for value in (True, 2.0, '2.0', -1, 366, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                v.validate_days(value, 'lead_days', 0)
        with self.assertRaises(ValueError):
            v.validate_days(0, 'revision_days', 1)
