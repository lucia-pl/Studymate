"""The shipped sample data must keep demonstrating every report."""
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from studymate import reports, storage

SAMPLE = Path(__file__).parent.parent / 'data' / 'sample.json'


class SampleTests(unittest.TestCase):
    def test_sample_agenda_and_workload(self):
        items = storage.load(SAMPLE)
        kinds = [item.kind for item in items]
        self.assertEqual(kinds.count('exam'), 15)
        self.assertEqual(kinds.count('assignment'), 15)
        self.assertEqual({item.status for item in items}, {'pending', 'in_progress', 'completed'})

        plan = reports.agenda(items, date(2026, 12, 13), 7)
        self.assertTrue(plan['upcoming'])
        self.assertTrue(plan['overdue'])

        summary = reports.workload(items)
        self.assertEqual(summary['remaining_hours'], 127)
        self.assertEqual(summary['count'], 20)

        with tempfile.TemporaryDirectory() as folder:  # so the repo's own config.json is not read
            shown = subprocess.run(
                [sys.executable, '-m', 'studymate.main', '--data', str(SAMPLE), 'report', 'workload', '--chart', '--stats'],
                cwd=folder, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertRegex(shown.stdout, r'(?m)^TOTAL +\| +127h +\| +20$')
        self.assertIn('Median', shown.stdout)


if __name__ == '__main__':
    unittest.main()
