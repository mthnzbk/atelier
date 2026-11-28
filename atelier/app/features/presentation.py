"""Main-window presentation actions, simplified menus, toolbar, and theming."""
import json
from pathlib import Path
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QMenu, QPlainTextEdit, QPushButton, QSizePolicy,
    QSplitter, QStackedWidget, QTabBar, QTabWidget, QToolBar, QToolButton, QTreeView, QTreeWidget, QVBoxLayout, QWidget,
)
from atelier.ui.theme import PALETTES, stylesheet, syntax_style
from atelier.projects.tree_model import ProjectModel
from atelier.ui.palette import CommandPalette
from atelier.languages.validation import LANGUAGES as VALIDATED_LANGUAGES
from atelier.languages.formatting import LANGUAGES as WEB_FORMAT_LANGUAGES
from atelier.ui.icons import icon, for_text
from atelier.i18n import tr


class EditorTabBar(QTabBar):
    """Tab bar supporting middle-click close and right-click context menu."""
    middle_clicked = Signal(int)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            index = self.tabAt(event.position().toPoint())
            if index >= 0:
                self.middle_clicked.emit(index)
                event.accept()
                return
        super().mouseReleaseEvent(event)


class ProjectTreeView(QTreeView):
    """File tree supporting internal drag-and-drop file/folder moves."""
    paths_dropped = Signal(list, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)

    def dragMoveEvent(self, event):
        if event.source() is self:
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.source() is not self:
            super().dropEvent(event)
            return
        model = self.model()
        sources = sorted(
            {Path(model.filePath(idx)).absolute() for idx in self.selectionModel().selectedRows(0)},
            key=lambda p: len(p.parts),
        )
        target_index = self.indexAt(event.position().toPoint())
        if target_index.isValid():
            target_path = Path(model.filePath(target_index)).absolute()
            destination = target_path if model.isDir(target_index) else target_path.parent
        else:
            destination = Path(model.rootPath()).absolute()
        event.accept()
        if sources:
            self.paths_dropped.emit(sources, destination)


class PresentationFeatures:
    def build_ui(self):
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.main_split = QSplitter()
        self.build_sidebar()
        self.main_split.addWidget(self.sidebar)
        self.right_split = QSplitter(Qt.Orientation.Vertical)
        self.build_editor_area()
        self.build_bottom_panel()
        self.right_split.addWidget(self.bottom)
        self.right_split.setSizes([650, 210])
        self.main_split.addWidget(self.right_split)
        self.main_split.setSizes([260, 1180])
        layout.addWidget(self.main_split)
        self.setCentralWidget(central)
        self.lsp_label = QLabel(tr('● LSP başlatılıyor'))
        self.position_label = QLabel(tr('Satır 1, Sütun 1'))
        self.python_label = QPushButton()
        self.python_label.setFlat(True)
        self.python_label.clicked.connect(self.show_python_status)
        self.trust_button = QPushButton()
        self.trust_button.setAccessibleName(tr('Proje güveni'))
        self.trust_button.setFlat(True)
        self.trust_button.clicked.connect(self.show_project_trust)
        self.format_button = QToolButton()
        self.format_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.format_button.setAccessibleName(tr('Dosya kodlaması ve satır sonu'))
        self.format_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        format_menu = QMenu(self.format_button)
        format_menu.aboutToShow.connect(self.populate_file_format_menu)
        self.format_button.setMenu(format_menu)
        self.statusBar().addWidget(self.lsp_label)
        self.statusBar().addPermanentWidget(self.python_label)
        self.statusBar().addPermanentWidget(self.trust_button)
        self.statusBar().addPermanentWidget(self.format_button)
        self.statusBar().addPermanentWidget(self.position_label)

    def build_sidebar(self):
        self.sidebar = QTabWidget()
        self.sidebar.setMinimumWidth(200)
        self.build_explorer_tab()
        self.build_search_tab()
        self.build_git_tab()

    def build_explorer_tab(self):
        explorer = QWidget()
        box = QVBoxLayout(explorer)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        self.project_label = QLabel()
        self.project_label.setObjectName('eyebrow')
        box.addWidget(self.project_label)
        filter_row = QWidget()
        fl = QHBoxLayout(filter_row)
        fl.setContentsMargins(6, 6, 6, 4)
        self.tree_filter = QLineEdit(placeholderText=tr('Dosya filtrele…'))
        self.tree_filter.setClearButtonEnabled(True)
        self.tree_filter.textChanged.connect(self.filter_tree)
        fl.addWidget(self.tree_filter)
        box.addWidget(filter_row)
        self.fs = ProjectModel(self)
        self.tree = ProjectTreeView()
        self.tree.setModel(self.fs)
        self.tree.setHeaderHidden(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.paths_dropped.connect(self.tree_move_paths)
        for i in range(1, 4):
            self.tree.hideColumn(i)
        self.tree.doubleClicked.connect(lambda index: self.open_path(
            self.fs.filePath(index)) if self.fs.isDir(index) is False else None)
        box.addWidget(self.tree)
        self.sidebar.addTab(explorer, tr('Dosyalar'))

    def filter_tree(self, text):
        pattern = text.strip()
        if pattern:
            self.fs.setNameFilters([f'*{pattern}*'])
            self.fs.setNameFilterDisables(False)
        else:
            self.fs.setNameFilters([])
            self.fs.setNameFilterDisables(True)

    def build_search_tab(self):
        search = QWidget()
        sb = QVBoxLayout(search)
        self.project_query = QLineEdit(placeholderText=tr('Projede ara…'))
        self.project_query.returnPressed.connect(self.search_project)
        self.project_replace = QLineEdit(placeholderText=tr('Yeni metin…'))
        self.project_case = QCheckBox(tr('Büyük/küçük harf duyarlı'))
        self.project_regex = QCheckBox(tr('Regex'))
        self.project_whole = QCheckBox(tr('Tam kelime'))
        self.project_globs = QLineEdit(placeholderText=tr('Dosya filtresi: *.py, src/*.md'))
        sb.addWidget(self.project_query)
        sb.addWidget(self.project_replace)
        sb.addWidget(self.project_case)
        sb.addWidget(self.project_regex)
        sb.addWidget(self.project_whole)
        sb.addWidget(self.project_globs)
        row = QHBoxLayout()
        self.button(row, 'Ara', self.search_project)
        self.button(row, 'Durdur', self.cancel_search)
        self.button(row, 'Tümünü değiştir…', self.replace_project)
        sb.addLayout(row)
        self.search_label = QLabel(tr('UTF-8 metin dosyalarında arar'))
        sb.addWidget(self.search_label)
        self.search_results = QListWidget()
        self.search_results.itemClicked.connect(self.open_search_result)
        sb.addWidget(self.search_results)
        self.sidebar.addTab(search, tr('Arama'))

    def build_git_tab(self):
        self.git_list = QListWidget()
        self.git_list.itemClicked.connect(self.open_git_item)
        git_page = QWidget()
        git_layout = QVBoxLayout(git_page)
        git_layout.setContentsMargins(6, 6, 6, 6)
        git_layout.setSpacing(4)
        for entries in [[('Hazırla (+)', self.git_stage), ('Kaldır', self.git_unstage)],
                        [('Commit…', self.git_commit), ('Geçmiş', self.git_history)],
                        [('Dallar…', self.git_branches), ('Yenile', self.refresh_git)]]:
            row = QHBoxLayout()
            row.setSpacing(4)
            for label, callback in entries:
                btn = QPushButton(tr(label))
                btn.setProperty('compactButton', True)
                btn.clicked.connect(lambda checked=False, fn=callback: fn())
                row.addWidget(btn)
            git_layout.addLayout(row)
        remote_row = QHBoxLayout()
        remote_row.setSpacing(4)
        for label, callback in [('Pull…', lambda: self.git_remote('pull')),
                                ('Push…', lambda: self.git_remote('push'))]:
            btn = QPushButton(tr(label))
            btn.setProperty('compactButton', True)
            btn.clicked.connect(lambda checked=False, fn=callback: fn())
            remote_row.addWidget(btn)
        git_layout.addLayout(remote_row)
        legend = QLabel(tr('Gri: yeni · Sarı: değişti · Yeşil: hazır · Kırmızı: çakışma'))
        legend.setWordWrap(True)
        legend.setStyleSheet('font-size: 11px;')
        git_layout.addWidget(legend)
        git_layout.addWidget(self.git_list, 1)
        self.sidebar.addTab(git_page, tr('Git'))

    def build_editor_area(self):
        editor_area = QWidget()
        eb = QVBoxLayout(editor_area)
        eb.setContentsMargins(0, 0, 0, 0)
        eb.setSpacing(0)
        self.find_bar = QWidget()
        self.find_bar.setObjectName('findBar')
        fb = QHBoxLayout(self.find_bar)
        fb.setContentsMargins(8, 4, 8, 4)
        fb.setSpacing(5)
        self.find_text = QLineEdit(placeholderText=tr('Dosyada ara'))
        self.replace_text = QLineEdit(placeholderText=tr('Yeni metin'))
        self.find_case = QCheckBox('Aa')
        self.find_regex = QCheckBox('.*')
        self.find_regex.setToolTip(tr('Düzenli ifade'))
        self.find_whole = QCheckBox(tr('Kelime'))
        self.find_count = QLabel('')
        self.find_count.setObjectName('badge')
        fb.addWidget(self.find_text, 2)
        fb.addWidget(self.replace_text, 2)
        fb.addWidget(self.find_case)
        fb.addWidget(self.find_regex)
        fb.addWidget(self.find_whole)
        fb.addWidget(self.find_count)
        self.find_text.returnPressed.connect(self.find_next)
        self.find_text.textChanged.connect(lambda _: self.update_find_highlights())
        self.find_case.toggled.connect(lambda _: self.update_find_highlights())
        self.find_regex.toggled.connect(lambda _: self.update_find_highlights())
        self.find_whole.toggled.connect(lambda _: self.update_find_highlights())
        for label, cb in [('↑', lambda: self.find_next(True)), ('↓', self.find_next),
                          ('Değiştir', self.replace_one), ('Tümü', self.replace_all),
                          ('×', self.hide_find)]:
            btn = self.button(fb, label, cb)
            btn.setProperty('compactButton', True)
        find_escape = QShortcut(QKeySequence('Esc'), self.find_bar)
        find_escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        find_escape.activated.connect(self.hide_find)
        self.find_bar.hide()
        eb.addWidget(self.find_bar)
        self.tabs = QTabWidget()
        self.tabs.setObjectName('editorTabs')
        tab_bar = EditorTabBar(self.tabs)
        tab_bar.middle_clicked.connect(self.close_tab)
        tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        tab_bar.customContextMenuRequested.connect(self.tab_context_menu)
        self.tabs.setTabBar(tab_bar)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.tab_changed)
        self.editor_stack = QStackedWidget()
        self.editor_stack.addWidget(self.tabs)
        self._welcome_view = None
        eb.addWidget(self.editor_stack)
        self.right_split.addWidget(editor_area)

    def show_welcome(self):
        if self._welcome_view is None:
            from atelier.ui.welcome import WelcomeView
            self._welcome_view = WelcomeView(self)
            self.editor_stack.addWidget(self._welcome_view)
        self._welcome_view.refresh()
        self.editor_stack.setCurrentWidget(self._welcome_view)

    def hide_welcome(self):
        if hasattr(self, 'editor_stack'):
            self.editor_stack.setCurrentWidget(self.tabs)

    def tab_context_menu(self, position):
        bar = self.tabs.tabBar()
        index = bar.tabAt(position)
        if index < 0:
            return
        doc = self.tabs.widget(index)
        menu = QMenu(self)
        menu.addAction(tr('Sekmeyi kapat'), lambda: self.close_tab(index))
        menu.addAction(tr('Diğer sekmeleri kapat'), lambda: self.close_other_tabs(index))
        menu.addAction(tr('Sağdaki sekmeleri kapat'), lambda: self.close_tabs_to_right(index))
        menu.addAction(tr('Tüm sekmeleri kapat'), self.close_all_tabs)
        if getattr(doc, 'path', None):
            menu.addSeparator()
            menu.addAction(tr('Dosya yolunu kopyala'), lambda: QApplication.clipboard().setText(str(doc.path)))
            menu.addAction(tr('Dosya gezgininde göster'), lambda: self.reveal_in_explorer(doc.path))
        menu.exec(bar.mapToGlobal(position))
        menu.deleteLater()

    def build_bottom_panel(self):
        self.bottom = QTabWidget()
        self.problems = QListWidget()
        self.problems.itemClicked.connect(self.goto_problem)
        self.bottom.addTab(self.problems, tr('Sorunlar'))
        self.build_output_tab()
        self.build_debug_tab()
        self.diff = QPlainTextEdit(readOnly=True)
        self.bottom.addTab(self.diff, tr('Git farkı'))
        from atelier.terminal.tabs import TerminalTabs
        self.terminal_tabs = TerminalTabs(self)
        self.bottom.addTab(self.terminal_tabs, tr('Terminal'))
        self.build_navigation_tab()

    def build_output_tab(self):
        output_page = QWidget()
        ob = QVBoxLayout(output_page)
        ob.setContentsMargins(0, 0, 0, 0)
        from atelier.ui.output import OutputView
        self.output = OutputView(lambda: Path(getattr(self, 'output_root', self.root)))
        self.output.navigate.connect(self.goto_test)
        self.output.setMaximumBlockCount(20000)
        ob.addWidget(self.output)
        input_row = QHBoxLayout()
        self.stdin = QLineEdit(placeholderText=tr('Çalışan programa girdi gönder (Enter)'))
        self.stdin.returnPressed.connect(self.send_stdin)
        input_row.addWidget(self.stdin)
        self.button(input_row, 'Gönder', self.send_stdin)
        self.button(input_row, 'Temizle', self.output.clear)
        ob.addLayout(input_row)
        self.bottom.addTab(output_page, tr('Çıktı'))

    def build_debug_tab(self):
        debug_container = QWidget()
        debug_layout = QVBoxLayout(debug_container)
        debug_layout.setContentsMargins(4, 4, 4, 4)
        debug_layout.setSpacing(4)
        debug_page = QSplitter()
        self.stack_list = QListWidget()
        self.stack_list.itemClicked.connect(self.select_frame)
        self.variables_tree = QTreeWidget()
        self.variables_tree.setHeaderLabels([tr('Değişken'), tr('Değer'), tr('Tür')])
        self.variables_tree.itemExpanded.connect(self.expand_variable)
        self.variables_tree.itemDoubleClicked.connect(self.edit_variable)
        debug_page.addWidget(self.stack_list)
        debug_page.addWidget(self.variables_tree)
        right_tabs = QTabWidget()
        watch_page = QWidget()
        watch_layout = QVBoxLayout(watch_page)
        watch_layout.setContentsMargins(2, 2, 2, 2)
        watch_layout.setSpacing(4)
        self.watch_tree = QTreeWidget()
        self.watch_tree.setHeaderLabels([tr('İfade'), tr('Değer')])
        self.watch_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.watch_tree.customContextMenuRequested.connect(lambda _: self.remove_watch())
        watch_layout.addWidget(self.watch_tree, 1)
        watch_input_row = QHBoxLayout()
        watch_input_row.setSpacing(4)
        self.watch_input = QLineEdit(placeholderText=tr('İfade izle (ör. len(items))'))
        self.watch_input.returnPressed.connect(self.add_watch)
        watch_input_row.addWidget(self.watch_input, 1)
        self.button(watch_input_row, 'İzle', self.add_watch).setProperty('compactButton', True)
        self.button(watch_input_row, 'Kaldır', self.remove_watch).setProperty('compactButton', True)
        watch_layout.addLayout(watch_input_row)
        right_tabs.addTab(watch_page, tr('İzleme'))
        console_box = QWidget()
        console_layout = QVBoxLayout(console_box)
        console_layout.setContentsMargins(2, 2, 2, 2)
        console_layout.setSpacing(4)
        self.debug_console_output = QPlainTextEdit(readOnly=True)
        self.debug_console_output.setPlaceholderText(tr('Duraklatılmışken Python ifadesi değerlendirin'))
        self.debug_console_input = QLineEdit(placeholderText=tr('>>> İfade yazıp Enter’a basın'))
        self.debug_console_input.returnPressed.connect(self.eval_debug_console)
        console_layout.addWidget(self.debug_console_output, 1)
        console_layout.addWidget(self.debug_console_input)
        right_tabs.addTab(console_box, tr('Konsol'))
        debug_page.addWidget(right_tabs)
        debug_page.setSizes([240, 420, 360])
        debug_layout.addWidget(debug_page, 1)
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.debug_just_my_code_check = QCheckBox(tr('Yalnızca kendi kodum'))
        self.debug_just_my_code_check.setChecked(self.debug_just_my_code)
        self.debug_just_my_code_check.toggled.connect(self.set_debug_just_my_code)
        controls.addWidget(self.debug_just_my_code_check)
        self.debug_raised_check = QCheckBox(tr('Tüm istisnalarda dur'))
        self.debug_raised_check.setChecked(self.debug_catch_raised)
        self.debug_raised_check.toggled.connect(self.set_debug_catch_raised)
        controls.addWidget(self.debug_raised_check)
        controls.addStretch()
        self.button(controls, 'Koşullu nokta…', self.edit_breakpoint_condition).setProperty('compactButton', True)
        self.button(controls, 'Kesme noktaları…', self.show_breakpoints).setProperty('compactButton', True)
        debug_layout.addLayout(controls)
        self.bottom.addTab(debug_container, tr('Debugger'))

    def build_navigation_tab(self):
        navigation = QWidget()
        navigation_layout = QVBoxLayout(navigation)
        self.navigation_filter = QLineEdit(placeholderText=tr('Sembol veya konum filtrele…'))
        self.navigation_results = QListWidget()
        self.navigation_results.itemClicked.connect(self.open_navigation_result)
        self.navigation_filter.textChanged.connect(
            lambda text: [
                self.navigation_results.item(i).setHidden(
                    text.casefold() not in self.navigation_results.item(i).text().casefold()) for i in range(
                    self.navigation_results.count())])
        navigation_layout.addWidget(self.navigation_filter)
        navigation_layout.addWidget(self.navigation_results)
        self.navigation_panel = navigation
        self.bottom.addTab(navigation, tr('Kod gezinmesi'))

    def theme_icon_color(self):
        return '#3558d6' if self.theme == 'Açık' else '#7aa2f7'

    def button(self, layout, text, callback):
        button = QPushButton(tr(text))
        button.setIcon(for_text(text, self.theme_icon_color()))
        button.setProperty('materialButton', True)
        button.setProperty('materialIconKey', text)
        button.clicked.connect(lambda checked=False: callback())
        layout.addWidget(button)
        return button

    def build_actions(self):
        file_menu = self.menuBar().addMenu(tr('Dosya'))
        edit_menu = self.menuBar().addMenu(tr('Düzenle'))
        code_menu = self.menuBar().addMenu(tr('Kod'))
        run_menu = self.menuBar().addMenu(tr('Çalıştır'))
        view_menu = self.menuBar().addMenu(tr('Görünüm'))
        help_menu = self.menuBar().addMenu(tr('Yardım'))
        self.actions = {}
        icon_color = self.theme_icon_color()

        def action(key, label, shortcut, callback, menu, checkable=False):
            a = QAction(tr(label), self)
            a.setIcon(icon(key, icon_color))
            if shortcut:
                a.setShortcut(shortcut)
            a.setCheckable(checkable)
            a.triggered.connect(lambda checked=False: callback(
                checked) if checkable else callback())
            menu.addAction(a)
            self.actions[key] = a
            return a

        # --- Dosya ---
        action('welcome', 'Hoş Geldiniz ekranı', '', self.show_welcome, file_menu)
        action('new_project', 'Yeni proje…', 'Ctrl+Shift+N', self.show_new_project_wizard, file_menu)
        action('new', 'Yeni dosya', 'Ctrl+N', self.new, file_menu)
        file_menu.addSeparator()
        action('project', 'Proje klasörü aç…', 'Ctrl+Shift+O', self.choose_project, file_menu)
        action('recent_projects', 'Son projeler…', 'Ctrl+Alt+P', self.show_recent_projects, file_menu)
        action('open', 'Dosya aç…', 'Ctrl+O', self.open, file_menu)
        action('quick_open', 'Hızlı dosya aç…', 'Ctrl+P', self.quick_open, file_menu)
        action('reopen_tab', 'Kapatılan sekmeyi aç', 'Ctrl+Shift+T', self.reopen_closed_tab, file_menu)
        file_menu.addSeparator()
        action('save', 'Kaydet', 'Ctrl+S', self.save, file_menu)
        action('save_as', 'Farklı kaydet…', 'Ctrl+Shift+S', lambda: self.save(True), file_menu)
        action('save_all', 'Tümünü kaydet', 'Ctrl+Alt+S', self.save_all, file_menu)
        action('close', 'Sekmeyi kapat', 'Ctrl+W', lambda: self.close_tab(self.tabs.currentIndex()), file_menu)
        file_menu.addSeparator()
        project_sub = file_menu.addMenu(tr('Proje ve Oturum'))
        action('project_settings', 'Proje ayarları…', '', self.project_preferences, project_sub)
        action('project_config', 'Paylaşılabilir proje ayarları (atelier.toml)…', '', self.open_project_config, project_sub)
        action('project_trust', 'Proje güveni…', '', self.show_project_trust, project_sub)
        action('git_init', 'Git deposu başlat…', '', self.git_init, project_sub)
        project_sub.addSeparator()
        action('open_encoding', 'Kodlamayla dosya aç…', '', self.open_with_encoding, project_sub)
        action('recovery', 'Oturumu şimdi yedekle', '', lambda: self.checkpoint(force=True), project_sub)

        # --- Düzenle ---
        for key, label, shortcut, method in [
            ('undo', 'Geri al', 'Ctrl+Z', 'undo'),
            ('redo', 'Yinele', 'Ctrl+Y', 'redo'),
        ]:
            action(key, label, shortcut, lambda m=method: getattr(self.editor, m)() if self.editor else None, edit_menu)
        edit_menu.addSeparator()
        action('find', 'Bul / değiştir', 'Ctrl+F', self.show_find, edit_menu)
        action('replace', 'Değiştir', 'Ctrl+H', self.show_find, edit_menu)
        action('search', 'Projede ara', 'Ctrl+Shift+F', self.show_project_search, edit_menu)
        action('goto_line', 'Satıra git…', 'Ctrl+G', self.goto_line, edit_menu)
        edit_menu.addSeparator()
        action('comment', 'Satır yorumunu aç/kapat', 'Ctrl+/',
               lambda: self.editor.toggle_comment() if self.editor else None, edit_menu)
        action('select_next', 'Sonraki eşleşmeye imleç ekle', 'Ctrl+D',
               lambda: self.editor.select_next_occurrence() if self.editor else None, edit_menu)
        action('select_all_occ', 'Tüm eşleşmelere imleç ekle', 'Ctrl+Shift+L',
               lambda: self.editor.select_all_occurrences() if self.editor else None, edit_menu)
        action('expand_selection', 'Seçimi genişlet', 'Alt+Shift+Right',
               lambda: self.editor.expand_selection() if self.editor else None, edit_menu)
        lines_sub = edit_menu.addMenu(tr('Satır İşlemleri'))
        action('move_up', 'Satırı yukarı taşı', 'Alt+Up',
               lambda: self.editor.move_lines(-1) if self.editor else None, lines_sub)
        action('move_down', 'Satırı aşağı taşı', 'Alt+Down',
               lambda: self.editor.move_lines(1) if self.editor else None, lines_sub)
        action('duplicate_line', 'Satırı çoğalt', 'Ctrl+Shift+D',
               lambda: self.editor.duplicate_lines() if self.editor else None, lines_sub)
        action('delete_line', 'Satırı sil', 'Ctrl+Shift+K',
               lambda: self.editor.delete_lines() if self.editor else None, lines_sub)

        # --- Kod ---
        action('complete', 'Kod tamamla', 'Ctrl+Space', self.complete, code_menu)
        action('code_actions', 'Hızlı düzeltmeler…', 'Ctrl+.', self.code_actions, code_menu)
        action('signature', 'Parametre bilgisi', 'Ctrl+Shift+Space',
               lambda: self.signature(self.current, self.editor) if self.current else None, code_menu)
        action('format', 'Kodu biçimlendir', 'Shift+Alt+F', self.format_document, code_menu)
        code_menu.addSeparator()
        nav_sub = code_menu.addMenu(tr('Gezinme'))
        action('definition', 'Tanıma git', 'F12', self.definition, nav_sub)
        action('peek_definition', 'Tanıma yerinde bak', 'Alt+F12', self.peek_definition, nav_sub)
        action('refs', 'Kullanıldığı yerleri bul', 'Shift+F12', self.references, nav_sub)
        action('symbols', 'Dosyadaki fonksiyon ve sınıflar…', 'Ctrl+Shift+M', self.document_symbols, nav_sub)
        action('project_symbols', 'Projede sembol ara…', 'Ctrl+T', self.project_symbols, nav_sub)
        nav_sub.addSeparator()
        action('back', 'Önceki kod konumu', 'Alt+Left', lambda: self.navigate_history(-1), nav_sub)
        action('forward', 'Sonraki kod konumu', 'Alt+Right', lambda: self.navigate_history(1), nav_sub)
        refactor_sub = code_menu.addMenu(tr('Refactor ve Import'))
        action('rename', 'Sembolü yeniden adlandır…', 'F2', self.rename_symbol, refactor_sub)
        action('extract_variable', 'Seçimi değişkene çıkar…', '', lambda: self.python_refactor('variable'), refactor_sub)
        action('extract_method', 'Seçimi fonksiyona çıkar…', '', lambda: self.python_refactor('method'), refactor_sub)
        refactor_sub.addSeparator()
        action('imports', 'Importları düzenle…', 'Ctrl+Alt+O', lambda: self.python_refactor('imports'), refactor_sub)
        action('missing_import', 'Eksik import ekle…', '', self.add_missing_import, refactor_sub)
        action('format_save', 'Kaydederken Python biçimlendir', '',
               self.set_format_on_save, refactor_sub, True).setChecked(self.format_on_save)
        lint_sub = code_menu.addMenu(tr('Denetim'))
        action('ruff_check', 'Ruff ile denetle', '', lambda: self.run_python_linter('ruff'), lint_sub)
        action('ty_check', 'ty ile tür denetimi yap', '', lambda: self.run_python_linter('ty'), lint_sub)
        code_menu.addSeparator()
        action('python', 'Python ortamını seç / oluştur…', '', self.choose_python, code_menu)

        # --- Çalıştır ---
        action('run', 'Dosyayı çalıştır', 'F5', self.run_file, run_menu)
        action('debug', 'Debug başlat', 'Ctrl+F5', self.start_debug, run_menu)
        action('stop', 'Durdur', 'Shift+F5', self.stop_execution, run_menu)
        run_menu.addSeparator()
        debug_sub = run_menu.addMenu(tr('Hata Ayıklama'))
        action('continue', 'Devam et', 'F6', lambda: self.debugger.action('continue'), debug_sub)
        action('next', 'Satırı geç', 'F10', lambda: self.debugger.action('next'), debug_sub)
        action('step', 'İçine gir', 'F11', lambda: self.debugger.action('stepIn'), debug_sub)
        action('out', 'Dışına çık', 'Shift+F11', lambda: self.debugger.action('stepOut'), debug_sub)
        action('pause', 'Duraklat', '', lambda: self.debugger.pause(), debug_sub)
        debug_sub.addSeparator()
        action('breakpoint', 'Kesme noktası aç/kapat', 'F9', self.toggle_current_breakpoint, debug_sub)
        action('condition', 'Koşullu kesme noktası…', 'Shift+F9', self.edit_breakpoint_condition, debug_sub)
        action('breakpoints', 'Kesme noktalarını yönet…', '', self.show_breakpoints, debug_sub)
        run_menu.addSeparator()
        action('profiles', 'Çalıştırma profilleri…', '', self.run_profiles_dialog, run_menu)
        action('project_tasks', 'Proje komutları…', '', self.project_task_picker, run_menu)
        action('args', 'Program argümanları…', '', self.choose_args, run_menu)
        action('python_status', 'Python durumu…', '', self.show_python_status, run_menu)

        # --- Görünüm ---
        action('palette', 'Komut paleti…', 'Ctrl+Shift+P', self.command_palette, view_menu)
        action('settings', 'Ayarlar…', 'Ctrl+,', self.preferences, view_menu)
        view_menu.addSeparator()
        panels_sub = view_menu.addMenu(tr('Paneller'))
        action('sidebar', 'Kenar panelini aç/kapat', 'Ctrl+B',
               lambda: self.sidebar.setVisible(not self.sidebar.isVisible()), panels_sub)
        action('bottom', 'Alt paneli aç/kapat', 'Ctrl+J',
               lambda: self.bottom.setVisible(not self.bottom.isVisible()), panels_sub)
        action('terminal', 'Terminali aç', 'Ctrl+`', self.show_terminal, panels_sub)
        action('new_terminal', 'Yeni terminal sekmesi', '', self.new_terminal, panels_sub)
        action('git', 'Git değişikliklerini yenile', '', self.refresh_git, panels_sub)
        editor_sub = view_menu.addMenu(tr('Editör Görünümü'))
        action('split', 'Editörü böl / birleştir', 'Ctrl+\\', self.toggle_split, editor_sub)
        action('word_wrap', 'Sözcük kaydırma', 'Alt+Z', self.toggle_word_wrap, editor_sub, True).setChecked(self.word_wrap)
        action('inlay_hints', 'Satır içi tip ipuçları', '', self.toggle_inlay_hints, editor_sub, True).setChecked(
            getattr(self, 'inlay_hints_enabled', True))
        action('minimap', 'Minimap göster/gizle', '', self.toggle_minimap, editor_sub)
        editor_sub.addSeparator()
        action('fold', 'Bloğu katla/aç', 'Ctrl+Shift+[', self.toggle_fold, editor_sub)
        action('unfold', 'Tüm blokları aç', 'Ctrl+Shift+]', self.unfold_all, editor_sub)
        editor_sub.addSeparator()
        action('zoom_in', 'Yazı tipini büyüt', 'Ctrl+=', lambda: self.adjust_font_size(1), editor_sub)
        action('zoom_out', 'Yazı tipini küçült', 'Ctrl+-', lambda: self.adjust_font_size(-1), editor_sub)
        action('zoom_reset', 'Yazı tipi boyutunu sıfırla', 'Ctrl+0', self.reset_font_size, editor_sub)
        tabs_sub = view_menu.addMenu(tr('Sekmeler'))
        action('recent_tab', 'Sonraki sekmeye geç', 'Ctrl+Tab', self.cycle_tabs, tabs_sub)
        action('recent_tab_reverse', 'Önceki sekmeye geç', 'Ctrl+Shift+Tab', lambda: self.cycle_tabs(-1), tabs_sub)

        # --- Yardım ---
        action('help_welcome', 'Hoş Geldiniz ekranı', '', self.show_welcome, help_menu)
        action('help_shortcuts', 'Klavye kısayolları…', 'F1', self.show_shortcuts, help_menu)
        action('help_tools', 'Araç ve ortam durumu (ty / Ruff)…', '', self.show_tool_status, help_menu)
        help_menu.addSeparator()
        action('about', 'Atelier Hakkında…', '', self.show_about, help_menu)

        # --- Redesigned Toolbar ---
        toolbar = QToolBar(tr('Araçlar'))
        toolbar.setObjectName('mainToolbar')
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.addToolBar(toolbar)
        short_names = {
            'new_project': 'Yeni Proje', 'project': 'Proje', 'open': 'Aç', 'save': 'Kaydet',
            'quick_open': 'Hızlı Aç', 'split': 'Böl', 'terminal': 'Terminal',
            'run': 'Çalıştır', 'debug': 'Debug',
            'continue': 'Devam', 'next': 'Adım', 'step': 'İçine', 'out': 'Dışına', 'stop': 'Durdur',
        }

        def toolbar_action(key, compact=False, primary=False):
            original = self.actions[key]
            item = QAction(tr(short_names[key]), self)
            item.setIcon(original.icon())
            shortcut_text = original.shortcut().toString()
            item.setToolTip(original.text() + (f' ({shortcut_text})' if shortcut_text else ''))
            item.triggered.connect(original.trigger)
            original.changed.connect(lambda item=item, original=original: item.setIcon(original.icon()))
            toolbar.addAction(item)
            widget = toolbar.widgetForAction(item)
            if compact:
                widget.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            if primary:
                widget.setProperty('primaryAction', True)
            return item

        toolbar_action('new_project', primary=True)
        toolbar_action('project', compact=True)
        toolbar_action('open', compact=True)
        toolbar_action('save', compact=True)
        toolbar.addSeparator()
        toolbar_action('quick_open', compact=True)
        toolbar_action('split', compact=True)
        toolbar_action('terminal', compact=True)
        spacer = QWidget()
        spacer.setStyleSheet('background: transparent;')
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        from atelier.ui.profile_selector import ProfileSelector
        self.profile_selector = ProfileSelector(self)
        toolbar.addWidget(self.profile_selector)
        toolbar.addSeparator()
        toolbar_action('run', primary=True)
        toolbar_action('debug')
        self.debug_toolbar_actions = [toolbar_action(key, compact=True) for key in ('continue', 'next', 'step', 'out')]
        for item in self.debug_toolbar_actions:
            item.setVisible(False)
        toolbar_action('stop', compact=True)
        try:
            mapping = json.loads(self.settings.value('shortcuts', '{}'))
            if 'reopen_tab' not in mapping and mapping.get('tests') == 'Ctrl+Shift+T':
                mapping.pop('tests')
            for key, value in mapping.items():
                if key in self.actions:
                    self.actions[key].setShortcut(value)
        except (ValueError, TypeError):
            pass

    def adjust_font_size(self, delta):
        new_size = max(9, min(28, self.font_size + delta))
        if new_size == self.font_size:
            return
        self.font_size = new_size
        font = QFont(self.font_family, self.font_size)
        for doc in self.documents:
            for editor in doc.editors:
                editor.setFont(font)
                self.set_editor_indentation(editor)
                editor.update_gutter_margin()
        if not hasattr(self, '_font_save_timer'):
            from PySide6.QtCore import QTimer
            self._font_save_timer = QTimer(self, singleShot=True, interval=250)

            def flush_font_size():
                self.settings.setValue('font_size', self.font_size)
                self.settings.sync()
            self._font_save_timer.timeout.connect(flush_font_size)
        self._font_save_timer.start()
        self.statusBar().showMessage(f'Yazı tipi boyutu: {self.font_size} pt', 2000)

    def reset_font_size(self):
        self.adjust_font_size(12 - self.font_size)

    def toggle_word_wrap(self, enabled=None):
        self.word_wrap = (not self.word_wrap) if enabled is None else bool(enabled)
        self.settings.setValue('word_wrap', self.word_wrap)
        if 'word_wrap' in self.actions:
            self.actions['word_wrap'].setChecked(self.word_wrap)
        mode = QPlainTextEdit.LineWrapMode.WidgetWidth if self.word_wrap else QPlainTextEdit.LineWrapMode.NoWrap
        for doc in self.documents:
            for editor in doc.editors:
                editor.setLineWrapMode(mode)

    def toggle_inlay_hints(self, enabled=None):
        self.inlay_hints_enabled = (not self.inlay_hints_enabled) if enabled is None else bool(enabled)
        self.settings.setValue('inlay_hints', self.inlay_hints_enabled)
        if 'inlay_hints' in self.actions:
            self.actions['inlay_hints'].setChecked(self.inlay_hints_enabled)
        if not self.inlay_hints_enabled:
            for doc in self.documents:
                for editor in doc.editors:
                    editor.inlay_hints = {}
                    editor.viewport().update()
        else:
            for doc in self.documents:
                self.request_inlay_hints(doc)

    def set_editor_indentation(self, editor):
        language = getattr(editor, 'language', 'python')
        editor.indent_width = 2 if language in (
            WEB_FORMAT_LANGUAGES | VALIDATED_LANGUAGES) else self.tab_width
        editor.setTabStopDistance(editor.fontMetrics().horizontalAdvance(' ') * editor.indent_width)

    def style_editor(self, editor):
        editor.auto_completion = self.auto_complete
        editor.show_active_guide = self.active_guide
        editor.minimap_enabled = self.minimap_visible and not getattr(editor, 'large_file', False)
        editor.minimap.setVisible(editor.minimap_enabled)
        editor.setLineWrapMode(
            QPlainTextEdit.LineWrapMode.WidgetWidth if self.word_wrap else QPlainTextEdit.LineWrapMode.NoWrap)
        editor.setFont(QFont(self.font_family, self.font_size))
        self.set_editor_indentation(editor)
        target_style = syntax_style(self.theme)
        if editor.highlighter.style is not target_style:
            editor.highlighter.style = target_style
            editor.highlighter.rehighlight()
        editor.update_gutter_margin()

    def apply_theme(self):
        colors = PALETTES[self.theme]
        palette = QPalette()
        for role, key in [
            (QPalette.ColorRole.Window, 'bg'),
            (QPalette.ColorRole.WindowText, 'text'),
            (QPalette.ColorRole.Base, 'editor'),
            (QPalette.ColorRole.AlternateBase, 'panel'),
            (QPalette.ColorRole.Text, 'text'),
            (QPalette.ColorRole.Button, 'surface'),
            (QPalette.ColorRole.ButtonText, 'text'),
            (QPalette.ColorRole.Highlight, 'selection'),
            (QPalette.ColorRole.HighlightedText, 'text'),
            (QPalette.ColorRole.ToolTipBase, 'panel'),
            (QPalette.ColorRole.ToolTipText, 'text'),
            (QPalette.ColorRole.PlaceholderText, 'muted'),
            (QPalette.ColorRole.Link, 'accent'),
        ]:
            palette.setColor(role, QColor(colors[key]))
        for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors['muted']))
        palette.setColor(QPalette.ColorRole.Mid, QColor(colors['border']))
        app = QApplication.instance()
        if app.font().family() != 'Segoe UI' or app.font().pointSize() != 9:
            app.setFont(QFont('Segoe UI', 9))
        app.setPalette(palette)
        app.setStyleSheet(stylesheet(self.theme))
        color = self.theme_icon_color()
        if getattr(self, '_applied_icon_color', None) != color:
            if getattr(self, '_applied_icon_color', None) is not None:
                for key, act in self.actions.items():
                    act.setIcon(icon(key, color))
                for button in self.findChildren(QPushButton):
                    if button.property('materialButton'):
                        button.setIcon(for_text(button.property('materialIconKey') or button.text(), color))
            self._applied_icon_color = color
        for doc in self.documents:
            self.style_editor(doc.editors[0])
            for editor in doc.editors[1:]:
                self.style_editor(editor)
            doc.paint_diagnostics()
            doc.render_markdown()

    def preferences(self):
        from atelier.ui.settings import SettingsDialog
        dialog = SettingsDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def update_position(self):
        self.format_button.setEnabled(self.current is not None)
        if self.current:
            text_format = self.current.text_format
            self.format_button.setText(f'{text_format.encoding_label} · {text_format.newline_label}')
        else:
            self.format_button.setText('—')
        if self.editor:
            cursor = self.editor.textCursor()
            kind = self.current.language
            language = {'text': tr('Metin'), 'javascript': 'JavaScript', 'python': 'Python',
                        'markdown': 'Markdown'}.get(kind, kind.upper())
            mode = ' · ' + tr('Büyük dosya modu') if self.current.large_file else ''
            self.position_label.setText(
                f'{language}{mode}  ·  {cursor.blockNumber() + 1}:{cursor.positionInBlock() + 1}')

    def populate_file_format_menu(self):
        from atelier.storage.text_format import NEWLINES

        menu = self.format_button.menu()
        menu.clear()
        doc = self.current
        if not doc:
            return
        reopen = menu.addAction(tr('Kodlamayla yeniden aç…'), self.reload_with_encoding)
        reopen.setEnabled(doc.path is not None)
        menu.addAction(tr('Kodlamayla kaydet…'), self.save_with_encoding)
        endings = menu.addMenu(tr('Satır sonu'))
        for name in NEWLINES:
            act = endings.addAction(name)
            act.setCheckable(True)
            act.setChecked(name == doc.text_format.newline_label)
            act.triggered.connect(lambda checked=False, label=name: self.set_document_newline(label))

    def show_text(self, title, text):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(950, 650)
        layout = QVBoxLayout(dialog)
        view = QPlainTextEdit(readOnly=True)
        view.setPlainText(text)
        family = self.font_family.replace('"', '').replace(';', '')
        view.setStyleSheet(f'font-family:"{family}"; font-size:{max(10, self.font_size - 1)}pt;')
        if title.startswith('Git geçmişi'):
            import re
            split = QSplitter(Qt.Orientation.Vertical)
            split.addWidget(view)
            commit_diff = QPlainTextEdit(readOnly=True)
            commit_diff.setPlaceholderText('Farkını görmek için yukarıda bir commit satırına tıklayın…')
            commit_diff.setStyleSheet(f'font-family:"{family}"; font-size:{max(10, self.font_size - 1)}pt;')
            split.addWidget(commit_diff)
            split.setSizes([280, 320])
            layout.addWidget(split, 1)

            def inspect_commit():
                line = view.textCursor().block().text()
                match = re.search(r'\b([0-9a-f]{7,40})\b', line)
                if match:
                    self.git_command(
                        ['show', '--stat', '--patch', '--no-color', match[1]],
                        lambda code, out: commit_diff.setPlainText(out if code == 0 else out),
                        passive=True,
                    )
            view.cursorPositionChanged.connect(inspect_commit)
        else:
            layout.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()
        dialog.deleteLater()

    def command_palette(self):
        dialog = CommandPalette(self)
        dialog.exec()
        dialog.deleteLater()

    def show_about(self):
        from atelier.ui.help_dialogs import AboutDialog
        dialog = AboutDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def show_shortcuts(self):
        from atelier.ui.help_dialogs import ShortcutsDialog
        dialog = ShortcutsDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def show_tool_status(self):
        from atelier.ui.help_dialogs import ToolStatusDialog
        dialog = ToolStatusDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def goto_test(self, path, line):
        self.remember_location()
        doc = self.open_path(path)
        if doc:
            self.goto(doc, {'line': line, 'character': 0}, record=False)
            self.remember_location()
