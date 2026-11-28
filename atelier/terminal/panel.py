"""Interactive embedded VT terminal with ANSI colors and clickable paths."""
import json
import re
from pathlib import Path
from atelier.runtime.paths import worker_command
from atelier.ui.icons import for_text
from atelier.i18n import tr
from PySide6.QtCore import Qt, QProcess, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget


ANSI_DARK = {
    'black': '#475569', 'red': '#f87171', 'green': '#34d399', 'brown': '#fbbf24',
    'blue': '#60a5fa', 'magenta': '#c084fc', 'cyan': '#22d3ee', 'white': '#e2e8f0',
    'brightblack': '#64748b', 'brightred': '#fca5a5', 'brightgreen': '#6ee7b7',
    'brightyellow': '#fde047', 'brightblue': '#93c5fd', 'brightmagenta': '#d8b4fe',
    'brightcyan': '#67e8f9', 'brightwhite': '#f8fafc', 'yellow': '#fbbf24',
}
ANSI_LIGHT = {
    'black': '#1e293b', 'red': '#dc2626', 'green': '#059669', 'brown': '#b45309',
    'blue': '#2563eb', 'magenta': '#9333ea', 'cyan': '#0891b2', 'white': '#475569',
    'brightblack': '#64748b', 'brightred': '#ef4444', 'brightgreen': '#10b981',
    'brightyellow': '#ca8a04', 'brightblue': '#3b82f6', 'brightmagenta': '#a855f7',
    'brightcyan': '#06b6d4', 'brightwhite': '#334155', 'yellow': '#b45309',
}
TRACEBACK_RE = re.compile(r'File "([^"]+)", line (\d+)')
DIAGNOSTIC_RE = re.compile(r'([A-Za-z0-9_./\\-]+\.(?:pyw?|html?|css|[mc]?js|json|ya?ml|toml)):(\d+)')


def resolve_ansi_color(name, light=False):
    if not name or name == 'default':
        return None
    table = ANSI_LIGHT if light else ANSI_DARK
    if name in table:
        return QColor(table[name])
    if len(name) == 6 and all(ch in '0123456789abcdefABCDEF' for ch in name):
        return QColor('#' + name)
    return None


def resize_screen_preserving_top(screen, rows, columns):
    """Resize a pyte HistoryScreen without deleting visible top lines when shrinking empty space."""
    if rows == screen.lines and columns == screen.columns:
        return
    if rows >= screen.lines:
        screen.resize(lines=rows, columns=columns)
        return
    last_content = screen.cursor.y
    for y, row in screen.buffer.items():
        if y > last_content and any(ch.data != ' ' for ch in row.values()):
            last_content = y
    drop = max(0, last_content - (rows - 1))
    if drop > 0:
        for y in range(drop):
            screen.history.top.append(screen.buffer.get(y, {}))
        shifted = {y - drop: row for y, row in screen.buffer.items() if y >= drop}
        screen.buffer.clear()
        screen.buffer.update(shifted)
        screen.cursor.y = max(0, screen.cursor.y - drop)
    for y in [y for y in screen.buffer if y >= rows]:
        screen.buffer.pop(y, None)
    if columns < screen.columns:
        for row in screen.buffer.values():
            for x in range(columns, screen.columns):
                row.pop(x, None)
    screen.lines = rows
    screen.columns = columns
    screen.cursor.x = min(screen.cursor.x, max(0, columns - 1))
    screen.cursor.y = min(screen.cursor.y, max(0, rows - 1))
    screen.set_margins()
    screen.dirty.update(range(rows))


class TerminalView(QPlainTextEdit):
    input = Signal(str)
    resized = Signal()
    navigate = Signal(str, int)

    def __init__(self, root_provider=None):
        super().__init__()
        self.root_provider = root_provider
        self.terminal_cursor = None
        self.setReadOnly(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setStyleSheet('QPlainTextEdit {font-family:Consolas; font-size:11pt;}')

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and not self.textCursor().hasSelection() and self.root_provider:
            line_text = self.cursorForPosition(event.position().toPoint()).block().text()
            match = TRACEBACK_RE.search(line_text) or DIAGNOSTIC_RE.search(line_text)
            if match:
                raw_path = Path(match[1])
                if not str(raw_path).startswith('<'):
                    root = self.root_provider()
                    full = (Path(root) / raw_path).resolve() if (root and not raw_path.is_absolute()) else raw_path
                    if full.is_file():
                        self.navigate.emit(str(full), max(0, int(match[2]) - 1))

    def set_terminal_cursor(self, cursor):
        self.terminal_cursor = QTextCursor(cursor) if cursor is not None else None
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.terminal_cursor is None or not self.hasFocus():
            return
        rect = self.cursorRect(self.terminal_cursor)
        if self.viewport().rect().intersects(rect):
            with QPainter(self.viewport()) as painter:
                painter.fillRect(rect.x(), rect.y(), 2, rect.height(), self.palette().text())

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.viewport().update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.viewport().update()

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Paste) or (event.key() == Qt.Key.Key_V and event.modifiers(
        ) & Qt.KeyboardModifier.ControlModifier and event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.input.emit(QApplication.clipboard().text())
            return
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        alt = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if ctrl and alt and event.text() and event.text().isprintable():
            self.input.emit(event.text())
            return
        if ctrl and event.key() == Qt.Key.Key_C:
            if self.textCursor().hasSelection() or shift:
                self.copy()
            else:
                self.input.emit('\x03')
            return
        if ctrl and not alt and Qt.Key.Key_A <= event.key() <= Qt.Key.Key_Z:
            self.input.emit(chr(event.key() - Qt.Key.Key_A + 1))
            return
        mapping = {Qt.Key.Key_Return: '\r', Qt.Key.Key_Enter: '\r', Qt.Key.Key_Backspace: '\x7f',
                   Qt.Key.Key_Tab: '\t', Qt.Key.Key_Escape: '\x1b', Qt.Key.Key_Up: '\x1b[A', Qt.Key.Key_Down: '\x1b[B',
                   Qt.Key.Key_Right: '\x1b[C', Qt.Key.Key_Left: '\x1b[D', Qt.Key.Key_Home: '\x1b[H', Qt.Key.Key_End: '\x1b[F',
                   Qt.Key.Key_Delete: '\x1b[3~', Qt.Key.Key_PageUp: '\x1b[5~', Qt.Key.Key_PageDown: '\x1b[6~'}
        text = mapping.get(event.key(), event.text())
        if text:
            self.input.emit(('\x1b' if alt and not ctrl else '') + text)

    def insertFromMimeData(self, source):
        self.input.emit(source.text())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resized.emit()


class TerminalPanel(QWidget):
    received = Signal(str)

    def __init__(self, root_provider, interpreter_provider):
        super().__init__()
        self.root_provider = root_provider
        self.interpreter_provider = interpreter_provider
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.readyReadStandardError.connect(self.error_output)
        self.process.errorOccurred.connect(lambda _: self.label.setText(self.process.errorString()))
        self.process.finished.connect(self.process_finished)
        self.buffer = bytearray()
        self.ready = False
        self.prompt_idle = False
        self.expect_prompt = True
        self.input_id = 0
        self.root = None
        self.interpreter = ''
        self.terminal_size = None
        self.render_count = 0
        self._pending_start = False
        self._screen = None
        self._stream = None
        self.resize_timer = QTimer(self, interval=100, singleShot=True)
        self.resize_timer.timeout.connect(self.apply_resize)
        self.render_timer = QTimer(self, interval=25, singleShot=True)
        self.render_timer.timeout.connect(self.render)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        self.label = QLabel(tr('Kalıcı proje terminali · komutlar ve etkileşimli Python'))
        toolbar.addWidget(self.label, 1)
        for text, callback in [('Yeniden başlat', self.restart), ('Ctrl+C', lambda: self.send_input('\x03')),
                               ('Temizle', self.clear), ('Durdur', self.shutdown)]:
            button = QPushButton(tr(text))
            button.setIcon(for_text(text))
            button.setProperty('materialButton', True)
            button.setProperty('materialIconKey', text)
            button.clicked.connect(lambda checked=False, fn=callback: fn())
            toolbar.addWidget(button)
        layout.addLayout(toolbar)
        self.view = TerminalView(self.root_provider)
        self.view.input.connect(self.send_input)
        self.view.resized.connect(self.resize_terminal)
        layout.addWidget(self.view)

    def _ensure_screen(self, rows=14, columns=110):
        if self._screen is None:
            import pyte
            self._screen = pyte.HistoryScreen(columns, rows, history=3000)
            self._stream = pyte.Stream(self._screen)
        return self._screen

    @property
    def screen(self):
        return self._ensure_screen()

    @property
    def stream(self):
        self._ensure_screen()
        return self._stream

    def _measure_viewport(self):
        vp = self.view.viewport()
        if not self.view.isVisible() or vp.width() < 80 or vp.height() < 40:
            return None
        columns = max(20, int(vp.width() / max(1, self.view.fontMetrics().horizontalAdvance('M'))))
        rows = max(5, int(vp.height() / max(1, self.view.fontMetrics().height())))
        return rows, columns

    def showEvent(self, event):
        super().showEvent(event)
        if self._pending_start:
            self.start()
        elif self.ready:
            self.resize_terminal()
            self.render_timer.start()

    def start(self):
        self._pending_start = False
        if self.process.state() != QProcess.ProcessState.NotRunning:
            return
        measured = self._measure_viewport()
        rows, columns = measured if measured else (14, 110)
        self._ensure_screen(rows, columns)
        self.clear()
        resize_screen_preserving_top(self.screen, rows, columns)
        self.ready = False
        self.prompt_idle = False
        self.expect_prompt = True
        self.input_id = 0
        self.buffer.clear()
        self.terminal_size = (rows, columns) if measured else None
        self.root = self.root_provider()
        self.interpreter = self.interpreter_provider()
        self.label.setText('Terminal · ' + str(self.root))
        program, arguments = worker_command('terminal', str(self.root), self.interpreter, str(rows), str(columns))
        self.process.start(program, arguments)

    def refresh_idle_environment(self):
        if (self.ready and self.prompt_idle and self.root == self.root_provider()
                and self.interpreter != self.interpreter_provider()):
            self.shutdown()
            self.start()

    def restart(self):
        self.shutdown()
        self.start()
        self.view.setFocus()

    def send(self, message):
        if self.process.state() == QProcess.ProcessState.Running:
            self.process.write((json.dumps(message) + '\n').encode('utf-8'))

    def send_input(self, text):
        if self.ready:
            self.prompt_idle = False
            self.expect_prompt = text.endswith(('\r', '\n', '\x03'))
            self.input_id += 1
            self.send({'input': text, 'id': self.input_id})

    def read(self):
        self.buffer.extend(bytes(self.process.readAllStandardOutput()))
        while b'\n' in self.buffer:
            line, _, rest = self.buffer.partition(b'\n')
            self.buffer = bytearray(rest)
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get('ready'):
                self.ready = True
                if self._measure_viewport():
                    self.resize_terminal()
            if self.expect_prompt and message.get('prompt') == self.input_id:
                self.prompt_idle = True
            if message.get('data'):
                text = message['data']
                self.stream.feed(text)
                self.received.emit(text)
                self.render_timer.start()
            if message.get('exited'):
                self.shutdown()
            if message.get('error'):
                self.label.setText('Terminal hatası: ' + message['error'])
                self.view.setPlainText(message['error'] +
                                       '\nBağımlılıkları requirements.txt ile güncelleyin.')

    def error_output(self):
        text = bytes(self.process.readAllStandardError()).decode('utf-8', 'replace')
        if text:
            self.label.setText(text[-250:])

    def process_finished(self, *_):
        self.ready = False
        self.view.set_terminal_cursor(None)
        self.label.setText('Terminal kapandı · Oturumu yeniden başlatabilirsiniz')

    def resize_terminal(self):
        self.resize_timer.start()

    def apply_resize(self):
        measured = self._measure_viewport()
        if not measured:
            return
        rows, columns = measured
        if (rows, columns) == self.terminal_size:
            return
        self.terminal_size = (rows, columns)
        if self._screen is not None:
            resize_screen_preserving_top(self._screen, rows, columns)
        self.send({'resize': [rows, columns]})
        if self._screen is not None:
            self.render_timer.start()

    def render(self):
        if self._screen is None:
            return
        history = [''.join(line[x].data if x in line else ' ' for x in range(self.screen.columns)).rstrip()
                   for line in self.screen.history.top]
        display = self.screen.display
        last_line = self.screen.cursor.y
        for idx in range(len(display) - 1, last_line, -1):
            if display[idx].strip():
                last_line = idx
                break
        visible_display = [line.rstrip() for line in display[:last_line + 1]]
        text = '\n'.join(history + visible_display)
        scrollbar = self.view.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 1
        scroll = scrollbar.value()
        selection = self.view.textCursor()
        selected = selection.hasSelection()
        anchor, position = selection.anchor(), selection.position()
        if text != self.view.toPlainText():
            self.render_count += 1
            self.view.setPlainText(text)
            self._apply_ansi_colors(len(history), len(visible_display))
        block = self.view.document().findBlockByNumber(len(history) + self.screen.cursor.y)
        cursor = QTextCursor(block) if block.isValid() else self.view.textCursor()
        if block.isValid():
            row = self.screen.buffer[self.screen.cursor.y]
            prefix = ''.join(row[x].data if x in row else ' ' for x in range(self.screen.cursor.x))
            offset = len(prefix.encode('utf-16-le')) // 2
            cursor.setPosition(block.position() + max(0, min(offset, block.length() - 1)))
        self.view.set_terminal_cursor(
            cursor if block.isValid() and self.ready and not self.screen.cursor.hidden else None)
        if selected:
            maximum = self.view.document().characterCount() - 1
            cursor.setPosition(min(anchor, maximum))
            cursor.setPosition(min(position, maximum), QTextCursor.MoveMode.KeepAnchor)
        self.view.setTextCursor(cursor)
        if at_bottom and not selected:
            self.view.ensureCursorVisible()
        else:
            scrollbar.setValue(scroll)

    def _apply_ansi_colors(self, history_lines, visible_rows=None):
        light = self.view.palette().base().color().lightness() >= 128
        selections = []
        doc = self.view.document()
        row_count = self.screen.lines if visible_rows is None else min(self.screen.lines, visible_rows)
        for row_idx in range(row_count):
            row = self.screen.buffer.get(row_idx)
            if not row:
                continue
            block = doc.findBlockByNumber(history_lines + row_idx)
            if not block.isValid():
                continue
            col = 0
            text_len = block.length() - 1
            while col < self.screen.columns and col < text_len:
                ch = row.get(col)
                fg = ch.fg if ch else 'default'
                bold = bool(ch.bold) if ch else False
                color = resolve_ansi_color(fg, light=light)
                if color is None and not bold:
                    col += 1
                    continue
                start = col
                while col < self.screen.columns and col < text_len:
                    nxt = row.get(col)
                    if (nxt.fg if nxt else 'default') != fg or (bool(nxt.bold) if nxt else False) != bold:
                        break
                    col += 1
                sel = QTextEdit.ExtraSelection()
                sel.cursor = QTextCursor(block)
                sel.cursor.setPosition(block.position() + start)
                sel.cursor.setPosition(block.position() + min(col, text_len), QTextCursor.MoveMode.KeepAnchor)
                fmt = QTextCharFormat()
                if color is not None:
                    fmt.setForeground(color)
                if bold:
                    fmt.setFontWeight(700)
                sel.format = fmt
                selections.append(sel)
        self.view.setExtraSelections(selections)

    def clear(self):
        if self._screen is not None:
            self._screen.reset()
        self.view.clear()
        self.view.set_terminal_cursor(None)
        if self.ready:
            self.render_timer.start()

    def shutdown(self):
        self._pending_start = False
        self.render_timer.stop()
        self.resize_timer.stop()
        self.ready = False
        self.view.set_terminal_cursor(None)
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.send({'close': True})
            if not self.process.waitForFinished(900):
                self.process.kill()
                self.process.waitForFinished(500)
