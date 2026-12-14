"""Real temporary files exercise persistence and data protection."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from studymate import storage
from test_models import exam


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'nested' / 'records.json'

    def test_missing_file_then_roundtrip(self):
        self.assertEqual(storage.load(self.path), [])
        items = [exam()]
        storage.save(self.path, items)
        self.assertEqual(storage.load(self.path)[0].to_dict(), items[0].to_dict())

    def test_corrupt_json_schema_duplicate_and_unknown_kind_are_not_rewritten(self):
        self.path.parent.mkdir()
        item = exam().to_dict()
        bad_records = ['{broken', '{}', '[null]', json.dumps([dict(item, kind='other')]),
                       json.dumps([item, item]), json.dumps([dict(item, estimated_hours=-1)]),
                       json.dumps([dict(item, due_date='2026-02-30')]), json.dumps([dict(item, id=None)])]
        for raw in bad_records:
            with self.subTest(raw=raw):
                self.path.write_text(raw)
                with self.assertRaises(ValueError):
                    storage.load(self.path)
                self.assertEqual(self.path.read_text(), raw)
        self.path.write_bytes(b'\xff\xfe')
        with self.assertRaises(ValueError):
            storage.load(self.path)
        self.assertEqual(self.path.read_bytes(), b'\xff\xfe')

    def test_failed_replace_preserves_original_and_cleans_temporary_file(self):
        storage.save(self.path, [exam(id='old')])
        before = self.path.read_bytes()
        # Inject only the OS replace failure; serialization and real temp writing still run.
        with patch('studymate.storage.os.replace', side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):
                storage.save(self.path, [exam(id='new')])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_csv_special_characters_and_empty_header(self):
        output = Path(self.tmp.name) / 'exports' / 'tasks.csv'
        title = 'Café survey, "quoted"\nsecond line'
        storage.export_csv(output, [exam(title=title)], source=self.path)
        with output.open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows[0]['title'], title)
        self.assertEqual(rows[0]['action_date'], '2026-11-12')
        self.assertEqual(rows[0]['remaining_hours'], '5.0')
        self.assertEqual(rows[0]['lead_days'], '')
        storage.export_csv(output, [], source=self.path)
        with output.open(encoding='utf-8', newline='') as stream:
            reader = csv.DictReader(stream)
            self.assertIn('revision_days', reader.fieldnames)
            self.assertIn('lead_days', reader.fieldnames)
            self.assertEqual(list(reader), [])

    def test_export_cannot_overwrite_data_or_alias(self):
        storage.save(self.path, [exam()])
        before = self.path.read_bytes()
        aliases = [self.path, self.path.parent / 'alias.csv']
        aliases[1].symlink_to(self.path)
        hard = self.path.parent / 'hard.csv'
        hard.hardlink_to(self.path)
        aliases.append(hard)
        for output in aliases:
            with self.subTest(output=output), self.assertRaises(ValueError):
                storage.export_csv(output, [], source=self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_backups_are_unique_and_byte_exact(self):
        with self.assertRaises(ValueError):
            storage.backup(self.path)
        storage.save(self.path, [exam()])
        first, second = storage.backup(self.path), storage.backup(self.path)
        self.assertNotEqual(first, second)
        self.assertEqual(first.parent, self.path.parent / 'backups')
        for backup in (first, second):
            self.assertEqual(backup.read_bytes(), self.path.read_bytes())
