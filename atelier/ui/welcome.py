"""PyCharm/VS Code-style Welcome start view for Atelier."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout, QWidget,
)
from atelier.runtime.paths import asset_path
from atelier.ui.icons import icon
from atelier.version import APP_STAGE, APP_VERSION
from atelier.i18n import tr


class WelcomeView(QWidget):
    """Quick-start view with New Project, Open Folder, Recent Projects, and shortcut tips."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(32, 24, 32, 24)
        outer.addStretch(1)

        card = QFrame()
        card.setMaximumWidth(1080)
        card.setMinimumWidth(720)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(26, 24, 26, 24)
        card_layout.setSpacing(20)

        # Header
        header = QHBoxLayout()
        header.setSpacing(14)
        logo = asset_path('atelier-logo.png')
        if logo.exists():
            pic = QLabel()
            pix = QPixmap(str(logo)).scaled(46, 46, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            pic.setPixmap(pix)
            header.addWidget(pic)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel(f'Atelier · Python Studio  {APP_VERSION}')
        title_font = QFont('Segoe UI', 16)
        title_font.setBold(True)
        title.setFont(title_font)
        subtitle = QLabel(f'{tr(APP_STAGE)} · {tr("Hızlı, sade, ty + Ruff destekli Python geliştirme ortamı")}')
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        back_btn = QPushButton(tr('Editöre dön'))
        back_btn.setProperty('compactButton', True)
        back_btn.clicked.connect(window.hide_welcome)
        header.addWidget(back_btn)
        card_layout.addLayout(header)

        # Two columns: Actions (4) + Wide Recent Projects (6)
        columns = QHBoxLayout()
        columns.setSpacing(26)

        left = QVBoxLayout()
        left.setSpacing(8)
        left_title = QLabel(tr('Başlangıç'))
        lt_font = QFont('Segoe UI', 10)
        lt_font.setBold(True)
        left_title.setFont(lt_font)
        left.addWidget(left_title)

        self.action_buttons = []
        for key, label, accent, cb in [
            ('new_project', 'Yeni Proje Oluştur… (Pure Python / FastAPI / PySide6)', True, window.show_new_project_wizard),
            ('project', 'Proje Klasörü Aç…', False, window.choose_project),
            ('new', 'Yeni Python Dosyası', False, window.new),
            ('open', 'Dosya Aç…', False, window.open),
        ]:
            btn = QPushButton(tr(label))
            btn.setIcon(icon(key, window.theme_icon_color()))
            btn.setMinimumHeight(34)
            btn.setStyleSheet('text-align: left; padding: 6px 12px;')
            if accent:
                btn.setProperty('accentButton', True)
            btn.clicked.connect(lambda checked=False, fn=cb: fn())
            left.addWidget(btn)
            self.action_buttons.append((key, btn))

        left.addSpacing(10)
        tips_title = QLabel(tr('Temel Kısayollar'))
        tips_title.setFont(lt_font)
        left.addWidget(tips_title)
        tips = QGridLayout()
        tips.setHorizontalSpacing(14)
        tips.setVerticalSpacing(5)
        for row, (shortcut, desc) in enumerate([
            ('Ctrl+Space', 'Kod tamamlama & docstring'),
            (tr('Ctrl+Tık') + ' / F12', 'Tanıma git'),
            ('Ctrl+P', 'Hızlı dosya aç'),
            ('Ctrl+Shift+P', 'Komut paleti'),
            ('F5 / Ctrl+F5', 'Çalıştır / Debug'),
            (tr('Ctrl+Tekerlek'), 'Yazı boyutu büyüt / küçült'),
        ]):
            badge = QLabel(shortcut)
            badge.setObjectName('badge')
            badge.setFont(QFont('Consolas', 8))
            tips.addWidget(badge, row, 0)
            tips.addWidget(QLabel(tr(desc)), row, 1)
        left.addLayout(tips)
        left.addStretch(1)
        columns.addLayout(left, 4)

        right = QVBoxLayout()
        right.setSpacing(8)
        right_title = QLabel(tr('Son Projeler'))
        right_title.setFont(lt_font)
        right.addWidget(right_title)
        self.recent_list = QListWidget()
        self.recent_list.setMinimumWidth(420)
        self.recent_list.setMinimumHeight(290)
        self.recent_list.setSpacing(3)
        self.recent_list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.recent_list.itemActivated.connect(self._open_recent)
        self.recent_list.itemClicked.connect(self._open_recent)
        right.addWidget(self.recent_list, 1)
        columns.addLayout(right, 6)

        card_layout.addLayout(columns)

        row_wrap = QHBoxLayout()
        row_wrap.addStretch(1)
        row_wrap.addWidget(card, 10)
        row_wrap.addStretch(1)
        outer.addLayout(row_wrap)
        outer.addStretch(2)

    def refresh(self):
        color = self.window.theme_icon_color()
        for key, btn in self.action_buttons:
            btn.setIcon(icon(key, '#ffffff' if btn.property('accentButton') else color))
        self.recent_list.clear()
        entries = self.window.recent_projects.entries()
        for entry in entries[:15]:
            path = Path(entry['path'])
            if not path.is_dir():
                continue
            star = '★ ' if entry.get('pinned') else ''
            item = QListWidgetItem(f'{star}{path.name or path}\n{path}')
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.recent_list.addItem(item)
        if self.recent_list.count() == 0:
            empty = QListWidgetItem(tr('Henüz açılmış proje yok'))
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.recent_list.addItem(empty)

    def _open_recent(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.window.hide_welcome()
            self.window.open_recent_project(path)
