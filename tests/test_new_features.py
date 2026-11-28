"""Tests for themes, simplified menus/toolbar, multi-cursor blink, zoom, New Project Wizard, and roadmap features."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QTextCursor, QWheelEvent
from PySide6.QtWidgets import QApplication, QInputDialog


class NewFeaturesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_all_icon_names_are_valid_svg_icons(self):
        from atelier.ui.icons import NAMES, SVGS, icon
        for key, glyph in NAMES.items():
            self.assertIn(glyph, SVGS, f'{key}: missing glyph {glyph}')
            self.assertFalse(icon(key).isNull(), f'{key}: null icon')

    def test_new_themes_and_syntax_styles(self):
        from atelier.ui.theme import PALETTES, AtelierDarkStyle, AtelierLightStyle, stylesheet, syntax_style
        self.assertEqual({'Gece', 'Açık'}, set(PALETTES))
        dark_css = stylesheet('Gece')
        light_css = stylesheet('Açık')
        self.assertIn('#141820', dark_css)
        self.assertIn('#ffffff', light_css)
        self.assertIs(AtelierDarkStyle, syntax_style('Gece'))
        self.assertIs(AtelierLightStyle, syntax_style('Açık'))

    def test_multicursor_blink_and_ctrl_wheel_zoom(self):
        from atelier.editor.widget import Editor

        editor = Editor()
        editor.show()
        editor.setPlainText('alpha alpha')
        editor.moveCursor(QTextCursor.MoveOperation.Start)
        editor.select_next_occurrence()
        editor.select_next_occurrence()
        self.assertEqual(1, len(editor.secondary_cursors))
        with patch.object(editor, 'hasFocus', return_value=True):
            editor.reset_cursor_blink()
            self.assertTrue(editor.caret_blink_timer.isActive())
            self.assertTrue(editor.caret_blink_on)
            editor._toggle_cursor_blink()
            self.assertFalse(editor.caret_blink_on)
            editor._toggle_cursor_blink()
            self.assertTrue(editor.caret_blink_on)

        deltas = []
        editor.zoom_requested.connect(deltas.append)
        wheel_up = QWheelEvent(
            QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase, False,
        )
        wheel_down = QWheelEvent(
            QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, -120),
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase, False,
        )
        editor.wheelEvent(wheel_up)
        editor.wheelEvent(wheel_down)
        self.assertEqual([1, -1], deltas)
        editor.caret_blink_timer.stop()
        editor.close()

    def test_editor_line_operations_and_bracket_matching(self):
        from atelier.editor.document import Document
        from atelier.editor.widget import Editor

        editor = Editor()
        editor.setPlainText('first\nsecond\nthird')
        cursor = editor.textCursor()
        cursor.setPosition(editor.document().findBlockByNumber(1).position())
        editor.setTextCursor(cursor)
        editor.move_lines(-1)
        self.assertEqual('second\nfirst\nthird', editor.toPlainText())
        editor.move_lines(1)
        self.assertEqual('first\nsecond\nthird', editor.toPlainText())
        editor.duplicate_lines()
        self.assertEqual('first\nsecond\nsecond\nthird', editor.toPlainText())
        editor.delete_lines()
        self.assertEqual('first\nsecond\nthird', editor.toPlainText())

        editor.setPlainText('call(a[0])')
        c = editor.textCursor()
        c.setPosition(4)
        editor.setTextCursor(c)
        self.assertEqual((4, 9), Document.matching_bracket(editor))
        editor.close()

    def test_all_project_templates_scaffold_valid_configs(self):
        from atelier.projects.config import load_project_config
        from atelier.projects.templates import TEMPLATES, scaffold_project

        self.assertEqual(['pure_python', 'fastapi', 'pyside6'], [t.id for t in TEMPLATES])
        for template in TEMPLATES:
            with self.subTest(template=template.id), tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / f'demo_{template.id}'
                result = scaffold_project(template.id, target, f'Demo {template.name}', {
                    'port': 8080, 'include_crud': True, 'src_layout': True, 'include_tests': True,
                })
                self.assertTrue(result['entry'].is_file())
                self.assertTrue((target / '.gitignore').is_file())
                self.assertTrue((target / 'atelier.toml').is_file())
                config = load_project_config(target)
                self.assertIn(config['default_profile'], config['profiles'])
                if template.id == 'fastapi':
                    self.assertTrue((target / 'app/routers/items.py').is_file())
                    self.assertTrue((target / 'requirements.txt').is_file())
                    self.assertIn('fastapi', (target / 'requirements.txt').read_text(encoding='utf-8'))

    def test_dotenv_loading_and_config_unknown_key_rejection(self):
        from atelier.projects.config import ConfigError, validate_project_config
        from atelier.projects.run_profiles import load_dotenv_file

        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / '.env'
            env_file.write_text('# comment\nAPI_KEY="secret123"\nexport DEBUG=true\nPORT=8000\n', encoding='utf-8')
            loaded = load_dotenv_file(env_file)
            self.assertEqual({'API_KEY': 'secret123', 'DEBUG': 'true', 'PORT': '8000'}, loaded)

        with self.assertRaises(ConfigError):
            validate_project_config({'task': {'test': {'args': ['-m', 'pytest']}}})

    def test_multiline_regex_search_and_replace_parity(self):
        from atelier.workers.tasks import replace, search

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'sample.py').write_text('foo\nbar\nbaz\n', encoding='utf-8')
            found = search({'root': str(root), 'query': r'foo\nbar', 'regex': True})
            replaced = replace({'root': str(root), 'query': r'foo\nbar', 'replacement': 'ok', 'regex': True})
            self.assertEqual(1, len(found))
            self.assertEqual(1, len(replaced))
            self.assertEqual('ok\nbaz\n', replaced[0]['updated'])

    def test_ty_lsp_completion_and_pull_diagnostics(self):
        from PySide6.QtCore import QSettings
        from PySide6.QtTest import QTest
        from atelier.app.window import Window

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            settings = QSettings(str(root / 'settings.ini'), QSettings.Format.IniFormat)
            with patch.object(Window, 'read_project_trust', return_value=True):
                window = Window(root=root, settings=settings)
            try:
                for _ in range(100):
                    self.app.processEvents()
                    if window.lsp.initialized:
                        break
                    QTest.qWait(50)
                self.assertTrue(window.lsp.initialized, window.lsp.last_error)

                sample = root / 'typed_demo.py'
                sample.write_text('import os\nx: int = "wrong"\nos.\n', encoding='utf-8')
                doc = window.open_path(sample)
                for _ in range(80):
                    self.app.processEvents()
                    if doc.diagnostics:
                        break
                    QTest.qWait(50)
                self.assertTrue(doc.diagnostics, 'ty must report type diagnostics via pull diagnostics')
                self.assertTrue(any('int' in d['message'] or 'assignable' in d['message'] for d in doc.diagnostics))

                # Request completion after `os.`
                cursor = doc.editor.textCursor()
                cursor.setPosition(doc.editor.document().findBlockByNumber(2).position() + 3)
                doc.editor.setTextCursor(cursor)
                window.complete(doc)
                for _ in range(80):
                    self.app.processEvents()
                    if doc.editor.popup.count() > 0:
                        break
                    QTest.qWait(50)
                self.assertGreater(doc.editor.popup.count(), 10)
            finally:
                for doc in window.documents:
                    doc.editor.document().setModified(False)
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_terminal_ansi_color_resolution(self):
        from atelier.terminal.panel import resolve_ansi_color

        self.assertIsNone(resolve_ansi_color('default'))
        self.assertEqual('#f87171', resolve_ansi_color('red', light=False).name())
        self.assertEqual('#dc2626', resolve_ansi_color('red', light=True).name())
        self.assertEqual('#12ab34', resolve_ansi_color('12ab34').name())

    def test_terminal_resize_preserves_initial_output_and_prompt(self):
        import pyte
        from atelier.terminal.panel import resize_screen_preserving_top

        screen = pyte.HistoryScreen(110, 30, history=3000)
        stream = pyte.Stream(screen)
        stream.feed('Microsoft Windows [Version 10.0]\r\n(c) Microsoft.\r\n\r\n[Atelier] C:\\demo>')
        resize_screen_preserving_top(screen, 10, 80)
        joined = '\n'.join(line.rstrip() for line in screen.display)
        self.assertIn('Microsoft Windows', joined)
        self.assertIn('[Atelier] C:\\demo>', joined)
        self.assertEqual(3, screen.cursor.y)

        # Shrinking below content pushes top overflow into history instead of discarding it
        resize_screen_preserving_top(screen, 2, 80)
        self.assertGreaterEqual(len(screen.history.top), 2)
        self.assertIn('[Atelier] C:\\demo>', '\n'.join(line.rstrip() for line in screen.display))

    def test_persisted_font_size_and_lazy_markdown_preview_on_startup(self):
        from PySide6.QtCore import QSettings
        from atelier.app.window import Window

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            settings_path = root / 'font_settings.ini'
            settings = QSettings(str(settings_path), QSettings.Format.IniFormat)
            settings.setValue('font_size', 18)
            settings.sync()
            with patch.object(Window, 'read_project_trust', return_value=False):
                window = Window(root=root, settings=settings)
            try:
                window.show()
                self.app.processEvents()
                self.assertEqual(18, window.font_size)
                self.assertEqual(18, window.editor.font().pointSize())
                self.assertEqual('Consolas', window.editor.font().family())
                # Opening a Python document must not eagerly build MarkdownPreview
                self.assertIsNone(window.current._preview)
                # Adjusting font size and closing must persist new value
                window.adjust_font_size(-3)
                self.assertEqual(15, window.font_size)
                self.assertEqual(15, window.editor.font().pointSize())
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()
            reloaded = QSettings(str(settings_path), QSettings.Format.IniFormat)
            self.assertEqual(15, int(reloaded.value('font_size', 12)))

    def test_native_highlighter_completion_popup_smart_expand_welcome_and_tree_move(self):
        from PySide6.QtCore import QSettings
        from atelier.app.window import Window
        from atelier.ui.completion_popup import CompletionPopup, item_badge

        glyph, _, kind_label = item_badge({'kind': 3, 'label': 'greet'})
        self.assertEqual('f', glyph)
        self.assertEqual('Fonksiyon', kind_label)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            settings = QSettings(str(root / 's.ini'), QSettings.Format.IniFormat)
            with patch.object(Window, 'read_project_trust', return_value=False):
                window = Window(root=root, settings=settings)
            try:
                self.assertIsInstance(window.editor.popup, CompletionPopup)
                # Smart selection expansion
                ed = window.editor
                ed.setPlainText('def demo():\n    value = obj.method(alpha)\n')
                c = ed.textCursor()
                c.setPosition(ed.toPlainText().index('alpha') + 2)
                ed.setTextCursor(c)
                ed.expand_selection()
                self.assertEqual('alpha', ed.textCursor().selectedText())
                ed.expand_selection()
                self.assertEqual('(alpha)', ed.textCursor().selectedText())
                ed.expand_selection()
                self.assertEqual('obj.method(alpha)', ed.textCursor().selectedText())
                ed.expand_selection()
                self.assertEqual('value = obj.method(alpha)', ed.textCursor().selectedText())

                # Welcome view show/hide and tab batch close
                f1 = root / 'one.py'
                f2 = root / 'two.py'
                f3 = root / 'three.py'
                for f in (f1, f2, f3):
                    f.write_text('x = 1\n', encoding='utf-8')
                d1 = window.open_path(f1)
                window.open_path(f2)
                window.open_path(f3)
                window.close_tabs_to_right(window.tabs.indexOf(d1))
                self.assertNotIn(f2, [d.path for d in window.documents])
                self.assertNotIn(f3, [d.path for d in window.documents])

                window.show_welcome()
                self.assertIs(window.editor_stack.currentWidget(), window._welcome_view)
                window.hide_welcome()
                self.assertIs(window.editor_stack.currentWidget(), window.tabs)

                # Tree drag-drop move helper
                dest = root / 'pkg'
                dest.mkdir()
                self.assertTrue(window.tree_move_paths([f1], dest))
                self.assertTrue((dest / 'one.py').is_file())
                self.assertEqual(dest / 'one.py', d1.path)

                # Ctrl+Shift+L select all occurrences
                ed.setPlainText('foo = 1\nbar = foo + foo\n')
                c = ed.textCursor()
                c.setPosition(1)
                ed.setTextCursor(c)
                ed.select_all_occurrences()
                self.assertEqual(2, len(ed.secondary_cursors))
                ed.multi_edit('baz')
                self.assertEqual('baz = 1\nbar = baz + baz\n', ed.toPlainText())

                # Import-comma completion (single-line, parenthesized, and `import a, b`)
                from atelier.languages.auto_import import detect_import_context
                self.assertEqual(('from', 'pathlib', {'Path'}), detect_import_context('from pathlib import Path, Pu', 28))
                self.assertEqual(('from', 'pathlib', {'Path'}), detect_import_context('from pathlib import (Path, Pu)', 29))
                self.assertEqual(('import', '', {'os'}), detect_import_context('import os, sy', 13))
                ed.setPlainText('from pathlib import (Path, Pu)\n')
                ctx_items = window.auto_import.import_context_suggestions(
                    window.current, ed, ed.toPlainText(), 29, 'Pu', [])
                self.assertIn('PurePath', [it['label'] for it in ctx_items])

                # Ctrl+Hover identifier span & Help dialogs & 1.0 beta version
                from atelier.version import APP_VERSION
                from atelier.ui.help_dialogs import AboutDialog, ShortcutsDialog
                self.assertEqual('1.0.0-beta.2', APP_VERSION)
                ed.setPlainText('from pathlib import Path\nvalue = Path("x")\n')
                pt = ed.cursorRect(ed.textCursor()).center()
                self.assertIsNone(ed._identifier_span_at(pt))  # `from` is a keyword
                pos_path = ed.toPlainText().index('Path') + 1
                c = ed.textCursor()
                c.setPosition(pos_path)
                span = ed._identifier_span_at(ed.cursorRect(c).center())
                self.assertIsNotNone(span)
                self.assertEqual('Path', ed.toPlainText()[span[0]:span[1]])
                about = AboutDialog(window)
                shortcuts = ShortcutsDialog(window)
                self.assertGreater(shortcuts.tree.topLevelItemCount(), 15)
                about.deleteLater()
                shortcuts.deleteLater()
            finally:
                for doc in window.documents:
                    doc.editor.document().setModified(False)
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_window_menus_toolbar_zoom_goto_line_find_counter_and_wizard_dialog(self):
        from PySide6.QtCore import QSettings
        from atelier.app.window import Window
        from atelier.ui.new_project import NewProjectDialog

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            settings = QSettings(str(root / 'settings.ini'), QSettings.Format.IniFormat)
            with patch.object(Window, 'read_project_trust', return_value=False):
                window = Window(root=root, settings=settings)
            try:
                menu_titles = [act.text() for act in window.menuBar().actions()]
                self.assertEqual(['Dosya', 'Düzenle', 'Kod', 'Çalıştır', 'Görünüm', 'Yardım'], menu_titles)
                self.assertIn('new_project', window.actions)
                self.assertIn('goto_line', window.actions)
                self.assertIn('about', window.actions)
                self.assertFalse(hasattr(window.current, 'breadcrumb'))

                # Font zoom must not trigger expensive rehighlight
                initial_size = window.font_size
                with patch.object(window.editor.highlighter, 'rehighlight') as rehighlight:
                    window.adjust_font_size(2)
                    self.assertEqual(initial_size + 2, window.font_size)
                    self.assertEqual(initial_size + 2, window.editor.font().pointSize())
                    window.reset_font_size()
                    self.assertEqual(12, window.font_size)
                    rehighlight.assert_not_called()

                # Find bar counter
                window.editor.setPlainText('alpha beta alpha gamma alpha')
                window.show_find()
                window.find_text.setText('alpha')
                self.assertIn('3', window.find_count.text())
                window.find_next()
                self.assertEqual('1 / 3', window.find_count.text())
                window.hide_find()
                self.assertEqual('', window.find_count.text())

                # Go to line
                window.editor.setPlainText('l1\nl2\nl3\nl4\n')
                with patch.object(QInputDialog, 'getText', return_value=('3:2', True)):
                    window.goto_line()
                self.assertEqual(2, window.editor.textCursor().blockNumber())
                self.assertEqual(1, window.editor.textCursor().positionInBlock())

                # New Project Wizard UI (FastAPI template without venv/pip)
                dialog = NewProjectDialog(window)
                dialog.template_list.setCurrentRow(1)  # FastAPI
                self.assertEqual('fastapi', dialog.current_template().id)
                dialog.location_edit.setText(str(root))
                dialog.name_edit.setText('my_fastapi_app')
                dialog.create_venv_check.setChecked(False)
                dialog.install_deps_check.setChecked(False)
                dialog.git_init_check.setChecked(False)
                dialog.create_project()
                self.assertEqual(root / 'my_fastapi_app', dialog.created_root)
                self.assertTrue((root / 'my_fastapi_app' / 'app' / 'main.py').is_file())
                dialog.deleteLater()
            finally:
                for doc in window.documents:
                    doc.editor.document().setModified(False)
                window.close()
                window.deleteLater()
                self.app.processEvents()

    def test_qt_translations_all_11_languages_and_system_locale(self):
        from PySide6.QtCore import QSettings, QTranslator
        from atelier.i18n import LANGUAGE_CODES, install_language, resolve_language, tr
        from atelier.runtime.paths import translations_path
        from atelier.app.window import Window

        # System locale auto-detection across all 11 supported languages + fallback to English
        self.assertEqual('tr', resolve_language('auto', 'tr_TR'))
        self.assertEqual('en', resolve_language('auto', 'en_US'))
        self.assertEqual('de', resolve_language('auto', 'de_DE'))
        self.assertEqual('fr', resolve_language('auto', 'fr_FR'))
        self.assertEqual('it', resolve_language('auto', 'it_IT'))
        self.assertEqual('es', resolve_language('auto', 'es_ES'))
        self.assertEqual('pt', resolve_language('auto', 'pt_BR'))
        self.assertEqual('ru', resolve_language('auto', 'ru_RU'))
        self.assertEqual('zh', resolve_language('auto', 'zh_CN'))
        self.assertEqual('ja', resolve_language('auto', 'ja_JP'))
        self.assertEqual('ko', resolve_language('auto', 'ko_KR'))
        self.assertEqual('en', resolve_language('auto', 'sv_SE'))
        self.assertEqual('de', resolve_language('de', 'tr_TR'))

        # Verify every compiled .qm pack loads cleanly and translates key menu labels
        expected_file_menu = {
            'en': 'File', 'de': 'Datei', 'fr': 'Fichier', 'it': 'File',
            'es': 'Archivo', 'pt': 'Arquivo', 'ru': 'Файл',
            'zh': '文件', 'ja': 'ファイル', 'ko': '파일',
        }
        self.assertEqual(11, len(LANGUAGE_CODES))
        for code, expected in expected_file_menu.items():
            qm_path = translations_path(f'atelier_{code}.qm')
            self.assertTrue(qm_path.is_file(), f'Missing compiled translation pack: {qm_path}')
            translator = QTranslator()
            self.assertTrue(translator.load(str(qm_path)), f'Failed to load {qm_path}')
            self.assertEqual(expected, translator.translate('Atelier', 'Dosya'))
            self.assertNotEqual('Yardım', translator.translate('Atelier', 'Yardım'))

        # Live Window launched with English preference renders full translated UI
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            settings = QSettings(str(root / 'settings.ini'), QSettings.Format.IniFormat)
            settings.setValue('language', 'en')
            with patch.object(Window, 'read_project_trust', return_value=False):
                window = Window(root=root, settings=settings)
            try:
                self.assertEqual('en', window.active_language)
                self.assertEqual('File', tr('Dosya'))
                menu_titles = [act.text() for act in window.menuBar().actions()]
                self.assertEqual(['File', 'Edit', 'Code', 'Run', 'View', 'Help'], menu_titles)
                sidebar_tabs = [window.sidebar.tabText(i) for i in range(window.sidebar.count())]
                self.assertEqual(['Files', 'Search', 'Git'], sidebar_tabs)
                self.assertIn('Test Release', window.windowTitle())
            finally:
                for doc in window.documents:
                    doc.editor.document().setModified(False)
                window.close()
                window.deleteLater()
                install_language(self.app, 'tr')
                self.app.processEvents()


if __name__ == '__main__':
    unittest.main(verbosity=2)
