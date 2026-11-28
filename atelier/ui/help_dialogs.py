"""Help menu dialogs: About Atelier, searchable Keyboard Shortcuts, and Tool Status."""
import shutil
import subprocess
import sys
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QPixmap
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)
from atelier.runtime.paths import asset_path, find_tool_binary
from atelier.version import APP_STAGE, APP_VERSION


def _probe_version(binary, args=('--version',)):
    if not binary:
        return 'Kurulu değil'
    try:
        proc = subprocess.run(
            [binary, *args], capture_output=True, text=True, encoding='utf-8',
            errors='replace', timeout=3,
        )
        out = (proc.stdout or proc.stderr or '').strip().splitlines()
        return out[0] if out else f'Hazır ({binary})'
    except (OSError, subprocess.SubprocessError):
        return 'Çalıştırılamadı'


class AboutDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Atelier Hakkında')
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(14)
        logo = asset_path('atelier-logo.png')
        if logo.exists():
            pic = QLabel()
            pix = QPixmap(str(logo)).scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            pic.setPixmap(pix)
            header.addWidget(pic)
        info = QVBoxLayout()
        info.setSpacing(3)
        title = QLabel('Atelier · Python Studio')
        tf = QFont('Segoe UI', 14)
        tf.setBold(True)
        title.setFont(tf)
        ver = QLabel(f'Sürüm {APP_VERSION} ({APP_STAGE})')
        ver.setObjectName('badge')
        subtitle = QLabel('Hızlı, sade, yerel Python geliştirme editörü')
        info.addWidget(title)
        info.addWidget(ver, 0, Qt.AlignmentFlag.AlignLeft)
        info.addWidget(subtitle)
        header.addLayout(info, 1)
        layout.addLayout(header)

        details = QGridLayout()
        details.setHorizontalSpacing(14)
        details.setVerticalSpacing(6)
        bold_font = QFont('Segoe UI', 9)
        bold_font.setBold(True)
        for row, (key, val) in enumerate([
            ('Arayüz', 'PySide6 (Qt 6) · Sıfır bağımlılıklı SVG ikonlar'),
            ('Dil Sunucusu', 'Astral ty server (LSP 3.17 · tamamlama, tip, inlay hints)'),
            ('Biçim / Lint', 'Ruff (format + import sıralama + canlı denetim)'),
            ('Renklendirme', 'Yerleşik hızlı Python QSyntaxHighlighter'),
            ('Çalışma Ortamı', f'Python {sys.version.split()[0]}'),
        ]):
            k_lbl = QLabel(key + ':')
            k_lbl.setFont(bold_font)
            v_lbl = QLabel(val)
            v_lbl.setWordWrap(True)
            details.addWidget(k_lbl, row, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            details.addWidget(v_lbl, row, 1, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        details.setColumnStretch(1, 1)
        layout.addLayout(details)

        note = QLabel(
            'Bu sürüm 1.0 test (beta) sürümüdür. Geri bildirim ve hata bildirimlerini '
            'proje deposu üzerinden paylaşabilirsiniz.'
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        footer = QHBoxLayout()
        repo_btn = QPushButton('GitHub Deposunu Aç')
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl('https://github.com/mthnzbk/atelier')))
        footer.addWidget(repo_btn)
        footer.addStretch(1)
        close_btn = QPushButton('Kapat')
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        layout.addLayout(footer)


class ShortcutsDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Klavye Kısayolları')
        self.resize(620, 480)
        layout = QVBoxLayout(self)

        self.search = QLineEdit(placeholderText='İşlem veya kısayol ara…')
        layout.addWidget(self.search)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['İşlem', 'Kısayol'])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setColumnWidth(0, 380)
        layout.addWidget(self.tree, 1)

        extras = [
            ('Tanıma git (fare ile)', 'Ctrl+Tık'),
            ('Çoklu imleç ekle (fare ile)', 'Alt+Tık'),
            ('Editör yazı boyutunu büyüt / küçült', 'Ctrl+Tekerlek'),
            ('Sekmeyi kapat (fare ile)', 'Orta Tık'),
        ]
        self._rows = []
        for act in window.actions.values():
            sc = act.shortcut().toString()
            if sc:
                self._rows.append((act.text().replace('&', ''), sc))
        self._rows.extend(extras)
        self.search.textChanged.connect(self._populate)
        self._populate('')

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        layout.addWidget(buttons)

    def _populate(self, query):
        self.tree.clear()
        needle = query.casefold().strip()
        for label, shortcut in self._rows:
            if not needle or needle in label.casefold() or needle in shortcut.casefold():
                QTreeWidgetItem(self.tree, [label, shortcut])


class ToolStatusDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('Araç ve Ortam Durumu')
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)

        form = QFormLayout()
        ty_bin = find_tool_binary('ty', window.interpreter)
        ruff_bin = find_tool_binary('ruff', window.interpreter)
        git_bin = window.git_executable or shutil.which('git') or ''

        for title, binary, args in [
            ('Proje Python’u', window.interpreter, ('--version',)),
            ('ty (LSP)', ty_bin, ('--version',)),
            ('Ruff (Format/Lint)', ruff_bin, ('--version',)),
            ('Git', git_bin, ('--version',)),
        ]:
            status = _probe_version(binary, args)
            lbl = QLabel(f'{status}\n{binary}' if binary else f'{status}')
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl.setWordWrap(True)
            form.addRow(title + ':', lbl)

        lsp_state = 'Hazır (ty server)' if (window.lsp and window.lsp.initialized) else window.lsp_label.text().lstrip('● ')
        form.addRow('LSP Bağlantısı:', QLabel(lsp_state))
        layout.addLayout(form)

        if not ruff_bin:
            hint = QLabel('İpucu: Canlı Ruff lint ve hızlı biçimlendirme için terminalde "pip install ruff" çalıştırın.')
            hint.setWordWrap(True)
            layout.addWidget(hint)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.accept)
        layout.addWidget(buttons)
