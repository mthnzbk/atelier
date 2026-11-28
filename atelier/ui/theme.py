"""Refined Atelier Gece (Dark) and Açık (Light) themes with zero-Pygments startup."""
from atelier.runtime.paths import asset_path


PALETTES = {
    'Gece': dict(
        bg='#12151c',
        panel='#181c25',
        surface='#212734',
        editor='#141820',
        border='#283040',
        border_strong='#38455c',
        text='#dfe6f2',
        muted='#8896ad',
        accent='#6c9eff',
        accent_hover='#85b0ff',
        accent_text='#0c1424',
        selection='#243b61',
        selection_soft='#1e2636',
        danger='#f87171',
        success='#34d399',
        warning='#fbbf24',
    ),
    'Açık': dict(
        bg='#f0f2f6',
        panel='#f7f8fb',
        surface='#eaedf4',
        editor='#ffffff',
        border='#d5dce8',
        border_strong='#b4c0d4',
        text='#1b2432',
        muted='#5e6c82',
        accent='#3458d6',
        accent_hover='#2747ba',
        accent_text='#ffffff',
        selection='#d8e5ff',
        selection_soft='#e7ecf6',
        danger='#dc2626',
        success='#059669',
        warning='#d97706',
    ),
}


class _BaseSyntaxStyle:
    """Lightweight syntax palette; builds a Pygments Style lazily only for non-Python files."""
    background_color = '#141820'
    default_style = '#dfe6f2'
    tokens = {}
    _pygments_cls = None

    @classmethod
    def pygments_style(cls):
        if cls._pygments_cls is None:
            from pygments.style import Style
            from pygments.token import (
                Comment, Error, Generic, Keyword, Name, Number, Operator, Punctuation, String,
            )
            t = cls.tokens
            mapping = {
                Comment: t['comment'],
                Comment.Preproc: t['preproc'],
                Keyword: t['keyword'],
                Keyword.Constant: t['constant'],
                Keyword.Namespace: t['keyword'],
                Keyword.Type: t['type'],
                Operator: t['operator'],
                Operator.Word: t['keyword'],
                Punctuation: t['punctuation'],
                Name: t['name'],
                Name.Builtin: t['builtin'],
                Name.Builtin.Pseudo: t['pseudo'],
                Name.Class: t['class'],
                Name.Decorator: t['decorator'],
                Name.Exception: t['exception'],
                Name.Function: t['function'],
                Name.Function.Magic: t['magic'],
                Name.Attribute: t['decorator'],
                Name.Tag: t['tag'],
                Name.Variable: t['name'],
                String: t['string'],
                String.Doc: t['docstring'],
                String.Escape: t['operator'],
                String.Interpol: t['number'],
                Number: t['number'],
                Generic.Heading: t['heading'],
                Generic.Subheading: t['subheading'],
                Generic.Strong: 'bold',
                Generic.Emph: 'italic',
                Generic.Deleted: t['deleted'],
                Generic.Inserted: t['inserted'],
                Error: t['error'],
            }
            cls._pygments_cls = type(
                cls.__name__ + 'Pygments',
                (Style,),
                {
                    'background_color': cls.background_color,
                    'default_style': cls.default_style,
                    'styles': mapping,
                },
            )
        return cls._pygments_cls


class AtelierDarkStyle(_BaseSyntaxStyle):
    background_color = '#141820'
    default_style = '#dfe6f2'
    tokens = {
        'comment': 'italic #6d7c96',
        'preproc': '#79c0ff',
        'keyword': 'bold #c792ea',
        'constant': 'bold #ff9e64',
        'type': '#7dcfff',
        'operator': '#89ddff',
        'punctuation': '#9aaac2',
        'name': '#dfe6f2',
        'builtin': '#7dcfff',
        'pseudo': 'italic #f7768e',
        'class': 'bold #ffcb6b',
        'decorator': '#7dcfff',
        'exception': 'bold #f87171',
        'function': '#7aa2f7',
        'magic': '#7dcfff',
        'tag': 'bold #f7768e',
        'string': '#9ece6a',
        'docstring': 'italic #7eb38a',
        'number': '#ff9e64',
        'heading': 'bold #7aa2f7',
        'subheading': 'bold #7dcfff',
        'deleted': '#f87171',
        'inserted': '#34d399',
        'error': '#f87171',
    }


class AtelierLightStyle(_BaseSyntaxStyle):
    background_color = '#ffffff'
    default_style = '#1b2432'
    tokens = {
        'comment': 'italic #748399',
        'preproc': '#2563eb',
        'keyword': 'bold #7c3aed',
        'constant': 'bold #c2410c',
        'type': '#0369a1',
        'operator': '#0284c7',
        'punctuation': '#475569',
        'name': '#1b2432',
        'builtin': '#0369a1',
        'pseudo': 'italic #be123c',
        'class': 'bold #b45309',
        'decorator': '#0369a1',
        'exception': 'bold #dc2626',
        'function': '#2563eb',
        'magic': '#0369a1',
        'tag': 'bold #be123c',
        'string': '#15803d',
        'docstring': 'italic #2f7a4c',
        'number': '#c2410c',
        'heading': 'bold #2563eb',
        'subheading': 'bold #0369a1',
        'deleted': '#dc2626',
        'inserted': '#059669',
        'error': '#dc2626',
    }


def syntax_style(theme_name):
    return AtelierDarkStyle if theme_name == 'Gece' else AtelierLightStyle


def stylesheet(name):
    p = dict(PALETTES[name])
    p['assets'] = asset_path('').as_posix()
    return '''
    QWidget {{
        background: {bg};
        color: {text};
    }}
    QMainWindow, QDialog {{
        background: {bg};
    }}
    QFrame#signatureHelp, QFrame#definitionPreview {{
        background: {panel};
        border: 1px solid {border_strong};
        border-radius: 6px;
    }}
    QFrame#signatureHelp QLabel, QFrame#definitionPreview QLabel {{
        background: transparent;
        border: 0;
    }}

    /* --- Menubar & Menus --- */
    QMenuBar {{
        background: {panel};
        border-bottom: 1px solid {border};
        padding: 1px 4px;
        spacing: 2px;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 4px 10px;
        border-radius: 4px;
    }}
    QMenuBar::item:selected {{
        background: {selection_soft};
        color: {text};
    }}
    QMenu {{
        background: {panel};
        border: 1px solid {border_strong};
        border-radius: 6px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 5px 24px 5px 10px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background: {selection};
        color: {text};
    }}
    QMenu::item:disabled {{
        color: {muted};
    }}
    QMenu::separator {{
        height: 1px;
        background: {border};
        margin: 4px 6px;
    }}

    /* --- Toolbar --- */
    QToolBar#mainToolbar {{
        background: {panel};
        border: 0;
        border-bottom: 1px solid {border};
        spacing: 3px;
        padding: 3px 8px;
    }}
    QToolBar#mainToolbar QToolButton {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 5px;
        padding: 4px 7px;
        min-height: 20px;
        font-weight: 500;
    }}
    QToolBar#mainToolbar QToolButton:hover {{
        background: {surface};
        border-color: {border};
    }}
    QToolBar#mainToolbar QToolButton:pressed {{
        background: {selection};
        border-color: {accent};
    }}
    QToolBar#mainToolbar QToolButton[primaryAction="true"] {{
        background: {surface};
        border: 1px solid {border_strong};
        padding: 4px 9px;
        font-weight: 600;
    }}
    QToolBar#mainToolbar QToolButton[primaryAction="true"]:hover {{
        border-color: {accent};
        background: {selection};
    }}
    QToolBar::separator {{
        background: {border};
        width: 1px;
        margin: 4px 5px;
    }}

    /* --- Buttons (compact by default) --- */
    QToolButton, QPushButton {{
        background: {surface};
        color: {text};
        border: 1px solid {border};
        border-radius: 5px;
        padding: 4px 9px;
        min-height: 18px;
    }}
    QToolButton:hover, QPushButton:hover {{
        border-color: {accent};
        background: {selection_soft};
    }}
    QToolButton:pressed, QPushButton:pressed {{
        background: {selection};
    }}
    QToolButton:checked, QPushButton:checked {{
        background: {selection};
        color: {accent};
        border-color: {accent};
    }}
    QToolButton:disabled, QPushButton:disabled {{
        color: {muted};
        background: {panel};
        border-color: {border};
    }}
    QPushButton[accentButton="true"], QToolButton[accentButton="true"] {{
        background: {accent};
        color: {accent_text};
        border: 1px solid {accent};
        padding: 4px 10px;
        font-weight: 600;
    }}
    QPushButton[accentButton="true"]:hover, QToolButton[accentButton="true"]:hover {{
        background: {accent_hover};
        border-color: {accent_hover};
    }}
    QPushButton[compactButton="true"], QToolButton[compactButton="true"] {{
        padding: 3px 7px;
        min-height: 16px;
    }}

    /* --- Editor & Text Areas (do NOT hardcode font-size on Editor so setFont zoom is instant) --- */
    QPlainTextEdit {{
        background: {editor};
        color: {text};
        border: 0;
        selection-background-color: {selection};
    }}
    QTextEdit, QTextBrowser {{
        background: {editor};
        color: {text};
        border: 1px solid {border};
        border-radius: 5px;
        selection-background-color: {selection};
    }}

    /* --- Inputs --- */
    QLineEdit, QComboBox, QSpinBox {{
        background: {editor};
        color: {text};
        border: 1px solid {border};
        border-radius: 5px;
        padding: 3px 7px;
        min-height: 20px;
        selection-background-color: {selection};
    }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{
        border-color: {border_strong};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border-color: {accent};
    }}
    QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled {{
        color: {muted};
        background: {panel};
    }}
    QKeySequenceEdit {{
        background: {editor};
        border: 1px solid {border};
        border-radius: 5px;
        min-height: 34px;
    }}
    QKeySequenceEdit QLineEdit {{
        border: 0;
        background: transparent;
        min-height: 24px;
    }}
    QAbstractSpinBox {{
        min-height: 22px;
        padding-right: 18px;
    }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        background: {panel};
        border-left: 1px solid {border};
        width: 16px;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url("{assets}/ui-up.svg");
        width: 9px;
        height: 6px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url("{assets}/ui-down.svg");
        width: 9px;
        height: 6px;
    }}
    QComboBox::drop-down {{
        border-left: 1px solid {border};
        width: 20px;
    }}
    QComboBox::down-arrow {{
        image: url("{assets}/ui-down.svg");
        width: 10px;
        height: 6px;
    }}
    QComboBox QAbstractItemView {{
        background: {panel};
        color: {text};
        selection-background-color: {selection};
        border: 1px solid {border_strong};
        border-radius: 5px;
        padding: 3px;
    }}
    QCheckBox, QRadioButton {{
        spacing: 6px;
        padding: 2px 2px;
        background: transparent;
    }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 15px;
        height: 15px;
        border: 1px solid {border_strong};
        background: {editor};
    }}
    QCheckBox::indicator {{
        border-radius: 3px;
    }}
    QRadioButton::indicator {{
        border-radius: 8px;
    }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
        background: {accent};
        border-color: {accent};
    }}
    QCheckBox::indicator:checked {{
        image: url("{assets}/ui-check.svg");
    }}

    /* --- Tabs --- */
    QTabWidget::pane {{
        border: 0;
    }}
    QTabBar {{
        background: {panel};
    }}
    QTabBar::tab {{
        background: {panel};
        color: {muted};
        padding: 5px 11px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{
        background: {editor};
        color: {text};
        border-bottom: 2px solid {accent};
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        background: {surface};
        color: {text};
    }}

    /* --- Lists & Trees --- */
    QTreeView, QListWidget, QTreeWidget {{
        background: {panel};
        color: {text};
        border: 0;
        outline: 0;
        alternate-background-color: {bg};
    }}
    QTableView {{
        background: {panel};
        color: {text};
        gridline-color: {border};
        selection-background-color: {selection};
    }}
    QAbstractItemView::item:focus {{
        outline: 0;
    }}
    QTreeView::item, QListWidget::item, QTreeWidget::item {{
        padding: 3px 4px;
    }}
    QTreeView::item:hover, QListWidget::item:hover, QTreeWidget::item:hover {{
        background: {selection_soft};
    }}
    QTreeView::item:selected, QListWidget::item:selected, QTreeWidget::item:selected {{
        background: {selection};
        color: {text};
    }}
    QHeaderView::section {{
        background: {panel};
        color: {muted};
        border: 0;
        border-bottom: 1px solid {border};
        padding: 4px 7px;
        font-weight: 600;
    }}

    /* --- Splitters & Status Bar --- */
    QSplitter::handle {{
        background: {border};
        width: 1px;
        height: 1px;
    }}
    QSplitter::handle:hover {{
        background: {accent};
    }}
    QStatusBar {{
        background: {panel};
        border-top: 1px solid {border};
        color: {muted};
        min-height: 22px;
        padding: 0 4px;
    }}
    QStatusBar::item {{
        border: 0;
    }}
    QStatusBar QLabel {{
        background: transparent;
        color: {muted};
        padding: 1px 6px;
    }}
    QStatusBar QPushButton, QStatusBar QToolButton {{
        background: transparent;
        color: {text};
        border: 1px solid transparent;
        border-radius: 4px;
        padding: 1px 6px;
        min-height: 16px;
    }}
    QStatusBar QPushButton:hover, QStatusBar QToolButton:hover {{
        background: {surface};
        border-color: {border};
    }}

    /* --- Scrollbars --- */
    QScrollBar:vertical {{
        width: 9px;
        background: transparent;
    }}
    QScrollBar:horizontal {{
        height: 9px;
        background: transparent;
    }}
    QScrollBar::handle:vertical {{
        background: {border_strong};
        border-radius: 4px;
        min-height: 24px;
        margin: 1px;
    }}
    QScrollBar::handle:horizontal {{
        background: {border_strong};
        border-radius: 4px;
        min-width: 24px;
        margin: 1px;
    }}
    QScrollBar::handle:hover {{
        background: {muted};
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0;
        height: 0;
    }}
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent;
    }}
    QAbstractScrollArea::corner {{
        background: {panel};
        border: 0;
    }}

    /* --- Dialogs & Groups --- */
    QGroupBox {{
        border: 1px solid {border};
        border-radius: 6px;
        margin-top: 10px;
        padding-top: 8px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        color: {muted};
        padding: 0 5px;
        font-weight: 600;
    }}
    QScrollArea {{
        border: 0;
        background: {bg};
    }}
    QProgressBar {{
        background: {editor};
        border: 1px solid {border};
        border-radius: 4px;
        text-align: center;
        min-height: 16px;
    }}
    QProgressBar::chunk {{
        background: {accent};
        border-radius: 3px;
    }}
    QDialogButtonBox {{
        background: transparent;
    }}
    QDialog QDialogButtonBox QPushButton {{
        min-width: 74px;
        padding: 5px 12px;
    }}
    QDialog QPushButton:default {{
        background: {accent};
        color: {accent_text};
        border-color: {accent};
        font-weight: 600;
    }}
    QDialog QPushButton:default:hover {{
        background: {accent_hover};
    }}
    QDialog QLabel {{
        background: transparent;
    }}
    QDialog QListWidget::item {{
        padding: 5px 8px;
    }}
    QDialog QTreeWidget, QDialog QListWidget, QDialog QPlainTextEdit {{
        border: 1px solid {border};
        border-radius: 5px;
    }}

    /* --- Tooltips & Special Labels --- */
    QToolTip {{
        background: {panel};
        color: {text};
        border: 1px solid {border_strong};
        border-radius: 5px;
        padding: 6px 8px;
    }}
    QLabel#eyebrow {{
        background: {panel};
        color: {text};
        font-weight: 600;
        padding: 6px 10px;
        border-bottom: 1px solid {border};
    }}
    QLabel#breadcrumb {{
        background: {editor};
        color: {muted};
        padding: 2px 10px;
        border-bottom: 1px solid {border};
    }}
    QLabel#badge {{
        background: {surface};
        color: {muted};
        border: 1px solid {border};
        border-radius: 4px;
        padding: 2px 6px;
    }}
    QWidget#findBar {{
        background: {panel};
        border-bottom: 1px solid {border};
    }}
    '''.format(**p)
