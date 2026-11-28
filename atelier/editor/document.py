"""Shared document state and editor views."""
import uuid
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QTextCursor, QTextCharFormat
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel, QComboBox, QTextEdit
from atelier.editor.widget import Editor
from atelier.languages.validation import LANGUAGES as VALIDATED_LANGUAGES
from atelier.storage.text_format import TextFormat


class Document(QWidget):
    def __init__(self, window, path=None, text='', text_format=None):
        super().__init__()
        self.window = window
        self.path = Path(path).resolve() if path else None
        self.text_format = text_format or TextFormat()
        self.large_file = len(text) > 1_000_000 or text.count(
            '\n') >= 20000 or any(len(line) > 20000 for line in text.split('\n'))
        self.save_worker = None
        self.uri = (self.path or window.root / f'__untitled_{uuid.uuid4().hex}.py').as_uri()
        self.version = 0
        self.synced = None
        self.diagnostics = []
        self.lsp_diagnostics = []
        self.ruff_diagnostics = []
        self.ruff_worker = None
        self.ruff_timer = QTimer(self, singleShot=True, interval=450)
        self.ruff_timer.timeout.connect(lambda: window.queue_ruff_lint(self))
        self.breakpoints = set()
        self.breakpoint_cursors = {}
        self.breakpoint_conditions = {}
        self.editors = []
        self.active_editor = None
        self.loading = True
        self.external_pending = False
        self.saved_text = text
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.external_bar = QWidget()
        external_layout = QHBoxLayout(self.external_bar)
        self.external_label = QLabel('Dosya dışarıda değişti.')
        external_layout.addWidget(self.external_label, 1)
        window.button(external_layout, 'Yeniden yükle', lambda: window.reload_document(self))
        window.button(external_layout, 'Karşılaştır', lambda: window.compare_external(self))
        window.button(external_layout, 'Yerel içeriği tut', self.keep_external_local)
        layout.addWidget(self.external_bar)
        self.external_bar.hide()
        self.markdown_bar = QWidget()
        markdown_layout = QHBoxLayout(self.markdown_bar)
        markdown_layout.setContentsMargins(8, 3, 8, 3)
        markdown_layout.addWidget(QLabel('MARKDOWN'))
        self.markdown_mode = QComboBox()
        self.markdown_mode.addItems(['Kaynak', 'Kaynak + Önizleme', 'Önizleme', 'HTML kaynağı'])
        self.markdown_mode.setCurrentIndex(1)
        markdown_layout.addWidget(self.markdown_mode)
        markdown_layout.addStretch()
        window.button(markdown_layout, 'HTML dışa aktar', lambda: window.export_markdown(self))
        layout.addWidget(self.markdown_bar)
        self.content_split = QSplitter()
        self.splitter = QSplitter()
        self.content_split.addWidget(self.splitter)
        self._preview = None
        layout.addWidget(self.content_split, 1)
        self.markdown_timer = QTimer(self, interval=220, singleShot=True)
        self.markdown_timer.timeout.connect(self.render_markdown)
        self.markdown_mode.currentIndexChanged.connect(self.update_markdown_mode)
        self.timer = QTimer(self, singleShot=True, interval=250)
        self.timer.timeout.connect(lambda: window.sync_document(self))
        self.completion_timer = QTimer(self, singleShot=True, interval=window.completion_delay)
        self.completion_timer.timeout.connect(lambda: window.complete(self))
        # Qt can still be updating text layout when it emits cursor and content signals.
        self.diagnostics_timer = QTimer(self, singleShot=True)
        self.diagnostics_timer.timeout.connect(self.paint_diagnostics)
        self.validation_worker = None
        self.edit_generation = 0
        self.validation_timer = QTimer(self, singleShot=True, interval=300)
        self.validation_timer.timeout.connect(lambda: window.queue_validation(self))
        editor = self.add_view()
        editor.setPlainText(text)
        editor.document().setModified(False)
        editor.document().contentsChange.connect(self.changed)
        editor.document().modificationChanged.connect(lambda _: window.refresh_tabs())
        self.loading = False
        self.update_breadcrumb()
        self.update_language()

    def update_breadcrumb(self):
        return None

    def update_language(self):
        from atelier.editor.highlighting import FILE_LANGUAGES
        suffix = self.path.suffix.lower() if self.path else '.py'
        self.language = FILE_LANGUAGES.get(suffix, 'text')
        if self.language != 'python':
            self.diagnostics = []
        for editor in self.editors:
            editor.language = self.language
            self.window.set_editor_indentation(editor)
            editor.snippet_session.cancel()
            editor.structure.language = self.language
            editor.structure.source = None
            editor.structure.rebuild()
        self.editor.highlighter.set_language(self.language)
        self.validation_timer.stop()
        if self.language in VALIDATED_LANGUAGES and not self.large_file:
            self.validation_timer.start()
        self.markdown_bar.setVisible(self.language == 'markdown' and not self.large_file)
        self.update_markdown_mode()
        self.paint_diagnostics()

    def keep_external_local(self):
        self.external_bar.hide()
        # Explicitly keeping an older local copy must also protect it on close.
        self.editor.document().setModified(True)

    @property
    def preview(self):
        if self._preview is None:
            from atelier.ui.markdown import MarkdownPreview
            self._preview = MarkdownPreview()
            self.content_split.addWidget(self._preview)
            self.content_split.setSizes([650, 500])
        return self._preview

    def render_markdown(self):
        if self.language == 'markdown' and not self.large_file:
            self.preview.render(
                self.editor.toPlainText(),
                self.path.parent if self.path else self.window.root,
                self.window.theme)

    def update_markdown_mode(self, *_):
        markdown = getattr(self, 'language', '') == 'markdown' and not self.large_file
        if not markdown:
            if self._preview is not None:
                self._preview.hide()
            self.splitter.setVisible(True)
            return
        index = self.markdown_mode.currentIndex()
        preview = self.preview
        preview.setVisible(index != 0)
        self.splitter.setVisible(index in (0, 1))
        preview.tabs.setCurrentIndex(1 if index == 3 else 0)
        self.render_markdown()

    @property
    def editor(self):
        return self.active_editor or self.editors[0]

    def add_view(self):
        editor = Editor()
        if self.editors:
            editor.highlighter.setDocument(None)
            editor.setDocument(self.editors[0].document())
            editor.highlighter = self.editors[0].highlighter
            editor.configure_navigation()
        editor.breakpoints = self.breakpoints
        editor.complete.connect(self.completion_timer.start)
        editor.signature_timer = QTimer(editor, interval=180, singleShot=True)
        editor.signature_requested.connect(editor.signature_timer.start)
        editor.signature_timer.timeout.connect(lambda: self.window.signature(self, editor))
        editor.hover_requested.connect(lambda pos: self.window.hover(self, editor, pos))
        editor.breakpoint_toggled.connect(lambda line: self.window.toggle_breakpoint(self, line))
        editor.quick_fix_requested.connect(self.window.code_actions)
        editor.zoom_requested.connect(self.window.adjust_font_size)
        editor.definition_clicked.connect(self.window.definition)
        editor.link_highlight_changed.connect(self.paint_diagnostics)
        editor.cursorPositionChanged.connect(lambda: self.cursor_changed(editor))
        editor.installEventFilter(self.window)
        self.editors.append(editor)
        self.splitter.addWidget(editor)
        editor.large_file = self.large_file
        editor.structure.enabled = not self.large_file
        if self.large_file:
            editor.highlighter.setDocument(None)
        editor.language = getattr(self, 'language', 'python')
        self.window.style_editor(editor)
        return editor

    def cursor_changed(self, editor):
        if editor.hasFocus():
            self.active_editor = editor
        editor.popup.hide()
        if editor.signature_popup.isVisible():
            editor.signature_timer.start()
        self.window.update_position()
        self.diagnostics_timer.start()

    def changed(self, position=0, removed=0, added=0):
        if self.loading or (removed == 0 and added == 0):
            return
        self.edit_generation += 1
        if not self.large_file and (self.editor.document().characterCount() > 1_000_000 or self.editor.blockCount(
        ) > 20000 or self.editor.document().findBlock(position).length() > 20001):
            self.enter_large_mode()
        if self.breakpoint_cursors:
            conditions = {cursor.blockNumber() + 1: self.breakpoint_conditions[line]
                          for line, cursor in self.breakpoint_cursors.items() if line in self.breakpoint_conditions}
            anchors = {
                cursor.blockNumber() +
                1: cursor for cursor in self.breakpoint_cursors.values()}
            self.breakpoint_cursors = anchors
            self.breakpoint_conditions = conditions
            self.breakpoints.clear()
            self.breakpoints.update(anchors)
        self.diagnostics = []
        self.lsp_diagnostics = []
        self.ruff_diagnostics = []
        for editor in self.editors:
            editor.inlay_hints = {}
            editor.popup.hide()
            if editor.signature_popup.isVisible():
                editor.signature_timer.start()
        if not self.large_file:
            self.timer.start()
            self.markdown_timer.start()
            if self.language == 'python':
                self.ruff_timer.start()
            if self.language in VALIDATED_LANGUAGES:
                self.validation_timer.start()
        self.diagnostics_timer.start()
        self.window.refresh_problems()

    def enter_large_mode(self):
        self.large_file = True
        self.timer.stop()
        self.completion_timer.stop()
        self.markdown_timer.stop()
        self.validation_timer.stop()
        self.ruff_timer.stop()
        if self.synced is not None and self.window.lsp and self.window.lsp.initialized:
            self.window.lsp.notify('textDocument/didClose', {'textDocument': {'uri': self.uri}})
        self.synced = None
        self.diagnostics = []
        self.lsp_diagnostics = []
        self.ruff_diagnostics = []
        for editor in self.editors:
            editor.inlay_hints = {}
            editor.large_file = True
            editor.highlighter.setDocument(None)
            editor.structure.enabled = False
            editor.structure.rebuild()
            editor.minimap_enabled = False
            editor.minimap.hide()
            editor.update_gutter_margin()
            editor.signature_timer.stop()
            editor.hover_timer.stop()
            editor.popup.hide()
            editor.signature_popup.hide()
        self.markdown_bar.hide()
        self.update_markdown_mode()
        self.window.update_position()

    @staticmethod
    def matching_bracket(editor):
        doc = editor.document()
        total = doc.characterCount()
        if total <= 1:
            return None
        pos = editor.textCursor().position()
        pairs = {'(': ')', '[': ']', '{': '}'}
        reverse = {')': '(', ']': '[', '}': '{'}
        probe = None
        if pos < total - 1 and doc.characterAt(pos) in pairs:
            probe = (pos, doc.characterAt(pos), 1)
        elif pos > 0 and doc.characterAt(pos - 1) in reverse:
            probe = (pos - 1, doc.characterAt(pos - 1), -1)
        elif pos > 0 and doc.characterAt(pos - 1) in pairs:
            probe = (pos - 1, doc.characterAt(pos - 1), 1)
        elif pos < total - 1 and doc.characterAt(pos) in reverse:
            probe = (pos, doc.characterAt(pos), -1)
        if probe is None:
            return None
        start, ch, step = probe
        target = pairs[ch] if step > 0 else reverse[ch]
        depth = 0
        limit = min(total - 1, start + 5000) if step > 0 else max(0, start - 5000)
        index = start
        while (index <= limit if step > 0 else index >= limit):
            current = doc.characterAt(index)
            if current == ch:
                depth += 1
            elif current == target:
                depth -= 1
                if depth == 0:
                    return start, index
            index += step
        return None

    def paint_diagnostics(self):
        for editor in self.editors:
            if not editor.isVisible():
                continue
            selections = []
            current = QTextEdit.ExtraSelection()
            current.cursor = editor.textCursor()
            current.cursor.clearSelection()
            current.format.setBackground(
                QColor('#1a2232' if self.window.theme == 'Gece' else '#eef4ff'))
            current.format.setProperty(QTextCharFormat.Property.FullWidthSelection, True)
            selections.append(current)
            if not self.large_file:
                pair = self.matching_bracket(editor)
                if pair:
                    match_bg = QColor('#2d4368' if self.window.theme == 'Gece' else '#cfe0ff')
                    for pos in pair:
                        bracket = QTextEdit.ExtraSelection()
                        bracket.cursor = QTextCursor(editor.document())
                        bracket.cursor.setPosition(pos)
                        bracket.cursor.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
                        bracket.format.setBackground(match_bg)
                        selections.append(bracket)
                # Soft occurrence highlighting for the identifier under cursor
                word_cursor = QTextCursor(editor.textCursor())
                if not word_cursor.hasSelection():
                    word_cursor.select(QTextCursor.SelectionType.WordUnderCursor)
                word = word_cursor.selectedText()
                if len(word) >= 2 and word.isidentifier():
                    import keyword
                    import re
                    if not keyword.iskeyword(word):
                        doc_text = editor.toPlainText()
                        if len(doc_text) <= 200_000:
                            occ_bg = QColor('#22324d' if self.window.theme == 'Gece' else '#dfe9ff')
                            pat = re.compile(r'\b' + re.escape(word) + r'\b')
                            matches = list(pat.finditer(doc_text))
                            if 1 < len(matches) <= 150:
                                for m in matches:
                                    occ = QTextEdit.ExtraSelection()
                                    occ.cursor = QTextCursor(editor.document())
                                    occ.cursor.setPosition(m.start())
                                    occ.cursor.setPosition(m.end(), QTextCursor.MoveMode.KeepAnchor)
                                    occ.format.setBackground(occ_bg)
                                    selections.append(occ)
                # PyCharm-style Ctrl+Hover clickable definition link highlight
                if editor.ctrl_link_span:
                    l_start, l_end = editor.ctrl_link_span
                    link = QTextEdit.ExtraSelection()
                    link.cursor = QTextCursor(editor.document())
                    link.cursor.setPosition(l_start)
                    link.cursor.setPosition(l_end, QTextCursor.MoveMode.KeepAnchor)
                    link.format.setForeground(QColor('#7aa2f7' if self.window.theme == 'Gece' else '#2563eb'))
                    link.format.setFontUnderline(True)
                    selections.append(link)
            editor.diagnostic_lines.clear()
            for diagnostic in self.diagnostics:
                region = diagnostic['range']
                line = region['start']['line']
                severity = diagnostic.get('severity', 1)
                editor.diagnostic_lines[line] = min(severity, editor.diagnostic_lines.get(line, 4))
                start, end = editor.offset(region['start']), editor.offset(region['end'])
                if start == end:
                    if start < editor.document().characterCount() - 1:
                        end += 1
                    elif start:
                        start -= 1
                selection = QTextEdit.ExtraSelection()
                selection.cursor = QTextCursor(editor.document())
                selection.cursor.setPosition(start)
                selection.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
                selection.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
                selection.format.setUnderlineColor(
                    QColor('#fb7185' if severity == 1 else '#fbbf24'))
                selection.format.setToolTip(diagnostic['message'])
                selections.append(selection)
            if editor.execution_line:
                block = editor.document().findBlockByNumber(editor.execution_line - 1)
                if block.isValid():
                    selection = QTextEdit.ExtraSelection()
                    selection.cursor = QTextCursor(block)
                    selection.format.setBackground(
                        QColor('#53431e' if self.window.theme == 'Gece' else '#ffecad'))
                    selection.format.setForeground(
                        QColor('#fff4c2' if self.window.theme == 'Gece' else '#493400'))
                    selection.format.setProperty(QTextCharFormat.Property.FullWidthSelection, True)
                    selections.append(selection)
            editor.setExtraSelections(selections)
            editor.gutter.update()
