"""PySide6 Python editor. Run with the interpreter containing requirements.txt."""
import re
from atelier.editor.multicursor import MultiCursorMixin

from PySide6.QtCore import QRectF, QTimer, Qt, Signal, QSize
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QTextCursor
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QWidget
from atelier.ui.completion_popup import CompletionPopup


def units(text):
    return len(text.encode('utf-16-le')) // 2


from atelier.editor.highlighting import Highlighter




class LineNumbers(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            block = self.editor.cursorForPosition(event.position().toPoint()).blockNumber()
            if event.position().x() > self.width() - 17:
                self.editor.structure.toggle(block)
            else:
                self.editor.breakpoint_toggled.emit(block + 1)


class Editor(MultiCursorMixin, QPlainTextEdit):
    complete = Signal()
    signature_requested = Signal()
    hover_requested = Signal(object)
    breakpoint_toggled = Signal(int)
    quick_fix_requested = Signal()
    zoom_requested = Signal(int)
    definition_clicked = Signal(object)
    link_highlight_changed = Signal()

    def __init__(self):
        super().__init__()
        self.secondary_cursors = []
        self.find_highlights = []
        self.show_active_guide = True
        self.caret_blink_on = True
        self.caret_blink_timer = QTimer(self)
        self.caret_blink_timer.timeout.connect(self._toggle_cursor_blink)
        self.setFont(QFont('Consolas', 12))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(' ') * 4)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.highlighter = Highlighter(self.document())
        self.gutter = LineNumbers(self)
        self.diagnostic_lines = {}
        self.inlay_hints = {}
        self.ctrl_link_span = None
        self.breakpoints = set()
        self.git_lines = {}
        self.execution_line = None
        self.setMouseTracking(True)
        self.hover_timer = QTimer(self, singleShot=True, interval=550)
        self.hover_timer.timeout.connect(lambda: self.hover_requested.emit(self.hover_position))
        self.hover_position = None
        self.blockCountChanged.connect(self.update_gutter_margin)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.gutter.update)
        self.update_gutter_margin()
        self.popup = CompletionPopup(self)
        self.popup.itemClicked.connect(self.accept_completion)
        from atelier.editor.signature import SignaturePopup
        self.signature_popup=SignaturePopup(self)
        self.language = 'python'
        from atelier.editor.snippets import SnippetSession
        self.snippet_session = SnippetSession(self)
        self.minimap_enabled = True
        from atelier.editor.folding import MiniMap
        self.minimap = MiniMap(self)
        self.configure_navigation()
        self.update_gutter_margin()

    def configure_navigation(self):
        from atelier.editor.folding import CodeStructure
        document = self.document()
        if not hasattr(document, '_structure'):
            document._structure = CodeStructure(document)
        self.structure = document._structure
        self.structure.updated.connect(self.navigation_updated)
        self.navigation_updated()

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        if self.language == 'python':
            self.setFocus()
            if not self.textCursor().hasSelection():
                self.setTextCursor(self.cursorForPosition(event.pos()))
            menu.addSeparator()
            fix = menu.addAction('Hızlı düzeltmeler…')
            fix.triggered.connect(self.quick_fix_requested)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def setPlainText(self,text):
        self.secondary_cursors=[]
        super().setPlainText(text)

    def navigation_updated(self):
        self.gutter.update()
        self.minimap.update()
        self.viewport().update()

    def reveal_line(self, line):
        self.structure.reveal(line)

    def _clear_ctrl_link(self):
        if self.ctrl_link_span is not None:
            self.ctrl_link_span = None
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor)
            self.link_highlight_changed.emit()

    def _identifier_span_at(self, point):
        cursor = self.cursorForPosition(point)
        block = cursor.block()
        if not block.isValid():
            return None
        text = block.text()
        col = cursor.positionInBlock()
        if col >= len(text) or not (text[col].isalnum() or text[col] == '_'):
            if col > 0 and (text[col - 1].isalnum() or text[col - 1] == '_'):
                col -= 1
            else:
                return None
        start = col
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] == '_'):
            start -= 1
        end = col + 1
        while end < len(text) and (text[end].isalnum() or text[end] == '_'):
            end += 1
        word = text[start:end]
        import keyword
        if not word.isidentifier() or keyword.iskeyword(word):
            return None
        return block.position() + start, block.position() + end

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        point = event.position().toPoint()
        self.hover_position = point
        if (self.language == 'python' and not getattr(self, 'large_file', False)
                and (event.modifiers() & Qt.KeyboardModifier.ControlModifier)):
            span = self._identifier_span_at(point)
            if span != self.ctrl_link_span:
                self.ctrl_link_span = span
                self.viewport().setCursor(
                    Qt.CursorShape.PointingHandCursor if span else Qt.CursorShape.IBeamCursor)
                self.link_highlight_changed.emit()
        else:
            self._clear_ctrl_link()
        self.hover_timer.start()

    def mousePressEvent(self, event):
        mods = event.modifiers()
        if (event.button() == Qt.MouseButton.LeftButton
                and (mods & Qt.KeyboardModifier.ControlModifier)
                and not (mods & Qt.KeyboardModifier.AltModifier)
                and self.language == 'python' and not getattr(self, 'large_file', False)):
            point = event.position().toPoint()
            span = self._identifier_span_at(point)
            if span:
                self._clear_ctrl_link()
                self.secondary_cursors.clear()
                self.setTextCursor(self.cursorForPosition(point))
                self.definition_clicked.emit(point)
                return
        if mods & Qt.KeyboardModifier.AltModifier and event.button() == Qt.MouseButton.LeftButton:
            self.secondary_cursors.append(QTextCursor(self.textCursor()))
            self.setTextCursor(self.cursorForPosition(event.position().toPoint()))
            self.refresh_multi()
            return
        self.secondary_cursors.clear()
        super().mousePressEvent(event)
        self.refresh_multi()

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Control:
            self._clear_ctrl_link()
        super().keyReleaseEvent(event)

    def leaveEvent(self, event):
        self.hover_timer.stop()
        self.hover_position = None
        self._clear_ctrl_link()
        super().leaveEvent(event)

    def _toggle_cursor_blink(self):
        if not self.secondary_cursors or not self.hasFocus():
            self.caret_blink_timer.stop()
            self.caret_blink_on = True
            return
        self.caret_blink_on = not self.caret_blink_on
        self.viewport().update()

    def reset_cursor_blink(self):
        self.caret_blink_on = True
        flash = QApplication.cursorFlashTime() if QApplication.instance() else 1000
        if self.secondary_cursors and self.hasFocus() and flash > 0:
            self.caret_blink_timer.start(max(120, flash // 2))
        else:
            self.caret_blink_timer.stop()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.reset_cursor_blink()

    def focusOutEvent(self, event):
        self.popup.hide()
        self._clear_ctrl_link()
        if hasattr(self, 'signature_popup'):
            self.signature_popup.hide()
        self.caret_blink_timer.stop()
        self.caret_blink_on = False
        self.viewport().update()
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta:
                self.zoom_requested.emit(1 if delta > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)

    def gutter_width(self):
        return 43 + self.fontMetrics().horizontalAdvance('9') * len(str(max(1, self.blockCount())))

    def update_gutter_margin(self, *_):
        left = self.gutter_width()
        right = 106 if getattr(self, 'minimap_enabled', False) else 0
        margins = self.viewportMargins()
        if margins.left() != left or margins.right() != right:
            self.setViewportMargins(left, 0, right, 0)

    def update_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_gutter_margin()
        if hasattr(self, 'minimap'):
            self.minimap.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.gutter.setGeometry(rect.left(), rect.top(), self.gutter_width(), rect.height())
        if hasattr(self, 'minimap'):
            self.minimap.setGeometry(rect.right() - 105, rect.top(), 106, rect.height())

    def paint_gutter(self, event):
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), self.palette().base())
        painter.setPen(self.palette().mid().color())
        painter.drawLine(self.gutter.width() - 1, event.rect().top(), self.gutter.width() - 1, event.rect().bottom())
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        while block.isValid() and top <= event.rect().bottom():
            height = round(self.blockBoundingRect(block).height())
            line = block.blockNumber()
            if block.isVisible() and top + height >= event.rect().top():
                light = self.palette().window().color().lightness() >= 128
                painter.setPen(QColor(('#243047' if light else '#e5e7eb') if line == self.textCursor().blockNumber() else '#778196'))
                painter.drawText(0, top, self.gutter.width() - 22, self.fontMetrics().height(),
                                 Qt.AlignmentFlag.AlignRight, str(line + 1))
                if hasattr(self, 'structure') and line in self.structure.regions:
                    x,y = self.gutter.width()-11, top+height//2
                    if line in self.structure.folded:
                        painter.drawLine(x-2,y-4,x+2,y)
                        painter.drawLine(x+2,y,x-2,y+4)
                    else:
                        painter.drawLine(x-4,y-2,x,y+2)
                        painter.drawLine(x,y+2,x+4,y-2)
                if line in self.diagnostic_lines:
                    painter.setBrush(QColor('#f87171' if self.diagnostic_lines[line] == 1 else '#fbbf24'))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(3, top + 5, 6, 6)
                if line + 1 in self.breakpoints:
                    painter.setBrush(QColor('#fb7185'))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.drawEllipse(11, top + 4, 9, 9)
                if line in self.git_lines:
                    painter.fillRect(self.gutter.width() - 3, top, 3, max(height, 3), QColor(self.git_lines[line]))
                if self.execution_line == line + 1:
                    painter.setPen(QColor('#fbbf24'))
                    painter.drawText(1, top, 12, height, Qt.AlignmentFlag.AlignCenter, '▶')
            top += height
            if hasattr(self, 'structure') and line in self.structure.folded:
                block = self.document().findBlockByNumber(self.structure.regions[line] + 1)
            else:
                block = block.next()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not hasattr(self, 'structure'):
            return
        painter = QPainter(self.viewport())
        painter.setPen(QColor('#526888' if self.palette().base().color().lightness() < 128 else '#a6b6ca'))
        current = self.textCursor().blockNumber()
        scopes = [start for start,end in self.structure.regions.items() if start <= current <= end]
        active = max(scopes) if scopes and self.show_active_guide and self.language=='python' else None
        column = 0
        end = -1
        if active is not None:
            header = self.document().findBlockByNumber(active).text().expandtabs(4)
            column = len(header)-len(header.lstrip())
            end = self.structure.regions[active]
            while end>active and not self.document().findBlockByNumber(end).text().strip():
                end-=1
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        space = self.fontMetrics().horizontalAdvance(' ')
        while block.isValid() and top <= event.rect().bottom():
            height = round(self.blockBoundingRect(block).height())
            if block.isVisible():
                origin = self.cursorRect(QTextCursor(block)).left()
                if active is not None and active < block.blockNumber() <= end:
                    x = round(origin + column*space + 1)
                    painter.drawLine(x, top, x, top+height)
                if block.blockNumber() in self.structure.folded:
                    cursor = QTextCursor(block)
                    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                    painter.drawText(self.cursorRect(cursor).right()+12,top+self.fontMetrics().ascent(),
                                     f'⋯ {self.structure.regions[block.blockNumber()]-block.blockNumber()} satır')
                elif self.inlay_hints and block.blockNumber() in self.inlay_hints:
                    hints_text = '  '.join(self.inlay_hints[block.blockNumber()])
                    cursor = QTextCursor(block)
                    cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                    hint_x = self.cursorRect(cursor).right() + 14
                    hint_font = QFont(self.font())
                    hint_font.setPointSize(max(8, self.font().pointSize() - 2))
                    fm = QFontMetrics(hint_font)
                    pill_w = fm.horizontalAdvance(hints_text) + 10
                    pill_h = min(height - 2, fm.height() + 2)
                    pill_y = top + max(1, (height - pill_h) // 2)
                    light = self.palette().base().color().lightness() >= 128
                    painter.save()
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor('#e7ecf6' if light else '#1e2636'))
                    painter.drawRoundedRect(QRectF(hint_x, pill_y, pill_w, pill_h), 4, 4)
                    painter.setFont(hint_font)
                    painter.setPen(QColor('#5e6c82' if light else '#7c8ea8'))
                    painter.drawText(
                        QRectF(hint_x + 5, pill_y, pill_w - 10, pill_h),
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                        hints_text,
                    )
                    painter.restore()
            top += height
            line = block.blockNumber()
            if line in self.structure.folded:
                block = self.document().findBlockByNumber(self.structure.regions[line] + 1)
            else:
                block = block.next()
        if self.secondary_cursors and self.hasFocus() and self.caret_blink_on:
            caret_color = self.palette().text().color()
            for cursor in self.secondary_cursors:
                rect = self.cursorRect(cursor)
                painter.fillRect(rect.left(), rect.top(), max(2, self.cursorWidth()), rect.height(), caret_color)

    def keyPressEvent(self, event):
        if self.multi_key(event):
            return
        key = event.key()
        if key == Qt.Key.Key_Escape and self.snippet_session.stops:
            self.snippet_session.cancel()
            self.popup.hide()
            return
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            if self.snippet_session.stops:
                self.snippet_session.advance(key == Qt.Key.Key_Backtab)
                self.popup.hide()
                return
            if key == Qt.Key.Key_Tab and not self.popup.isVisible() and not self.textCursor().hasSelection() and self.snippet_session.expand():
                self.popup.hide()
                return
        if key == Qt.Key.Key_Escape:
            self.popup.hide()
            return
        popup_was_visible = self.popup.isVisible()
        if popup_was_visible:
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                self.accept_completion(self.popup.currentItem())
                return
            if key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                delta = 1 if key == Qt.Key.Key_Down else -1
                self.popup.setCurrentRow((self.popup.currentRow() + delta) % self.popup.count())
                return
            self.popup.hide()
        if key == Qt.Key.Key_Space and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.complete.emit()
            return
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            if self.textCursor().hasSelection() or key == Qt.Key.Key_Backtab:
                self.indent_selection(key == Qt.Key.Key_Backtab)
            else:
                self.insertPlainText(' '*getattr(self,'indent_width',4))
            return
        if self.language != 'python':
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                cursor = self.textCursor()
                before = cursor.block().text().encode('utf-16-le')[:cursor.positionInBlock() * 2].decode('utf-16-le', 'ignore')
                indent = re.match(r'\s*', before).group()
                extra = ' ' * getattr(self, 'indent_width', 2) if self.language in ('json', 'css', 'javascript') and before.rstrip().endswith(('{', '[')) else ''
                self.insertPlainText('\n' + indent + extra)
                return
            typed = event.text()
            super().keyPressEvent(event)
            if self.language == 'html' and not getattr(self, 'large_file', False) and getattr(self, 'auto_completion', True):
                if typed and (typed.isalnum() or typed in ('<', '/', '-', ' ')):
                    from atelier.languages.html import completion_context
                    before, _ = completion_context(self.textCursor())
                    if before.rfind('<') > before.rfind('>'):
                        self.complete.emit()
            return
        if event.text() in ('(', '[', '{', '"', "'") and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            opening = event.text()
            closing = {'(': ')', '[': ']', '{': '}', '"': '"', "'": "'"}[opening]
            cursor = self.textCursor()
            if cursor.hasSelection():
                text = cursor.selectedText().replace('\u2029', '\n')
                cursor.insertText(opening + text + closing)
            else:
                ahead = self.document().characterAt(cursor.position())
                behind = self.document().characterAt(max(0, cursor.position()-1))
                if opening in ('"', "'") and (behind.isalnum() or behind == '\\'):
                    super().keyPressEvent(event)
                    return
                if ahead == closing and opening == closing:
                    cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
                else:
                    cursor.insertText(opening + closing)
                    cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
            self.setTextCursor(cursor)
            if opening == '(':
                self.signature_requested.emit()
            return
        if event.text() in (')', ']', '}') and not self.textCursor().hasSelection() and self.document().characterAt(self.textCursor().position()) == event.text():
            self.moveCursor(QTextCursor.MoveOperation.NextCharacter)
            return
        if key == Qt.Key.Key_Backspace and not self.textCursor().hasSelection():
            cursor = self.textCursor()
            before = self.document().characterAt(max(0, cursor.position()-1))
            after = self.document().characterAt(cursor.position())
            if cursor.position() and (before, after) in [('(', ')'), ('[', ']'), ('{', '}'), ('"', '"'), ("'", "'")]:
                cursor.beginEditBlock()
                cursor.deleteChar()
                cursor.deletePreviousChar()
                cursor.endEditBlock()
                return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            cursor = self.textCursor()
            before = cursor.block().text().encode('utf-16-le')[:cursor.positionInBlock()*2].decode('utf-16-le', 'ignore')
            indent = re.match(r'\s*', before).group()
            self.insertPlainText('\n' + indent + (' '*getattr(self,'indent_width',4) if before.rstrip().endswith(':') else ''))
            return
        super().keyPressEvent(event)
        typed = event.text()
        if typed == ',':
            from atelier.languages.auto_import import detect_import_context
            source = self.toPlainText()
            pos = len(source.encode('utf-16-le')[:self.textCursor().position() * 2].decode('utf-16-le'))
            if detect_import_context(source, pos) is not None:
                if getattr(self, 'auto_completion', True):
                    self.complete.emit()
            else:
                self.signature_requested.emit()
        elif typed == ' ' and getattr(self, 'auto_completion', True):
            from atelier.languages.auto_import import detect_import_context
            source = self.toPlainText()
            pos = len(source.encode('utf-16-le')[:self.textCursor().position() * 2].decode('utf-16-le'))
            if detect_import_context(source, pos) is not None:
                self.complete.emit()
        elif getattr(self, 'auto_completion', True) and (
            (typed and (typed.isalnum() or typed in '._'))
            or (key == Qt.Key.Key_Backspace and popup_was_visible)
        ):
            self.complete.emit()

    def selected_blocks(self):
        cursor = self.textCursor()
        first = self.document().findBlock(cursor.selectionStart())
        end = cursor.selectionEnd()
        last = self.document().findBlock(max(cursor.selectionStart(), end - 1))
        return first.blockNumber(), last.blockNumber()

    def indent_selection(self, remove=False):
        first, last = self.selected_blocks()
        cursor = self.textCursor()
        cursor.beginEditBlock()
        for line in range(last, first - 1, -1):
            block = self.document().findBlockByNumber(line)
            cursor.setPosition(block.position())
            if remove:
                count = min(getattr(self,'indent_width',4), len(block.text()) - len(block.text().lstrip(' ')))
                if block.text().startswith('\t'):
                    count = 1
                cursor.setPosition(block.position() + count, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            else:
                cursor.insertText(' '*getattr(self,'indent_width',4))
        cursor.endEditBlock()

    def toggle_comment(self):
        marker = {'javascript': '//', 'sql': '--'}.get(self.language, '#')
        first, last = self.selected_blocks()
        blocks = [self.document().findBlockByNumber(i) for i in range(first, last + 1)]
        uncomment = all(not b.text().strip() or b.text().lstrip().startswith(marker) for b in blocks)
        cursor = self.textCursor()
        cursor.beginEditBlock()
        for block in reversed(blocks):
            text = block.text()
            if not text.strip():
                continue
            indent = len(text) - len(text.lstrip())
            cursor.setPosition(block.position() + indent)
            if uncomment:
                count = len(marker) + 1 if text[indent:].startswith(marker + ' ') else len(marker)
                cursor.setPosition(cursor.position() + count, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
            else:
                cursor.insertText(marker + ' ')
        cursor.endEditBlock()

    def move_lines(self, delta):
        first, last = self.selected_blocks()
        count = self.blockCount()
        if (delta < 0 and first == 0) or (delta > 0 and last >= count - 1):
            return
        lines = self.toPlainText().split('\n')
        segment = lines[first:last + 1]
        if delta < 0:
            lines[first - 1:last + 1] = [*segment, lines[first - 1]]
            new_first, new_last = first - 1, last - 1
        else:
            lines[first:last + 2] = [lines[last + 1], *segment]
            new_first, new_last = first + 1, last + 1
        cursor = self.textCursor()
        had_selection = cursor.hasSelection()
        column = cursor.positionInBlock()
        cursor.beginEditBlock()
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText('\n'.join(lines))
        cursor.endEditBlock()
        start_block = self.document().findBlockByNumber(new_first)
        if had_selection:
            end_block = self.document().findBlockByNumber(new_last)
            cursor.setPosition(start_block.position())
            cursor.setPosition(end_block.position() + end_block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.setPosition(start_block.position() + min(column, max(0, start_block.length() - 1)))
        self.setTextCursor(cursor)

    def duplicate_lines(self):
        cursor = self.textCursor()
        if cursor.hasSelection():
            selected = cursor.selectedText().replace('\u2029', '\n')
            end = cursor.selectionEnd()
            cursor.beginEditBlock()
            cursor.setPosition(end)
            cursor.insertText(selected)
            cursor.endEditBlock()
            cursor.setPosition(end)
            cursor.setPosition(end + units(selected), QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)
            return
        first, last = self.selected_blocks()
        doc = self.document()
        lines = [doc.findBlockByNumber(i).text() for i in range(first, last + 1)]
        last_block = doc.findBlockByNumber(last)
        insert_pos = last_block.position() + last_block.length() - 1
        column = cursor.positionInBlock()
        cursor.beginEditBlock()
        cursor.setPosition(insert_pos)
        cursor.insertText('\n' + '\n'.join(lines))
        cursor.endEditBlock()
        target_block = doc.findBlockByNumber(last + 1)
        cursor.setPosition(target_block.position() + min(column, max(0, target_block.length() - 1)))
        self.setTextCursor(cursor)

    def delete_lines(self):
        first, last = self.selected_blocks()
        doc = self.document()
        start_block = doc.findBlockByNumber(first)
        end_block = doc.findBlockByNumber(last)
        cursor = self.textCursor()
        cursor.beginEditBlock()
        if last < self.blockCount() - 1:
            next_block = doc.findBlockByNumber(last + 1)
            cursor.setPosition(start_block.position())
            cursor.setPosition(next_block.position(), QTextCursor.MoveMode.KeepAnchor)
        elif first > 0:
            prev_block = doc.findBlockByNumber(first - 1)
            cursor.setPosition(prev_block.position() + prev_block.length() - 1)
            cursor.setPosition(end_block.position() + end_block.length() - 1, QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.select(QTextCursor.SelectionType.Document)
        cursor.removeSelectedText()
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def expand_selection(self):
        """Iteratively expand selection: word -> dotted/call expr -> brackets/quotes -> line -> block."""
        cursor = self.textCursor()
        text = self.toPlainText()
        if not text:
            return
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        total = len(text)

        def apply(new_start, new_end):
            if new_start <= start and new_end >= end and (new_start < start or new_end > end):
                c = self.textCursor()
                c.setPosition(new_start)
                c.setPosition(new_end, QTextCursor.MoveMode.KeepAnchor)
                self.setTextCursor(c)
                return True
            return False

        # 1. Word under cursor
        if start == end:
            l, r = start, end
            while l > 0 and (text[l - 1].isalnum() or text[l - 1] == '_'):
                l -= 1
            while r < total and (text[r].isalnum() or text[r] == '_'):
                r += 1
            if apply(l, r):
                return

        # 2. Dotted/attribute expression on same line (e.g. self.editor.textCursor)
        l, r = start, end
        while l > 0 and (text[l - 1].isalnum() or text[l - 1] in '_.'):
            l -= 1
        while r < total and (text[r].isalnum() or text[r] in '_.'):
            r += 1
        if apply(l, r):
            return

        # 3. Enclosing quotes or brackets
        pairs = {'(': ')', '[': ']', '{': '}'}
        closing_map = {')': '(', ']': '[', '}': '{'}
        stack = []
        enclosing = []
        for idx, ch in enumerate(text):
            if ch in pairs:
                stack.append((ch, idx))
            elif ch in closing_map and stack and stack[-1][0] == closing_map[ch]:
                _, open_idx = stack.pop()
                if open_idx <= start and idx + 1 >= end:
                    enclosing.append((open_idx, idx + 1))
        for open_idx, close_idx in sorted(enclosing, key=lambda span: span[1] - span[0]):
            if apply(open_idx + 1, close_idx - 1):
                return
            if apply(open_idx, close_idx):
                return

        # 4. Current line (trimmed, then full line)
        block = self.document().findBlock(start)
        end_block = self.document().findBlock(max(start, end - 1))
        line_start = block.position()
        line_end = end_block.position() + max(0, end_block.length() - 1)
        trimmed_start = line_start + (len(block.text()) - len(block.text().lstrip()))
        if block == end_block and apply(trimmed_start, line_end):
            return
        if apply(line_start, line_end):
            return

        # 5. Enclosing indented block (CodeStructure region)
        if hasattr(self, 'structure'):
            cur_line = block.blockNumber()
            regions = sorted(
                ((s, e) for s, e in self.structure.regions.items() if s <= cur_line <= e),
                key=lambda span: span[1] - span[0],
            )
            for s_line, e_line in regions:
                sb = self.document().findBlockByNumber(s_line)
                eb = self.document().findBlockByNumber(e_line)
                if sb.isValid() and eb.isValid():
                    if apply(sb.position(), eb.position() + max(0, eb.length() - 1)):
                        return

        # 6. Entire document
        apply(0, total)

    def accept_completion(self, item):
        self.popup.hide()
        if not item:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if '_html' in data:
            self.snippet_session.insert(*data['_html'])
            return
        if data.get('_snippet'):
            self.snippet_session.expand(data['_snippet'])
            return
        cursor = self.textCursor()
        edit = data.get('textEdit')
        if edit:
            region = edit.get('range', edit.get('replace'))
            cursor.setPosition(self.offset(region['start']))
            cursor.setPosition(self.offset(region['end']), QTextCursor.MoveMode.KeepAnchor)
            value = edit['newText']
        else:
            prefix = re.search(r'\w*$', cursor.block().text().encode('utf-16-le')[:cursor.positionInBlock()*2].decode('utf-16-le', 'ignore')).group()
            cursor.setPosition(cursor.position() - units(prefix), QTextCursor.MoveMode.KeepAnchor)
            value = data.get('insertText') or data['label']
        # LSP kinds: Method=2, Function=3, Constructor=4, Class=7.
        callable_item = data.get('kind') in (2, 3, 4, 7)
        suffix = self.toPlainText().encode('utf-16-le')[cursor.selectionEnd()*2:].decode('utf-16-le', 'ignore')
        line_prefix = cursor.block().text().encode('utf-16-le')[:(cursor.selectionStart()-cursor.block().position())*2].decode('utf-16-le', 'ignore')
        import_context = bool(re.match(r'^\s*(?:from\s+\S*|import\s+|from\s+\S+\s+import\s+)', line_prefix))
        if not import_context and self.language == 'python':
            from atelier.languages.auto_import import detect_import_context
            src_now = self.toPlainText()
            cpos = len(src_now.encode('utf-16-le')[:cursor.selectionStart() * 2].decode('utf-16-le'))
            import_context = detect_import_context(src_now, cpos) is not None
        type_context = False
        if self.language == 'python' and callable_item:
            from atelier.languages.completion import is_type_context
            source = self.toPlainText()
            start = len(source.encode('utf-16-le')[:cursor.selectionStart() * 2].decode('utf-16-le'))
            end = len(source.encode('utf-16-le')[:cursor.selectionEnd() * 2].decode('utf-16-le'))
            type_context = is_type_context(source, start, end)
        reference_context = bool(import_context or type_context)
        if callable_item and value.endswith('()') and (suffix.lstrip().startswith('(') or reference_context):
            value = value[:-2]
        add_call = callable_item and '(' not in value and not suffix.lstrip().startswith('(') and not reference_context
        if add_call:
            value += '()'
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        extra = []
        for addition in data.get('additionalTextEdits') or ():
            region = addition['range']
            left, right = self.offset(region['start']), self.offset(region['end'])
            if right <= start or left >= end:
                extra.append((left, right, addition['newText']))
        cursor.beginEditBlock()
        cursor.insertText(value)
        if add_call or (callable_item and value.endswith('()')):
            cursor.movePosition(QTextCursor.MoveOperation.PreviousCharacter)
        elif callable_item and not reference_context and suffix.startswith('('):
            cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
        cursor.setKeepPositionOnInsert(True)
        offset = units(value) - (end - start)
        for left, right, text in sorted(extra, reverse=True):
            if right > start and left >= end:
                left, right = left + offset, right + offset
            additional = QTextCursor(self.document())
            additional.setPosition(left)
            additional.setPosition(right, QTextCursor.MoveMode.KeepAnchor)
            additional.insertText(text)
        cursor.endEditBlock()
        cursor.setKeepPositionOnInsert(False)
        self.setTextCursor(cursor)
        if callable_item and not reference_context:
            self.signature_requested.emit()

    def offset(self, position):
        block = self.document().findBlockByNumber(position['line'])
        if not block.isValid():
            return self.document().characterCount() - 1
        return block.position() + min(position['character'], units(block.text()))
