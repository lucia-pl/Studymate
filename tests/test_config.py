"""Validate settings independently of the CLI and the record store."""
import json
from pathlib import Path
import tempfile
import unittest

from studymate.config import Settings, load_settings


class ConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'config.json'

    def write(self, settings):
        self.path.write_text(json.dumps(settings), encoding='utf-8')

    def test_defaults_and_overrides(self):
        default_path = Path('data/records.json')
        custom_path = Path('demo/records.json')
        self.assertEqual(load_settings(self.path), Settings(default_path, 7))
        for values, expected in (
            ({}, Settings(default_path, 7)),
            ({'data_path': str(custom_path)}, Settings(custom_path, 7)),
            ({'agenda_days': 14}, Settings(default_path, 14)),
            ({'data_path': str(custom_path), 'agenda_days': 14}, Settings(custom_path, 14)),
        ):
            with self.subTest(values=values):
                self.write(values)
                self.assertEqual(load_settings(self.path), expected)

    def test_invalid_config(self):
        for raw, reason in (
            (b'{', 'JSON'), (b'{"unknown": NaN}', 'JSON'), (b'\xff', 'UTF-8'),
            (b'[]', 'object'), (b'null', 'object'),
            (b'{"data_path": "  "}', 'data_path'), (b'{"data_path": 42}', 'data_path'),
            (b'{"agenda_days": true}', 'agenda_days'), (b'{"agenda_days": "14"}', 'agenda_days'),
            (b'{"agenda_days": 14.0}', 'agenda_days'), (b'{"agenda_days": 0}', 'agenda_days'),
            (b'{"agenda_days": 366}', 'agenda_days'),
        ):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                with self.assertRaises(ValueError) as error:
                    load_settings(self.path)
                self.assertIn(str(self.path), str(error.exception))
                self.assertIn(reason, str(error.exception))
        for days in (1, 365):
            with self.subTest(days=days):
                self.write({'agenda_days': days})
                self.assertEqual(load_settings(self.path).agenda_days, days)

    def test_strict_preference_types_ranges_and_paths(self):
        for key, value in (
            ('default_lead_days', -1), ('default_revision_days', 0),
            ('next_limit', 366), ('next_limit', True), ('default_lead_days', '0'),
            ('show_chart', 1), ('show_stats', 'false'), ('data_path', str(self.path)),
            ('data_path', str(self.path.parent)), ('data_path', 'bad\x00name'),
        ):
            with self.subTest(key=key, value=value):
                self.write({key: value})
                with self.assertRaises(ValueError):
                    load_settings(self.path)
