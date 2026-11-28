"""Zero-dependency HiDPI vector SVG icons rendered via PySide6.QtSvg."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Crisp 24x24 Lucide-style vector icon paths (stroke="currentColor").
SVGS = {
    'file_plus': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="12" y1="18" x2="12" y2="12"/><line x1="9" y1="15" x2="15" y2="15"/>',
    'file': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
    'file_search': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><circle cx="11.5" cy="14.5" r="2.5"/><line x1="13.5" y1="16.5" x2="15.5" y2="18.5"/>',
    'file_cog': '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><circle cx="12" cy="15" r="2.2"/>',
    'folder_open': '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
    'folder_plus': '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><line x1="12" y1="11" x2="12" y2="17"/><line x1="9" y1="14" x2="15" y2="14"/>',
    'folder_star': '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><polygon points="12 10.5 13.1 13 15.8 13.3 13.7 15 14.3 17.6 12 16.2 9.7 17.6 10.3 15 8.2 13.3 10.9 13"/>',
    'folder_search': '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/><circle cx="12" cy="14" r="2.5"/><line x1="14" y1="16" x2="16" y2="18"/>',
    'save': '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>',
    'close': '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    'undo': '<polyline points="9 14 4 9 9 4"/><path d="M20 20v-7a4 4 0 0 0-4-4H4"/>',
    'redo': '<polyline points="15 14 20 9 15 4"/><path d="M4 20v-7a4 4 0 0 1 4-4h12"/>',
    'comment': '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><line x1="8" y1="9" x2="16" y2="9"/><line x1="8" y1="13" x2="13" y2="13"/>',
    'search': '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    'replace': '<circle cx="10" cy="10" r="6"/><line x1="14.5" y1="14.5" x2="19" y2="19"/><polyline points="15 6 20 6 20 11"/>',
    'code': '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
    'braces': '<path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5c0 1.1.9 2 2 2h1"/><path d="M16 21h1a2 2 0 0 0 2-2v-5c0-1.1.9-2 2-2a2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1"/>',
    'rename': '<path d="M17 3a2.8 2.8 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5z"/>',
    'format': '<line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="15" y2="12"/><line x1="3" y1="18" x2="18" y2="18"/>',
    'python': '<path d="M12 3c-3 0-4 1.2-4 3v2h5v1H7c-2.2 0-4 1.5-4 4s1.5 4 4 4h2v-2c0-1.8 1.5-3 3.5-3h3.5c1.7 0 3-1.3 3-3V6c0-1.8-1.4-3-4-3h-3z"/><circle cx="10.2" cy="5.8" r="0.8" fill="currentColor"/><path d="M12 21c3 0 4-1.2 4-3v-2h-5v-1h6c2.2 0 4-1.5 4-4s-1.5-4-4-4h-2v2c0 1.8-1.5 3-3.5 3H8c-1.7 0-3 1.3-3 3v3c0 1.8 1.4 3 4 3h3z"/><circle cx="13.8" cy="18.2" r="0.8" fill="currentColor"/>',
    'play': '<polygon points="6 4 20 12 6 20 6 4"/>',
    'play_circle': '<circle cx="12" cy="12" r="9"/><polygon points="10 8 16 12 10 16 10 8"/>',
    'bug': '<rect x="8" y="8" width="8" height="10" rx="4"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/><line x1="4" y1="13" x2="8" y2="13"/><line x1="16" y1="13" x2="20" y2="13"/><line x1="5" y1="9" x2="8" y2="10"/><line x1="16" y1="10" x2="19" y2="9"/><line x1="5" y1="17" x2="8" y2="16"/><line x1="16" y1="16" x2="19" y2="17"/>',
    'step_over': '<path d="M5 13a7 7 0 0 1 14 0"/><polyline points="16 10 19 13 22 10"/><circle cx="12" cy="19" r="2"/>',
    'step_into': '<line x1="12" y1="4" x2="12" y2="15"/><polyline points="8 11 12 15 16 11"/><circle cx="12" cy="19" r="2"/>',
    'step_out': '<line x1="12" y1="15" x2="12" y2="4"/><polyline points="8 8 12 4 16 8"/><circle cx="12" cy="19" r="2"/>',
    'pause': '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
    'stop': '<rect x="5" y="5" width="14" height="14" rx="2"/>',
    'circle': '<circle cx="12" cy="12" r="6"/>',
    'split': '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="12" y1="4" x2="12" y2="20"/>',
    'sidebar': '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="9" y1="4" x2="9" y2="20"/>',
    'bottom': '<rect x="3" y="4" width="18" height="16" rx="2"/><line x1="3" y1="15" x2="21" y2="15"/>',
    'settings': '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.08a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.08a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
    'git': '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>',
    'git_merge': '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9"/><path d="M6 9a9 9 0 0 0 9 9"/>',
    'git_commit': '<circle cx="12" cy="12" r="4"/><line x1="3" y1="12" x2="8" y2="12"/><line x1="16" y1="12" x2="21" y2="12"/>',
    'terminal': '<polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/>',
    'test': '<path d="M9 3h6"/><path d="M10 3v6.5L5.2 18a2 2 0 0 0 1.7 3h10.2a2 2 0 0 0 1.7-3L14 9.5V3"/>',
    'palette': '<rect x="2" y="5" width="20" height="14" rx="2"/><line x1="6" y1="9" x2="8" y2="9"/><line x1="11" y1="9" x2="13" y2="9"/><line x1="16" y1="9" x2="18" y2="9"/><line x1="7" y1="15" x2="17" y2="15"/>',
    'history': '<polyline points="3 12 3 7 8 7"/><path d="M3.5 12a8.5 8.5 0 1 0 2.5-6"/><polyline points="12 7 12 12 15 14"/>',
    'fold': '<polyline points="7 20 12 15 17 20"/><polyline points="7 4 12 9 17 4"/>',
    'unfold': '<polyline points="7 15 12 20 17 15"/><polyline points="7 9 12 4 17 9"/>',
    'map': '<polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21 3 6"/><line x1="9" y1="3" x2="9" y2="18"/><line x1="15" y1="6" x2="15" y2="21"/>',
    'list': '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><circle cx="4" cy="6" r="1" fill="currentColor"/><circle cx="4" cy="12" r="1" fill="currentColor"/><circle cx="4" cy="18" r="1" fill="currentColor"/>',
    'arrow_left': '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
    'arrow_right': '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
    'arrow_up': '<line x1="12" y1="19" x2="12" y2="5"/><polyline points="5 12 12 5 19 12"/>',
    'arrow_down': '<line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/>',
    'trash': '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
    'package': '<path d="M12 2L3 7v10l9 5 9-5V7l-9-5z"/><polyline points="3 7 12 12 21 7"/><line x1="12" y1="22" x2="12" y2="12"/>',
    'import': '<path d="M12 3v12"/><polyline points="8 11 12 15 16 11"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    'info': '<circle cx="12" cy="12" r="9"/><line x1="12" y1="16" x2="12" y2="12"/><circle cx="12" cy="8.5" r="0.6" fill="currentColor"/>',
    'bulb': '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/>',
    'eye': '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
    'shield': '<path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7l8-4z"/>',
    'flash': '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    'check': '<circle cx="12" cy="12" r="9"/><polyline points="8.5 12.5 11 15 16 9.5"/>',
    'duplicate': '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    'wrap': '<line x1="3" y1="6" x2="21" y2="6"/><path d="M3 12h15a3 3 0 1 1 0 6h-5"/><polyline points="15 16 13 18 15 20"/><line x1="3" y1="18" x2="9" y2="18"/>',
    'zoom_in': '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/>',
    'zoom_out': '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="8" y1="11" x2="14" y2="11"/>',
    'note': '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h8l6-6V5a2 2 0 0 0-2-2z"/><polyline points="14 21 14 15 20 15"/>',
    'dots': '<circle cx="6" cy="12" r="1.5" fill="currentColor"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><circle cx="18" cy="12" r="1.5" fill="currentColor"/>',
    'update': '<polyline points="23 4 23 10 17 10"/><path d="M20.5 15a8.5 8.5 0 1 1-2.2-8.7L23 10"/>',
    'cursor': '<line x1="12" y1="4" x2="12" y2="20"/><line x1="8" y1="4" x2="16" y2="4"/><line x1="8" y1="20" x2="16" y2="20"/>',
    'compare': '<rect x="3" y="4" width="7" height="16" rx="1"/><rect x="14" y="4" width="7" height="16" rx="1"/>',
}

NAMES = {
    'merge_conflicts': 'git_merge', 'project_symbols': 'code', 'breakpoints': 'step_over',
    'packages': 'package', 'history': 'history', 'profiles': 'play_circle',
    'imports': 'import', 'missing_import': 'import', 'extract_method': 'braces',
    'extract_variable': 'braces', 'signature': 'info', 'new': 'file_plus',
    'open': 'file', 'project': 'folder_open', 'save': 'save', 'save_as': 'save',
    'save_all': 'save', 'close': 'close', 'undo': 'undo', 'redo': 'redo',
    'comment': 'comment', 'find': 'search', 'replace': 'replace', 'search': 'folder_search',
    'complete': 'braces', 'definition': 'code', 'rename': 'rename', 'format': 'format',
    'format_save': 'format', 'python': 'python', 'run': 'play', 'debug': 'bug',
    'continue': 'play_circle', 'next': 'step_over', 'step': 'step_into', 'out': 'step_out',
    'pause': 'pause', 'stop': 'stop', 'breakpoint': 'circle', 'condition': 'step_over',
    'split': 'split', 'sidebar': 'sidebar', 'bottom': 'bottom', 'settings': 'settings',
    'git': 'git', 'git_init': 'git', 'terminal': 'terminal', 'tests': 'test',
    'palette': 'palette', 'recovery': 'history', 'fold': 'fold', 'unfold': 'unfold',
    'minimap': 'map', 'refs': 'file_search', 'symbols': 'list', 'back': 'arrow_left',
    'forward': 'arrow_right', 'project_settings': 'settings', 'update': 'update',
    'trash': 'trash', 'folder_new': 'folder_plus', 'stage_lines': 'git_commit',
    'new_project': 'folder_star', 'goto_line': 'list', 'move_up': 'arrow_up',
    'move_down': 'arrow_down', 'duplicate_line': 'duplicate', 'delete_line': 'trash',
    'word_wrap': 'wrap', 'zoom_in': 'zoom_in', 'zoom_out': 'zoom_out',
    'zoom_reset': 'search', 'ruff_check': 'flash', 'ty_check': 'check',
    'quick_open': 'file_search', 'recent_projects': 'history',
    'project_tasks': 'play_circle', 'project_config': 'file_cog',
    'python_status': 'info', 'reopen_tab': 'file_plus',
    'code_actions': 'bulb', 'peek_definition': 'eye',
    'welcome': 'folder_star', 'expand_selection': 'code', 'inlay_hints': 'info',
    'select_all_occ': 'cursor', 'help_welcome': 'folder_star',
    'help_shortcuts': 'palette', 'help_tools': 'settings', 'about': 'info',
    'project_trust': 'shield', 'select_next': 'cursor', 'new_terminal': 'terminal',
}


@lru_cache(maxsize=512)
def _render_icon(glyph_name, color, size=20):
    body = SVGS.get(glyph_name, SVGS['dots']).replace('currentColor', color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode('utf-8')))
    dpr = 2
    pixmap = QPixmap(size * dpr, size * dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


def icon(key, color='#7aa2f7'):
    return _render_icon(NAMES.get(key, 'dots'), color)


def for_text(text, color='#7aa2f7'):
    text = text.casefold()
    for needle, key in [
        ('kaydet', 'save'), ('temizle', 'trash'), ('yenile', 'git'), ('hazırla', 'git'),
        ('çalıştır', 'run'), ('durdur', 'stop'), ('terminal', 'terminal'), ('commit', 'git'),
        ('git', 'git'), ('keşfet', 'search'), ('kaldır', 'trash'), ('önizle', 'open'),
        ('aktar', 'save_as'), ('yükle', 'open'), ('karşılaştır', 'refs'),
        ('koşul', 'condition'), ('izle', 'debug'),
    ]:
        if needle in text:
            return icon(key, color)
    return icon('complete', color)
