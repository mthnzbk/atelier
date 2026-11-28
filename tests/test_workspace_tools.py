import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtTest import QTest
import tests.test_application as base


class V5Integration(unittest.TestCase):
    setUpClass = classmethod(base.StudioIntegration.setUpClass.__func__)
    setUp = base.StudioIntegration.setUp
    tearDown = base.StudioIntegration.tearDown
    wait = base.StudioIntegration.wait
    file = base.StudioIntegration.file
    request = base.StudioIntegration.request

    def test_incremental_highlighting_minimap_and_monitor(self):
        from atelier.editor.widget import Editor
        from atelier.ui.icons import NAMES, icon
        for key in NAMES:
            self.assertFalse(icon(key).isNull(), key)
        editor = Editor()
        editor.resize(900, 600)
        editor.show()
        started = time.perf_counter()
        editor.setPlainText('\n'.join(f'value_{i} = {i}' for i in range(20000)))
        self.app.processEvents()
        loaded = time.perf_counter()-started
        editor.highlighter.highlighted_blocks = 0
        cursor = editor.textCursor()
        cursor.setPosition(5)
        editor.setTextCursor(cursor)
        editor.insertPlainText('x')
        QTest.qWait(300)
        self.assertLess(editor.highlighter.highlighted_blocks, 30, 'A single-line edit must not lex the full document')
        editor.minimap.grab()
        key = editor.minimap.cache.cacheKey()
        editor.verticalScrollBar().setValue(1000)
        editor.minimap.grab()
        self.assertEqual(key, editor.minimap.cache.cacheKey())
        print(f'PERF: 20000 lines load={loaded:.3f}s; edit lexed={editor.highlighter.highlighted_blocks} blocks', flush=True)
        editor.close()
        doc = self.file('monitor.py', 'value = 1\n')
        with patch('atelier.storage.monitor.fingerprint') as fingerprint:
            self.window.file_monitor.check()
            self.window.file_monitor.check()
            fingerprint.assert_not_called()
        doc.editor.setPlainText('def outer():\n    if True:\n        return 1\n')
        doc.editor.structure.rebuild()
        self.assertEqual([0, 4], doc.editor.structure.guide_columns[2])
        self.assertFalse(doc.editor.gutter.grab().isNull())

    def test_project_profiles_references_symbols_and_history(self):
        w = self.window
        one, two = self.root / 'one', self.root / 'two'
        one.mkdir()
        two.mkdir()
        w.set_project(one)
        w.run_args, w.test_args = '--one', '-k one'
        w.set_project(two)
        self.assertEqual('', w.run_args)
        w.run_args, w.test_args = '--two', '-k two'
        w.set_project(one)
        self.assertEqual(('--one', '-k one'), (w.run_args, w.test_args))
        self.wait(lambda: w.lsp.initialized)
        path = one / 'navigate.py'
        path.write_text('def greet(name):\n    return name\n\ngreet("Ada")\ngreet("Bob")\n')
        doc = w.open_path(path)
        w.goto(doc, {'line': 3, 'character': 2})
        w.references()
        self.wait(lambda: w.navigation_results.count() >= 3)
        w.document_symbols()
        self.wait(lambda: w.navigation_results.count() and 'greet' in w.navigation_results.item(0).text())
        w.open_navigation_result(w.navigation_results.item(0))
        self.assertEqual(0, w.editor.textCursor().blockNumber())
        w.navigate_history(-1)
        self.assertEqual(3, w.editor.textCursor().blockNumber())
        w.navigate_history(1)
        self.assertEqual(0, w.editor.textCursor().blockNumber())
        module = one / 'library.py'
        module.write_text('value = 1\n\ndef calculate():\n    return value\n')
        caller = one / 'caller.py'
        caller.write_text('from library import calculate\ncalculate()\n')
        calling = w.open_path(caller)
        w.goto(calling, {'line': 1, 'character': 2})
        w.definition()
        self.wait(lambda: w.current.path == module)
        self.assertEqual(2, w.editor.textCursor().blockNumber())
        w.navigate_history(-1)
        self.assertEqual(caller, w.current.path)
        self.assertEqual(1, w.editor.textCursor().blockNumber())

    def test_tree_create_rename_refactor_and_trash(self):
        w = self.window
        folder = w.tree_create(self.root, folder=True, name='package')
        created = w.tree_create(folder, name='notes.md')
        self.assertTrue(created.exists())
        renamed = w.tree_rename(created, name='guide.md')
        self.assertEqual(renamed, w.current.path)
        module = self.file('old_module.py', 'def answer():\n    return 42\n')
        consumer = self.file('consumer.py', 'from old_module import answer\nprint(answer())\n')
        with patch.object(w, 'review_change', return_value=True):
            new_path = w.tree_rename(module.path, refactor=True, name='new_module.py')
        self.assertTrue(new_path and new_path.exists(), self.messages)
        self.assertIn('from new_module import answer', consumer.path.read_text())
        self.assertEqual('new_module.py', module.path.name)
        with patch.object(base.QMessageBox, 'question', return_value=base.QMessageBox.StandardButton.Yes), \
             patch('send2trash.send2trash', side_effect=lambda path: Path(path).unlink()) as trash:
            self.assertTrue(w.tree_delete(renamed))
            trash.assert_called_once_with(str(renamed))
        self.assertFalse(renamed.exists())
        with self.assertRaises(ValueError):
            w.checked_tree_path(self.root.parent / 'outside.py')


if __name__ == '__main__':
    unittest.main(verbosity=2)
