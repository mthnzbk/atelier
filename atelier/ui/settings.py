import json
import shlex
import shutil
from PySide6.QtWidgets import (QApplication, QDialog, QVBoxLayout, QTabWidget, QWidget, QFormLayout, QCheckBox, QSpinBox, QLineEdit,
                               QComboBox, QDialogButtonBox, QTreeWidget, QTreeWidgetItem, QKeySequenceEdit, QFontComboBox, QLabel, QPushButton, QScrollArea, QFrame)
from PySide6.QtGui import QFont
from PySide6.QtCore import QSize
from atelier.ui.theme import PALETTES
from atelier.i18n import SUPPORTED_LANGUAGES, install_language, tr


class SettingsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr('Ayarlar'))
        self.resize(760, 530)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        def page(title):
            widget = QWidget()
            form = QFormLayout(widget)
            form.setContentsMargins(10, 10, 10, 10)
            scroll = QScrollArea()
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidgetResizable(True)
            scroll.setWidget(widget)
            tabs.addTab(scroll, tr(title))
            return form

        def check(form, label, value):
            widget = QCheckBox(tr(label))
            widget.setChecked(value)
            form.addRow(widget)
            return widget

        def spin(form, label, value, low, high):
            widget = QSpinBox()
            widget.setMaximumWidth(125)
            widget.setRange(low, high)
            widget.setValue(value)
            form.addRow(tr(label), widget)
            return widget
        editor = page('Editör')
        self.indent = spin(editor, 'Girinti genişliği', window.tab_width, 2, 8)
        self.delay = spin(editor, 'Tamamlama gecikmesi (ms)', window.completion_delay, 50, 1500)
        self.auto = check(editor, 'Yazarken tamamlama', window.auto_complete)
        self.inlay_hints = check(editor, 'Satır içi tip ipuçları (Inlay Hints)', getattr(window, 'inlay_hints_enabled', True))
        self.restore = check(
            editor,
            'Açılışta son proje oturumunu geri yükle',
            window.restore_enabled)
        self.recovery = check(editor, 'Otomatik kurtarma', window.autorecovery_enabled)
        look = page('Görünüm')
        self.language = QComboBox()
        current_lang = getattr(window, 'language_pref', window.settings.value('language', 'auto', type=str) or 'auto')
        for code, native_name in SUPPORTED_LANGUAGES:
            label = tr(native_name) if code == 'auto' else native_name
            self.language.addItem(label, code)
        lang_idx = self.language.findData(current_lang)
        self.language.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        look.addRow(tr('Dil'), self.language)
        self.theme = QComboBox()
        for theme_key in PALETTES:
            self.theme.addItem(tr(theme_key), theme_key)
        theme_idx = self.theme.findData(window.theme)
        self.theme.setCurrentIndex(theme_idx if theme_idx >= 0 else 0)
        look.addRow(tr('Tema'), self.theme)
        self.family = QFontComboBox()
        self.family.setCurrentFont(QFont(window.font_family))
        look.addRow(tr('Yazı tipi'), self.family)
        self.size = spin(look, 'Yazı boyutu', window.font_size, 9, 28)
        self.guide = check(look, 'Yalnızca etkin bloğun kılavuzu', window.active_guide)
        self.minimap = check(look, 'Minimap', window.minimap_visible)
        python = page('Python')
        python.addRow(QLabel(tr('Bu proje: ') + str(window.root)))
        self.interpreter = QLineEdit(window.interpreter)
        python.addRow(tr('Python yolu'), self.interpreter)
        manage = QPushButton(tr('Python ortamını seç / oluştur…'))

        def open_environments():
            window.manage_python()
            self.interpreter.setText(window.interpreter)
        manage.clicked.connect(open_environments)
        python.addRow(manage)
        self.args = QLineEdit(window.run_args)
        python.addRow(tr('Çalıştırma argümanları'), self.args)
        self.refresh_terminal = check(python, 'Python değişince boşta olan terminali yenile',
                                      window.refresh_idle_terminal)
        self.format_save = check(python, 'Kaydederken Python biçimlendir (Ruff)', window.format_on_save)
        self.format_web_save = check(
            python,
            'Kaydederken HTML, CSS, JavaScript ve JSON biçimlendir',
            window.format_web_on_save)
        self.import_save = check(python, 'Kaydederken importları düzenle (Ruff)', window.save_imports)
        self.trim_save = check(python, 'Satır sonundaki boşlukları temizle', window.save_trim)
        self.newline_save = check(python, 'Dosya sonuna satır sonu ekle', window.save_final_newline)
        python.addRow(QLabel(tr('Kayıt işlemleri bu proje için saklanır.')))
        git = page('Git')
        self.git_enabled = check(git, 'Git etkin', window.git_enabled)
        self.git_path = QLineEdit(window.git_executable)
        self.git_path.setPlaceholderText(shutil.which('git') or 'git')
        git.addRow(tr('Git yolu (boş: PATH)'), self.git_path)
        self.git_interval = spin(git, 'Yenileme aralığı (saniye)', window.git_interval, 2, 120)
        shortcuts = QTreeWidget()
        shortcuts.setHeaderLabels([tr('İşlem'), tr('Kısayol')])
        tabs.addTab(shortcuts, tr('Kısayollar'))
        self.keys = {}
        for key, action in window.actions.items():
            item = QTreeWidgetItem(shortcuts, [action.text(), ''])
            edit = QKeySequenceEdit(action.shortcut())
            shortcuts.setItemWidget(item, 1, edit)
            self.keys[key] = edit
            edit.setMinimumHeight(38)
            edit.setStyleSheet(
                'QKeySequenceEdit {background:palette(base);border:1px solid palette(mid);border-radius:5px;padding:2px;} QKeySequenceEdit QLineEdit {background:transparent;color:palette(text);border:0;min-height:26px;padding:3px 8px;}')
            item.setSizeHint(1, QSize(240, 46))
        shortcuts.setColumnWidth(0, 390)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        w = self.window
        from atelier.projects.environments import valid_python_path
        entered = self.interpreter.text().strip()
        if entered and not valid_python_path(entered):
            w.message(tr('Python yolu bulunamadı.'))
            return
        try:
            shlex.split(self.args.text())
        except ValueError as error:
            w.message(str(error))
            return
        seen = {}
        for key, edit in self.keys.items():
            value = edit.keySequence().toString()
            if value and value in seen:
                w.message(tr('Çakışan kısayol: ') + value)
                return
            if value:
                seen[value] = key
        w.tab_width, w.completion_delay = self.indent.value(), self.delay.value()
        w.auto_complete, w.restore_enabled, w.autorecovery_enabled = self.auto.isChecked(
        ), self.restore.isChecked(), self.recovery.isChecked()
        w.inlay_hints_enabled = self.inlay_hints.isChecked()
        w.settings.setValue('inlay_hints', w.inlay_hints_enabled)
        if not w.inlay_hints_enabled:
            for doc in w.documents:
                for ed in doc.editors:
                    ed.inlay_hints = {}
                    ed.viewport().update()
        else:
            for doc in w.documents:
                w.request_inlay_hints(doc)
        prev_lang = getattr(w, 'language_pref', 'auto')
        new_lang = self.language.currentData() or 'auto'
        language_changed = new_lang != prev_lang
        w.language_pref = new_lang
        w.settings.setValue('language', new_lang)
        if language_changed:
            w.active_language = install_language(QApplication.instance(), new_lang)
        theme_key = self.theme.currentData() or self.theme.currentText()
        w.theme, w.font_family, w.font_size = theme_key, self.family.currentFont().family(), self.size.value()
        w.active_guide, w.minimap_visible = self.guide.isChecked(), self.minimap.isChecked()
        previous = w.interpreter
        if entered != previous:
            w.python_preference = valid_python_path(entered)
        w.resolve_python_environment()
        changed = previous != w.interpreter
        w.run_args = self.args.text()
        w.git_enabled, w.git_executable, w.git_interval = self.git_enabled.isChecked(
        ), self.git_path.text(), self.git_interval.value()
        w.format_on_save = self.format_save.isChecked()
        w.refresh_idle_terminal = self.refresh_terminal.isChecked()
        w.format_web_on_save = self.format_web_save.isChecked()
        w.save_imports, w.save_trim, w.save_final_newline = self.import_save.isChecked(
        ), self.trim_save.isChecked(), self.newline_save.isChecked()
        w.store_save_actions()
        for key in ['tab_width', 'completion_delay', 'auto_complete', 'restore_enabled', 'autorecovery_enabled', 'theme', 'font_family', 'font_size', 'active_guide',
                    'git_enabled', 'git_executable', 'git_interval']:
            w.settings.setValue(key, getattr(w, key))
        w.settings.setValue('restore_session', w.restore_enabled)
        w.settings.setValue('autorecovery', w.autorecovery_enabled)
        w.settings.setValue('minimap', w.minimap_visible)
        w.settings.setValue('refresh_idle_terminal', w.refresh_idle_terminal)
        mapping = {key: edit.keySequence().toString() for key, edit in self.keys.items()}
        w.settings.setValue('shortcuts', json.dumps(mapping))
        for key, value in mapping.items():
            w.actions[key].setShortcut(value)
        w.actions['format_save'].setChecked(w.format_on_save)
        w.project_profiles.save(w.root, w.python_preference, w.run_args, w.test_args)
        w.git_timer.setInterval(w.git_interval * 1000)
        for doc in w.documents:
            doc.completion_timer.setInterval(w.completion_delay)
        w.apply_theme()
        if changed:
            w.start_lsp()
        w.refresh_git()
        w.settings.sync()
        if language_changed:
            w.message(tr('Dil değişikliği kaydedildi. Tüm menü ve panellerin güncellenmesi için Atelier’i yeniden başlatın.'))
        self.accept()
