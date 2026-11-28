"""Regression tests for code-review bug fixes."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


class BugFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_multicursor_preserves_cursors_on_shift_and_uppercase(self):
        from atelier.editor.widget import Editor

        editor = Editor()
        editor.setPlainText('item item')
        editor.moveCursor(QTextCursor.MoveOperation.Start)
        editor.select_next_occurrence()
        editor.select_next_occurrence()
        self.assertEqual(1, len(editor.secondary_cursors))
        shift_press = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Shift, Qt.KeyboardModifier.ShiftModifier, '')
        editor.keyPressEvent(shift_press)
        self.assertEqual(1, len(editor.secondary_cursors))
        QTest.keyClicks(editor, 'ABC')
        self.assertEqual('ABC ABC', editor.toPlainText())
        editor.close()

    def test_language_aware_comments_and_bracket_selection_replace(self):
        from atelier.editor.widget import Editor

        editor = Editor()
        editor.language = 'javascript'
        editor.setPlainText('const x = 1;')
        editor.toggle_comment()
        self.assertEqual('// const x = 1;', editor.toPlainText())
        editor.toggle_comment()
        self.assertEqual('const x = 1;', editor.toPlainText())

        editor.language = 'sql'
        editor.setPlainText('SELECT 1;')
        editor.toggle_comment()
        self.assertEqual('-- SELECT 1;', editor.toPlainText())
        editor.toggle_comment()
        self.assertEqual('SELECT 1;', editor.toPlainText())

        editor.language = 'python'
        editor.setPlainText('f(abc)')
        cursor = editor.textCursor()
        cursor.setPosition(2)
        cursor.setPosition(5, QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        QTest.keyClicks(editor, ')')
        self.assertEqual('f())', editor.toPlainText())
        editor.close()

    def test_non_python_enter_preserves_indentation(self):
        from atelier.editor.widget import Editor

        editor = Editor()
        editor.language = 'json'
        editor.indent_width = 2
        editor.setPlainText('  {')
        editor.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual('  {\n    ', editor.toPlainText())
        editor.close()

    def test_import_edits_skips_already_imported_multi_import(self):
        from atelier.languages.python_tools import import_edits

        self.assertEqual([], import_edits('import os, sys\nprint(os.name)\n', 'import os'))
        self.assertEqual([], import_edits('import os, sys\nprint(sys.argv)\n', 'import sys'))
        self.assertTrue(import_edits('import os, sys\n', 'import json'))

    def test_text_format_preserves_single_line_shebang_and_invalid_cookie(self):
        from atelier.storage.text_format import TextFormat, encode_text_file

        payload, text, fmt = encode_text_file(
            Path('script.py'), '#!/usr/bin/env python3', '', TextFormat('cp1254', '\n'), converting=True)
        self.assertTrue(text.startswith('#!/usr/bin/env python3\n# coding: cp1254\n'))
        self.assertEqual('cp1254', fmt.encoding)

        payload, text, fmt = encode_text_file(
            Path('bad_cookie.py'), '# coding: not-a-real-codec\nx = 1\n', '', TextFormat('utf-8', '\n'))
        self.assertEqual('utf-8', fmt.encoding)
        self.assertIn(b'x = 1', payload)

    def test_discover_pythons_scans_full_path_past_windowsapps(self):
        from atelier.projects.environments import discover_pythons

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_store = root / 'WindowsApps'
            fake_real = root / 'RealPython'
            fake_store.mkdir()
            fake_real.mkdir()
            exe_name = 'python.exe' if os.name == 'nt' else 'python'
            (fake_store / exe_name).write_bytes(b'stub')
            real_exe = fake_real / exe_name
            real_exe.write_bytes(b'real')
            env_path = os.pathsep.join([str(fake_store), str(fake_real)])
            with patch.dict(os.environ, {'PATH': env_path}), patch('shutil.which', return_value=str(fake_store / exe_name)):
                found = discover_pythons(root, '', system_only=True)
            self.assertIn(str(real_exe), found)

    def test_import_index_returns_project_exports_within_budget(self):
        from atelier.workers.import_index import index

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'demo_mod.py').write_text('class CustomThing:\n    pass\n', encoding='utf-8')
            rows = index(root)
            self.assertIn(('CustomThing', 'demo_mod', 7), rows)

    def test_pyi_file_language_recognized(self):
        from atelier.editor.highlighting import FILE_LANGUAGES

        self.assertEqual('python', FILE_LANGUAGES.get('.pyi'))

    def test_terminal_altgr_emits_literal_characters(self):
        from atelier.terminal.panel import TerminalView

        view = TerminalView()
        emitted = []
        view.input.connect(emitted.append)
        mods = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
        for key, text in ((Qt.Key.Key_Q, '@'), (Qt.Key.Key_7, '{'), (Qt.Key.Key_8, '[')):
            view.keyPressEvent(QKeyEvent(QKeyEvent.Type.KeyPress, key, mods, text))
        self.assertEqual(['@', '{', '['], emitted)
        view.close()

    def test_search_allowed_file_matches_relative_globs_and_replace_strips_bom(self):
        from atelier.search.patterns import allowed_file
        from atelier.workers.tasks import replace

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            src.mkdir()
            target = src / 'config.json'
            target.write_bytes(b'\xef\xbb\xbf{"name": "old"}\n')
            self.assertTrue(allowed_file(target, 'src/*.json', root))
            self.assertFalse(allowed_file(target, 'tests/*.json', root))
            rows = replace({'root': str(root), 'query': 'old', 'replacement': 'new', 'globs': 'src/*.json'})
            self.assertEqual(1, len(rows))
            self.assertEqual('{"name": "new"}\n', rows[0]['updated'])

    def test_file_monitor_retries_after_transient_read_error(self):
        from atelier.storage.monitor import FileMonitor

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'watched.txt'
            path.write_text('v1', encoding='utf-8')

            class DummyDoc:
                def __init__(self, p):
                    self.path = p

            doc = DummyDoc(path)
            monitor = FileMonitor(None)
            events = []
            monitor.changed.connect(lambda d, digest: events.append((d, digest)))
            monitor.track(doc)
            path.write_text('v2-changed', encoding='utf-8')
            with patch('atelier.storage.monitor.fingerprint', side_effect=PermissionError('locked')):
                monitor.check()
            self.assertEqual([], events)
            self.assertIn(path, monitor.dirty)
            monitor.check()
            self.assertEqual(1, len(events))
            monitor.shutdown()

    def test_missing_imports_ast_finder_without_pyflakes(self):
        from atelier.languages.python_tools import missing_imports

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = (
                'def fn(arg):\n'
                '    local = [item for item in range(3)]\n'
                '    return Path(arg), Optional, local\n'
            )
            found = dict(missing_imports(root, source))
            self.assertEqual('from pathlib import Path', found.get('Path'))
            self.assertEqual('from typing import Optional', found.get('Optional'))
            self.assertNotIn('arg', found)
            self.assertNotIn('item', found)
            self.assertNotIn('local', found)
            self.assertNotIn('range', found)


if __name__ == '__main__':
    unittest.main(verbosity=2)
