"""Verify terminal table alignment through the CLI and interactive menu."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unicodedata import east_asian_width, category
from datetime import date
from unittest.mock import patch
from studymate import reports
from test_models import exam


def display_width(text):
    plain = re.sub(r'\x1b\[[0-9;]*m', '', text)
    return sum(0 if category(char).startswith('M') else
               2 if east_asian_width(char) in ('W', 'F') else 1 for char in plain)


class TableTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.path = self.folder / 'records.json'
        self.items = [
            exam(id='b' * 32, title='Lab ＡＢ e\u0301 | phase\nnext\x1b', course='LONGCODE1234',
                 estimated_hours=2.5, due_date='2026-11-18', revision_days=1),
            exam(id='a' * 32, title='Lab ' + 'deadline ' * 11 + 'finished', course='PY101',
                 estimated_hours=12, due_date='2026-11-11', revision_days=1),
        ]
        self.path.write_text(json.dumps([item.to_dict() for item in self.items]), encoding='utf-8')

    def run_cli(self, *args, answers='', columns=80):
        output = subprocess.run(
            [sys.executable, '-m', 'studymate.main', '--data', str(self.path), *args],
            input=answers, text=True, capture_output=True, cwd=self.folder, timeout=5,
            env=dict(os.environ, COLUMNS=str(columns)),
        )
        self.assertEqual(output.returncode, 0, output.stderr)
        return output.stdout

    def assert_table_aligned(self, output, columns=80):
        lines = [line for line in output.splitlines() if ' | ' in line or line.endswith(' |')]
        self.assertGreaterEqual(len(lines), 3, output)
        positions = [tuple(display_width(line[:match.start()]) for match in re.finditer(r'\|', line))
                     for line in lines]
        self.assertEqual(positions, [positions[0]] * len(lines), output)
        self.assertTrue(all(display_width(line) <= columns for line in lines), output)

    def test_list_search_and_purge_align_and_keep_ids_on_narrow_terminals(self):
        for columns in (80, 100):
            for args in (('list',), ('search', 'lab'), ('purge-overdue', '--as-of', '2026-11-19')):
                with self.subTest(args=args, columns=columns):
                    output = self.run_cli(*args, columns=columns)
                    self.assert_table_aligned(output, columns=columns)
                    self.assertIn('a' * 32, output)
                    self.assertIn('b' * 32, output)
                    self.assertIn('finished', output)
                    self.assertIn('ＡＢ e\u0301', output)
                    self.assertIn(r'\x7c', output)
                    self.assertIn(r'\n', output)
                    self.assertIn(r'\x1b', output)
                    self.assertNotIn('\x1b', output)

    def test_agenda_shares_separator_positions_across_groups(self):
        output = self.run_cli('report', 'agenda', '--as-of', '2026-11-12')
        self.assert_table_aligned(output)
        self.assertLess(output.index('b' * 32), output.index('OVERDUE'))
        self.assertGreater(output.index('a' * 32), output.index('OVERDUE'))

    def test_tables_wrap_title_and_other_columns_at_narrow_terminal_widths(self):
        for columns in (48, 60):
            with self.subTest(columns=columns):
                listing = self.run_cli('list', columns=columns)
                self.assert_table_aligned(listing, columns)
                self.assertIn('a' * 32, listing)
                upcoming = self.run_cli('report', 'next', '--as-of', '2026-11-12', columns=columns)
                self.assert_table_aligned(upcoming, columns)
                extra = self.run_cli('report', 'workload', '--chart', '--stats', columns=columns)
                for table in extra.strip().split('\n\n'):
                    self.assert_table_aligned(table, columns)

    def test_menu_view_search_and_picker_keep_number_and_text_aligned(self):
        for answers in ('1\nQ\n', '2\nLab\nQ\n', '4\nB\nQ\n', '5\nB\nQ\n',
                        '8\n2\n2026-11-19\n1\nB\nQ\n'):
            with self.subTest(answers=answers):
                output = self.run_cli('menu', answers=answers)
                self.assert_table_aligned(output)
                self.assertRegex(output, r'(?m)^1 \|')
                self.assertRegex(output, r'(?m)^2 \|')

    def test_edit_details_align_with_the_current_value_of_a_long_title(self):
        output = self.run_cli('menu', answers='4\n1\nB\nQ\n')
        details = output.split('\nEdit “', 1)[1]
        self.assert_table_aligned(details)
        self.assertRegex(details, r'(?m)^4 \| Estimated hours +\| +12$')
        self.assertRegex(details, r'(?m)^5 \| Completed hours +\| +0$')

    def test_colored_chart_stats_and_next_keep_numeric_columns_aligned(self):
        rows = reports.next_up(self.items, date(2026, 11, 12))
        with patch.dict(os.environ, {'COLUMNS': '80'}):
            next_table = reports.render_next(rows, color=True)
        self.assertIn('\x1b[', next_table)
        self.assert_table_aligned(next_table)
        overdue = next(line for line in next_table.splitlines() if 'OVERDUE' in line)
        self.assertEqual(overdue.rsplit('|', 1)[-1].strip(), '—')

        result = reports.workload(self.items)
        overview, chart = reports.render_workload(result, chart=True, color=True).split('\n\n')
        self.assert_table_aligned(overview)
        self.assert_table_aligned(chart)
        self.assertIn('█', chart)
        self.assert_table_aligned(reports.render_stats(reports.course_stats(self.items), color=True))

    def test_import_rejection_rows_align_for_different_row_numbers(self):
        source = self.folder / 'invalid.csv'
        source.write_text('kind,course,title,due_date,estimated_hours\n' +
                          'exam,XX01,,2026-11-13,1\n' * 10, encoding='utf-8')
        output = self.run_cli('import', '--input', str(source), '--dry-run')
        rejection_table = output.split('\n\n')[-1]
        self.assert_table_aligned(rejection_table)
        self.assertRegex(rejection_table, r'(?m)^  2 \|')
        self.assertRegex(rejection_table, r'(?m)^ 10 \|')

    def test_import_summary_aligns_and_keeps_each_count_at_48_and_80_columns(self):
        source = self.folder / 'tasks.csv'
        source.write_text('kind,course,title,due_date,estimated_hours\n'
                          'exam,xx 01,First,13/11/2026,1\n'
                          'exam,XX 01,first,2026-11-13,1\n'
                          'assignment,AA01,Second,2026-11-14,3\n'
                          'exam,XX01,,2026-11-13,1\n', encoding='utf-8')
        before = self.path.read_bytes()
        for columns in (48, 80):
            with self.subTest(columns=columns):
                output = self.run_cli('import', '--input', str(source), '--dry-run', columns=columns)
                sections = output.strip().split('\n\n')
                self.assertEqual(len(sections), 3, output)
                notice, summary, rejections = sections
                self.assertEqual(notice, 'DRY RUN (nothing saved).')
                self.assert_table_aligned(summary, columns)
                data = [tuple(cell.strip() for cell in line.split('|')) for line in summary.splitlines()[1:]]
                self.assertEqual(data, [('Rows read', '4'), ('Imported', '2'), ('Fixed', '1'),
                                        ('Duplicates', '1'), ('Rejected', '1')])
                self.assertRegex(rejections, r'(?m)^ +5 \| missing values: title$')
                self.assertEqual(self.path.read_bytes(), before)
