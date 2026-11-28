"""Independent terminal sessions grouped by project."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QLabel, QStackedWidget, QTabWidget, QToolButton
from atelier.i18n import tr


class TerminalTabWidget(QTabWidget):
    """QTabWidget that places a prominent '+' button right next to the last tab."""

    def __init__(self, on_add, parent=None):
        super().__init__(parent)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.plus_button = QToolButton(self)
        self.plus_button.setText('+')
        self.plus_button.setToolTip(tr('Yeni terminal sekmesi'))
        self.plus_button.setAccessibleName(tr('Yeni terminal sekmesi'))
        self.plus_button.setProperty('accentButton', True)
        self.plus_button.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_font = QFont('Segoe UI', 11)
        btn_font.setBold(True)
        self.plus_button.setFont(btn_font)
        self.plus_button.setFixedSize(26, 24)
        self.plus_button.clicked.connect(lambda checked=False: on_add())
        self.tabBar().tabMoved.connect(lambda *_: self._reposition_plus())

    def _reposition_plus(self):
        bar = self.tabBar()
        count = bar.count()
        if count > 0:
            last = bar.tabRect(count - 1)
            x = min(self.width() - self.plus_button.width() - 4, bar.x() + last.right() + 6)
            y = bar.y() + max(1, (last.height() - self.plus_button.height()) // 2)
        else:
            x, y = 6, 3
        self.plus_button.move(x, y)
        self.plus_button.raise_()
        self.plus_button.show()

    def tabInserted(self, index):
        super().tabInserted(index)
        QTimer.singleShot(0, self, self._reposition_plus)

    def tabRemoved(self, index):
        super().tabRemoved(index)
        QTimer.singleShot(0, self, self._reposition_plus)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition_plus()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self, self._reposition_plus)


class TerminalTabs(QStackedWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.pages = {}
        self.restricted = QLabel(tr('Terminali kullanmak için projeye güven verin.'))
        self.restricted.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.restricted)

    @property
    def active(self):
        if self.window.project_trusted and (tabs := self.pages.get(self.window.root)):
            return tabs.currentWidget()
        return None

    def show_project(self):
        if not self.window.project_trusted:
            self.setCurrentWidget(self.restricted)
            return
        root = self.window.root
        tabs = self.pages.get(root)
        if tabs is None:
            tabs = TerminalTabWidget(self.new_session, self)
            tabs.tabCloseRequested.connect(lambda index: self.close_session(tabs, index))
            self.pages[root] = tabs
            self.addWidget(tabs)
            self.setCurrentWidget(tabs)
            self.new_session(focus=False, defer_start=True)
        else:
            self.setCurrentWidget(tabs)

    def new_session(self, *, focus=True, defer_start=False):
        if not self.window.project_trusted:
            return
        root = self.window.root
        if root not in self.pages:
            self.show_project()
            return self.active
        from atelier.terminal.panel import TerminalPanel
        tabs = self.pages[root]
        session = TerminalPanel(lambda: root, lambda: self.window.interpreter)
        session.view.navigate.connect(self.window.goto_test)
        existing = {tabs.tabText(index) for index in range(tabs.count())}
        number = 1
        while f'Terminal {number}' in existing:
            number += 1
        tabs.addTab(session, f'Terminal {number}')
        tabs.setCurrentWidget(session)
        if defer_start:
            session._pending_start = True
            QTimer.singleShot(0, session, lambda: session.start() if session._pending_start else None)
        else:
            session.start()
        if focus:
            session.view.setFocus()
        return session

    def close_session(self, tabs, index, *, confirm=True):
        from PySide6.QtWidgets import QMessageBox
        session = tabs.widget(index)
        if session is None:
            return
        if confirm and session.ready and not session.prompt_idle:
            answer = QMessageBox.question(self, tr('Terminali kapat'),
                                          tr('Bu terminal oturumu kapatılsın mı?'),
                                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                          QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                return
        session.shutdown()
        tabs.removeTab(index)
        session.deleteLater()

    def discard_project(self, root):
        tabs = self.pages.pop(root, None)
        if tabs is not None:
            while tabs.count():
                self.close_session(tabs, 0, confirm=False)
            self.removeWidget(tabs)
            tabs.deleteLater()

    def refresh_idle_environment(self):
        if tabs := self.pages.get(self.window.root):
            for index in range(tabs.count()):
                tabs.widget(index).refresh_idle_environment()

    def shutdown(self):
        for root in list(self.pages):
            self.discard_project(root)
