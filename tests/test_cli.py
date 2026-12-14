"""CLI tests. Each command runs as a real `studymate` process inside a temporary folder."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from studymate.services import StudyService


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.temp.name)
        self.data = self.cwd / 'records.json'

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *args):
        """Run one command and return the finished process (returncode, stdout, stderr)."""
        return subprocess.run([sys.executable, '-m', 'studymate.main', *args],
                              cwd=self.cwd, capture_output=True, text=True, encoding='utf-8')

    def run_data(self, *args):
        """Run one command on this test's data file."""
        return self.run_cli('--data', str(self.data), *args)

    def add(self, data=None, kind='exam', **options):
        """Add one task. Options use the CLI names, e.g. title='X' or revision_days='1'."""
        fields = {'course': 'PY101', 'title': 'Python final', 'due': '2026-12-20', 'hours': '4'}
        fields.update(options)
        command = ['--data', str(data or self.data), 'add', '--kind', kind]
        for name, value in fields.items():
            command += ['--' + name.replace('_', '-'), value]
        return self.run_cli(*command)

    def add_id(self, **options):
        """Add one task and return its new id."""
        result = self.add(**options)
        self.assert_ok(result)
        return result.stdout.split()[-1]

    def saved(self, data=None):
        return json.loads(Path(data or self.data).read_text(encoding='utf-8'))

    def assert_ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)

    def assert_error(self, result):
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('Error:', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_add_list_and_search_persist_across_processes(self):
        data = self.cwd / 'nested' / 'records.json'
        item_id = self.add_id(data=data, course='py101')
        listed = self.run_cli('--data', str(data), 'list')
        self.assert_ok(listed)
        self.assertIn('Python final', listed.stdout)
        self.assertIn(item_id, listed.stdout)
        self.assertIn('Python final', self.run_cli('--data', str(data), 'search', 'PYTHON').stdout)
        self.assertEqual(self.saved(data)[0]['course'], 'PY101')

    def test_filters_combine_and_sort(self):
        self.add(title='Later python', due='2026-12-22')
        self.add(title='Searchable python', due='2026-12-20')
        self.add(title='Finished python', due='2026-12-18', status='completed')
        self.add(kind='assignment', course='MA202', title='Problem set')
        listed = self.run_data('list', '--kind', 'exam', '--course', 'py101', '--status', 'pending')
        self.assert_ok(listed)
        self.assertNotIn('Finished python', listed.stdout)
        self.assertNotIn('Problem set', listed.stdout)
        self.assertLess(listed.stdout.index('Searchable python'), listed.stdout.index('Later python'))
        found = self.run_data('search', 'searchable')
        self.assertIn('Searchable python', found.stdout)
        self.assertNotIn('Later python', found.stdout)
        self.assertIn('No tasks.', self.run_data('search', 'zzz').stdout)

    def test_update_is_partial_and_persists(self):
        item_id = self.add_id(hours='6')
        result = self.run_data('update', item_id,
                              '--title', 'Revised final', '--completed-hours', '2', '--status', 'in_progress')
        self.assert_ok(result)
        expected = {'id': item_id, 'title': 'Revised final', 'completed_hours': 2,
                    'status': 'in_progress', 'estimated_hours': 6, 'due_date': '2026-12-20'}
        saved = self.saved()[0]
        self.assertEqual({field: saved[field] for field in expected}, expected)

    def test_delete_persists(self):
        first = self.add_id(title='Remove me')
        second = self.add_id(title='Keep me')
        self.assert_error(self.run_data('delete', 'missing-id'))
        self.assert_ok(self.run_data('delete', first))
        self.assertEqual([record['id'] for record in self.saved()], [second])

    def test_help_covers_commands_and_reports(self):
        shown = self.run_cli('--help')
        self.assert_ok(shown)
        for name in ('menu', 'add', 'list', 'search', 'update', 'delete', 'report',
                     'export', 'import', 'purge-overdue', 'backup'):
            self.assertIn(name, shown.stdout)
        report_help = self.run_cli('report', '--help')
        self.assert_ok(report_help)
        for name in ('agenda', 'workload', 'next'):
            self.assertIn(name, report_help.stdout)
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertEqual(self.run_cli('not-a-command').returncode, 2)
        self.assertEqual(self.run_cli('add').returncode, 2)

    def seed_agenda(self):
        """Save some settings and add one task due on 13 Dec and one on 19 Dec."""
        settings = '{"agenda_days": 1, "default_revision_days": 2, "show_stats": true}'
        (self.cwd / 'config.json').write_text(settings, encoding='utf-8')
        self.add(title='Due today', due='2026-12-13', revision_days='1')
        self.add(title='Due later', due='2026-12-19', revision_days='1')

    def test_saved_settings_fill_missing_options(self):
        self.seed_agenda()
        shown = self.run_data('report', 'agenda', '--as-of', '2026-12-13')
        self.assert_ok(shown)
        self.assertIn('Due today', shown.stdout)
        self.assertNotIn('Due later', shown.stdout)
        self.add(title='No revision days given')
        self.assertEqual(self.saved()[-1]['revision_days'], 2)
        self.assertIn('Median', self.run_data('report', 'workload').stdout)
        empty = self.run_cli('--data', str(self.cwd / 'empty.json'), 'report', 'workload')
        self.assertFalse(empty.stdout.endswith('\n\n'), 'no blank stats block when nothing is unfinished')

    def test_explicit_options_override_settings(self):
        self.seed_agenda()
        shown = self.run_data('report', 'agenda', '--as-of', '2026-12-13', '--days', '7')
        self.assert_ok(shown)
        self.assertIn('Due later', shown.stdout)

    def test_data_option_does_not_change_saved_default(self):
        config_file = self.cwd / 'config.json'
        config_file.write_text('{"data_path": "configured.json"}', encoding='utf-8')
        self.assert_ok(self.add(data='configured.json', title='From config'))
        self.assert_ok(self.add(data='other.json ', title='From flag'))
        self.assertTrue((self.cwd / 'other.json').exists(), 'the checked path is the one used')
        listed = self.run_cli('list')
        self.assert_ok(listed)
        self.assertIn('From config', listed.stdout)
        self.assertNotIn('From flag', listed.stdout)
        self.assertEqual(json.loads(config_file.read_text(encoding='utf-8'))['data_path'], 'configured.json')

    def test_export_quotes_and_rejects_store_alias(self):
        self.add(title='Café data, "lab"')
        before = self.data.read_bytes()
        output = self.cwd / 'exports' / 'tasks.csv'
        self.assert_ok(self.run_data('export', '--output', str(output)))
        with open(output, encoding='utf-8', newline='') as file:
            row = next(csv.DictReader(file))
        self.assertEqual(row['title'], 'Café data, "lab"')
        self.assertIn('remaining_hours', row)
        self.assert_error(self.run_data('export', '--output', str(self.data)))
        alias = self.cwd / 'alias.json'
        alias.symlink_to(self.data)
        self.assert_error(self.run_data('export', '--output', str(alias)))
        self.assertEqual(self.data.read_bytes(), before)

    def test_import_preview_is_dry_run(self):
        source = self.cwd / 'tasks.csv'
        source.write_text('kind,course,title,due_date,estimated_hours\n'
                          'exam,PY101,Imported task,2026-12-20,2\n', encoding='utf-8')
        preview = self.run_data('import', '--input', str(source), '--dry-run')
        self.assert_ok(preview)
        self.assertIn('DRY RUN', preview.stdout)
        self.assertRegex(preview.stdout, r'(?m)^Imported +\| +1$')
        self.assertFalse(self.data.exists())

    def test_import_saves_fixes_and_duplicates(self):
        source = self.cwd / 'tasks.csv'
        source.write_text(
            'kind,course,title,due_date,estimated_hours,completed_hours,status,revision_days,lead_days\n'
            'Exam,py 101,  Final  ,20/12/2026,"6,5",0,in progress,7,\n'
            'assignment,MA202,Problem set,2026-12-19,3,,,,\n'
            'assignment,PY101,  Notes  ,2026-12-19,2,,,,\n'
            'exam,PY101,Bad,2026-02-30,2,,,,\n', encoding='utf-8-sig')
        first = self.run_data('import', '--input', str(source))
        self.assert_ok(first)
        for label, count in (('Rows read', 4), ('Imported', 3), ('Fixed', 1), ('Duplicates', 0), ('Rejected', 1)):
            self.assertRegex(first.stdout, rf'(?m)^{label} +\| +{count}$')
        self.assertRegex(first.stdout, r'(?m)^ +5 \| invalid calendar date')
        second = self.run_data('import', '--input', str(source))
        self.assertRegex(second.stdout, r'(?m)^Imported +\| +0$')
        self.assertRegex(second.stdout, r'(?m)^Duplicates +\| +3$')
        self.assertEqual(len(self.saved()), 3)
        broken = self.cwd / 'broken.csv'
        broken.write_text('kind,title\nexam,' + 'x' * 200000 + '\n', encoding='utf-8')
        self.assert_error(self.run_data('import', '--input', str(broken)))

    def seed_overdue(self):
        self.add(title='Overdue exam', due='2026-12-01')
        self.add(kind='assignment', title='Overdue work', due='2026-12-01')
        self.add(title='Future exam', due='2026-12-20')

    def test_purge_preview_keeps_records(self):
        self.seed_overdue()
        before = self.data.read_bytes()
        preview = self.run_data('purge-overdue', '--as-of', '2026-12-13', '--kind', 'exam')
        self.assert_ok(preview)
        self.assertIn('Overdue exam', preview.stdout)
        self.assertNotIn('Overdue work', preview.stdout)
        self.assertNotIn('Future exam', preview.stdout)
        self.assertEqual(self.data.read_bytes(), before)

    def test_purge_yes_backs_up_then_deletes(self):
        self.seed_overdue()
        before = self.data.read_bytes()
        result = self.run_data('purge-overdue', '--as-of', '2026-12-13', '--kind', 'exam', '--yes')
        self.assert_ok(result)
        backup_line = [line for line in result.stdout.splitlines() if line.startswith('Backed up to ')][0]
        backup = Path(backup_line.replace('Backed up to ', ''))
        self.assertEqual(backup.read_bytes(), before)
        self.assertEqual({record['title'] for record in self.saved()}, {'Overdue work', 'Future exam'})
        nothing = self.run_cli('--data', str(self.cwd / 'missing.json'), 'purge-overdue', '--yes')
        self.assert_ok(nothing)
        self.assertIn('Deleted 0 tasks', nothing.stdout)

    def test_backup_prints_a_unique_copy(self):
        self.add()
        first = Path(self.run_data('backup').stdout.strip())
        second = Path(self.run_data('backup').stdout.strip())
        self.assertNotEqual(first, second)
        self.assertEqual(first.read_bytes(), self.data.read_bytes())
        self.assertEqual(first.parent.name, 'backups')

    def test_invalid_date_exits_1_without_rewriting(self):
        self.add()
        before = self.data.read_bytes()
        failed = self.add(title='Invalid date', due='2026-02-30')
        self.assert_error(failed)
        self.assertIn('invalid calendar date: 2026-02-30', failed.stderr)
        self.assertEqual(self.data.read_bytes(), before)

    def test_damaged_store_exits_1_without_rewriting(self):
        for damaged in (b'{', b'\xff\xfe not utf-8'):
            self.data.write_bytes(damaged)
            self.assert_error(self.run_data('list'))
            self.assertEqual(self.data.read_bytes(), damaged)

    def test_invalid_paths_and_settings_fail(self):
        (self.cwd / 'folder').mkdir()
        self.assert_error(self.run_cli('--data', str(self.cwd / 'folder'), 'list'))
        (self.cwd / 'file').write_text('x', encoding='utf-8')
        self.assert_error(self.run_cli('--data', str(self.cwd / 'file' / 'records.json'), 'list'))
        config_file = self.cwd / 'config.json'
        config_file.write_text('{"show_stats": "false"}', encoding='utf-8')
        self.assert_error(self.run_cli('list'))
        config_file.write_text('{"data_path": "config.json"}', encoding='utf-8')
        self.assert_error(self.run_cli('list'))

    def test_update_requires_a_field_and_blocks_identity(self):
        item_id = self.add_id()
        before = self.data.read_bytes()
        self.assert_error(self.run_data('update', item_id))
        self.assertNotIn('--kind', self.run_cli('update', '--help').stdout)
        service = StudyService(self.data)
        with self.assertRaises(ValueError):
            service.update(item_id, id='other')
        with self.assertRaises(ValueError):
            service.update(item_id, kind='assignment')
        self.assertEqual(self.data.read_bytes(), before)

    def test_incompatible_subtype_option_is_rejected(self):
        self.assert_error(self.add(title='Exam with lead days', lead_days='3'))
        self.assert_error(self.add(kind='assignment', title='Work with revision days', revision_days='2'))
        self.assertFalse(self.data.exists())
        item_id = self.add_id()
        before = self.data.read_bytes()
        self.assert_error(self.run_data('update', item_id, '--lead-days', '3'))
        self.assertEqual(self.data.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
