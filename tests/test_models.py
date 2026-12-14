"""Serialization, subtype behavior, and derived planning values."""
import unittest
from datetime import date
from studymate.models import StudyItem, Exam, Assignment


def exam(**changes):
    values = dict(course=' py101 ', title='  Midterm  ', due_date='2026-11-19', estimated_hours=5)
    values.update(changes)
    return Exam(**values)


class ModelTests(unittest.TestCase):
    def test_defaults_normalization_and_polymorphic_start(self):
        item = exam()
        self.assertEqual((item.course, item.title, item.status, item.completed_hours), ('PY101', 'Midterm', 'pending', 0))
        items = [item, Assignment(course='MA101', title='Lab', due_date='2026-11-19', estimated_hours=2)]
        self.assertEqual([i.action_date() for i in items], [date(2026, 11, 12), date(2026, 11, 16)])
        self.assertIn('Midterm', str(item))
        self.assertNotEqual(exam().id, exam().id)

    def test_remaining_and_explicit_status_and_overdue(self):
        item = exam(completed_hours=8)
        self.assertEqual(item.remaining_hours(), 0)
        self.assertEqual(item.status, 'pending')
        self.assertFalse(item.is_overdue(date(2026, 11, 19)))
        self.assertTrue(item.is_overdue(date(2026, 11, 20)))
        done = exam(status='completed')
        self.assertEqual(done.remaining_hours(), 0)
        self.assertFalse(done.is_overdue(date(2027, 1, 1)))

    def test_roundtrip_preserves_type_fields_and_id(self):
        items = [exam(revision_days=12), Assignment(course='MA101', title='Lab', due_date='2026-11-19', estimated_hours=2, lead_days=0)]
        for item in items:
            with self.subTest(kind=item.kind):
                restored = StudyItem.from_dict(item.to_dict())
                self.assertIs(type(restored), type(item))
                self.assertEqual(restored.to_dict(), item.to_dict())
                self.assertEqual(restored.action_date(), item.action_date())

    def test_invalid_status_id_and_record_schema(self):
        self.assertTrue(StudyItem.is_valid_status('pending'))
        self.assertFalse(StudyItem.is_valid_status([]))
        for changes in (dict(status='done'), dict(id=''), dict(id=7)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                exam(**changes)
        record = exam().to_dict()
        for value in ([], {}, dict(record, kind='other'), dict(record, lead_days=1), dict(record, extra=1), dict(record, completed_hours=True)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                StudyItem.from_dict(value)
        for key in record:
            broken = record.copy(); broken.pop(key)
            with self.subTest(missing=key), self.assertRaises(ValueError):
                StudyItem.from_dict(broken)

    def test_action_date_underflow_is_validation_error(self):
        with self.assertRaises(ValueError):
            exam(due_date='0001-01-01')
