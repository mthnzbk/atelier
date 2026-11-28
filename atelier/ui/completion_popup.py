"""Rich LSP completion popup with kind badges, signature details, and side documentation card."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QApplication, QFrame, QLabel, QListWidget, QStyle, QStyledItemDelegate, QVBoxLayout,
)
from atelier.i18n import tr


# LSP CompletionItemKind -> (short badge glyph, dark-theme color, light-theme color, Turkish label)
KIND_BADGES = {
    1: ('T', '#9aaac2', '#64748b', 'Metin'),
    2: ('m', '#c792ea', '#7c3aed', 'Metot'),
    3: ('f', '#7aa2f7', '#2563eb', 'Fonksiyon'),
    4: ('C', '#ffcb6b', '#b45309', 'Yapıcı'),
    5: ('a', '#7dcfff', '#0369a1', 'Alan'),
    6: ('v', '#7dcfff', '#0284c7', 'Değişken'),
    7: ('C', '#ffcb6b', '#b45309', 'Sınıf'),
    8: ('I', '#7dcfff', '#0369a1', 'Arayüz'),
    9: ('M', '#9ece6a', '#15803d', 'Modül'),
    10: ('p', '#7dcfff', '#0369a1', 'Özellik'),
    12: ('#', '#ff9e64', '#c2410c', 'Değer'),
    13: ('E', '#ffcb6b', '#b45309', 'Enum'),
    14: ('K', '#c792ea', '#7c3aed', 'Anahtar'),
    15: ('S', '#34d399', '#059669', 'Şablon'),
    21: ('c', '#ff9e64', '#c2410c', 'Sabit'),
    25: ('T', '#7dcfff', '#0369a1', 'Tür'),
}


def item_badge(data, light=False):
    if not isinstance(data, dict):
        return '·', '#8896ad', ''
    if data.get('_snippet'):
        return 'S', ('#059669' if light else '#34d399'), tr('Şablon')
    if data.get('_html'):
        return '<>', ('#be123c' if light else '#f7768e'), 'HTML'
    if data.get('_import_module') or data.get('additionalTextEdits'):
        kind = data.get('kind')
        glyph, dark_c, light_c, name = KIND_BADGES.get(kind, ('I', '#34d399', '#059669', 'Import'))
        return glyph, (light_c if light else dark_c), tr(name) + ' ' + tr('(otomatik import)')
    kind = data.get('kind')
    glyph, dark_c, light_c, name = KIND_BADGES.get(kind, ('·', '#8896ad', '#64748b', ''))
    return glyph, (light_c if light else dark_c), tr(name) if name else ''


def extract_documentation(data):
    if not isinstance(data, dict):
        return ''
    doc = data.get('documentation')
    if isinstance(doc, dict):
        return str(doc.get('value', '')).strip()
    if isinstance(doc, str):
        return doc.strip()
    return ''


class CompletionDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 26)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect
        palette = option.palette
        light = palette.base().color().lightness() >= 128
        selected = bool(option.state & QStyle.StateFlag.State_Selected)

        if selected:
            bg = QColor('#d8e5ff' if light else '#243b61')
            painter.fillRect(rect, bg)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, QColor('#e7ecf6' if light else '#1e2636'))

        data = index.data(Qt.ItemDataRole.UserRole) or {}
        glyph, badge_hex, _ = item_badge(data, light=light)
        badge_color = QColor(badge_hex)

        # Draw crisp rounded kind badge on the left
        badge_rect = QRect(rect.left() + 6, rect.top() + 4, 18, 18)
        bg_badge = QColor(badge_color)
        bg_badge.setAlpha(42 if not light else 34)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_badge)
        painter.drawRoundedRect(badge_rect, 4, 4)

        badge_font = QFont('Consolas', 8)
        badge_font.setBold(True)
        painter.setFont(badge_font)
        painter.setPen(badge_color)
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, glyph)

        # Primary text + optional suffix (`  ·  module` or `  · şablon`) + right-aligned detail
        raw_text = index.data(Qt.ItemDataRole.DisplayRole) or ''
        primary, sep, suffix = raw_text.partition('  ·')
        detail = ''
        if isinstance(data, dict):
            detail = (data.get('detail') or '').replace('\n', ' ').strip()
            if not detail and suffix:
                detail = suffix.lstrip(' ·').strip()
            elif suffix and detail:
                mod = suffix.lstrip(' ·').strip()
                if mod and mod not in detail:
                    detail = f'{mod} · {detail}'

        text_left = badge_rect.right() + 8
        text_right = rect.right() - 8
        text_color = QColor('#1b2432' if light else '#dfe6f2')
        muted_color = QColor('#5e6c82' if light else '#8896ad')

        main_font = QFont('Consolas', 10)
        main_font.setBold(selected)
        painter.setFont(main_font)
        main_metrics = QFontMetrics(main_font)

        detail_font = QFont('Segoe UI', 8)
        detail_metrics = QFontMetrics(detail_font)

        avail = max(40, text_right - text_left)
        detail_width = 0
        elided_detail = ''
        if detail and avail > 140:
            max_detail = min(int(avail * 0.48), 220)
            elided_detail = detail_metrics.elidedText(detail, Qt.TextElideMode.ElideRight, max_detail)
            detail_width = detail_metrics.horizontalAdvance(elided_detail) + 10

        main_width = max(30, avail - detail_width)
        elided_main = main_metrics.elidedText(primary, Qt.TextElideMode.ElideRight, main_width)
        painter.setPen(text_color)
        painter.drawText(
            QRect(text_left, rect.top(), main_width, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            elided_main,
        )

        if elided_detail:
            painter.setFont(detail_font)
            painter.setPen(muted_color)
            painter.drawText(
                QRect(text_left + main_width, rect.top(), detail_width, rect.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                elided_detail,
            )
        painter.restore()


class CompletionDocCard(QFrame):
    """Side documentation and type-signature card paired with CompletionPopup."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.ToolTip)
        self.setObjectName('definitionPreview')
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMaximumWidth(360)
        self.setMinimumWidth(220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)
        self.header = QLabel()
        self.header.setWordWrap(True)
        self.header.setTextFormat(Qt.TextFormat.PlainText)
        self.header.setFont(QFont('Consolas', 9))
        self.kind_label = QLabel()
        self.kind_label.setTextFormat(Qt.TextFormat.PlainText)
        self.kind_label.setFont(QFont('Segoe UI', 8))
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        self.body.setFont(QFont('Segoe UI', 9))
        layout.addWidget(self.header)
        layout.addWidget(self.kind_label)
        layout.addWidget(self.body)
        self.hide()

    def show_for(self, popup, data):
        if not isinstance(data, dict):
            self.hide()
            return
        detail = (data.get('detail') or '').strip()
        doc = extract_documentation(data)
        module = data.get('_import_module', '')
        _, _, kind_name = item_badge(data)
        if not detail and not doc and not module:
            self.hide()
            return
        signature = detail or (f'from {module} import {data.get("label", "")}' if module else data.get('label', ''))
        self.header.setText(signature[:300])
        self.kind_label.setText(kind_name)
        self.kind_label.setVisible(bool(kind_name))
        self.body.setText(doc[:900])
        self.body.setVisible(bool(doc))
        self.adjustSize()
        self._position_beside(popup)
        self.show()

    def _position_beside(self, popup):
        geo = popup.geometry()
        screen = QApplication.screenAt(geo.topLeft()) or QApplication.primaryScreen()
        bounds = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        x = geo.right() + 4
        if x + self.width() > bounds.right():
            x = max(bounds.left(), geo.left() - self.width() - 4)
        y = max(bounds.top(), min(geo.top(), bounds.bottom() - self.height()))
        self.move(x, y)


class CompletionPopup(QListWidget):
    """Drop-in QListWidget completion popup with kind badges and a side doc card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.ToolTip)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setItemDelegate(CompletionDelegate(self))
        self.doc_card = CompletionDocCard(parent)
        self.resolve_callback = None
        self.currentRowChanged.connect(self._update_doc_card)
        self.hide()

    def _update_doc_card(self, row):
        if not self.isVisible() or row < 0:
            self.doc_card.hide()
            return
        item = self.item(row)
        if item is None:
            self.doc_card.hide()
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        self.doc_card.show_for(self, data)
        if self.resolve_callback and isinstance(data, dict) and not data.get('_resolved') and not data.get('_snippet') and not data.get('_html') and not data.get('_import_module'):
            if not extract_documentation(data):
                self.resolve_callback(item, data)

    def showEvent(self, event):
        super().showEvent(event)
        self._update_doc_card(self.currentRow())

    def hideEvent(self, event):
        self.doc_card.hide()
        super().hideEvent(event)

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.doc_card.isVisible():
            self.doc_card._position_beside(self)
