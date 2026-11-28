"""Native fast Python QSyntaxHighlighter with lazy Pygments fallback for non-Python files."""
import builtins
import keyword
import re
from bisect import bisect_right
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
from atelier.ui.theme import AtelierDarkStyle


FILE_LANGUAGES = {
    '.py': 'python', '.pyw': 'python', '.pyi': 'python', '.md': 'markdown', '.markdown': 'markdown',
    '.mdown': 'markdown', '.json': 'json', '.yaml': 'yaml', '.yml': 'yaml',
    '.html': 'html', '.htm': 'html', '.css': 'css', '.js': 'javascript',
    '.mjs': 'javascript', '.cjs': 'javascript', '.toml': 'toml', '.sql': 'sql',
}
DOCUMENT_LEXERS = {'json', 'yaml', 'html', 'css', 'javascript', 'toml', 'sql'}

_PY_CONSTANTS = frozenset(('True', 'False', 'None'))
_PY_KEYWORDS = frozenset(keyword.kwlist) - _PY_CONSTANTS
_PY_SOFT_KEYWORDS = frozenset(getattr(keyword, 'softkwlist', ('match', 'case', 'type')))
_PY_PSEUDO = frozenset(('self', 'cls'))
_PY_EXCEPTIONS = frozenset(
    name for name in dir(builtins)
    if isinstance(getattr(builtins, name, None), type) and issubclass(getattr(builtins, name), BaseException)
)
_PY_BUILTINS = frozenset(dir(builtins)) - _PY_EXCEPTIONS - _PY_CONSTANTS

_PY_TOKEN_RE = re.compile(
    r'(?P<comment>\#.*)'
    r'|(?P<triple>(?:[rRbBuUfF]{0,2})(?:"""|\'\'\'))'
    r'|(?P<string>(?:[rRbBuUfF]{0,2})(?:"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'))'
    r'|(?P<decorator>@[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)'
    r'|(?P<number>\b(?:0[xX][0-9A-Fa-f_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*(?:\.[\d_]*)?(?:[eE][+-]?[\d_]+)?[jJ]?|\.\d[\d_]*(?:[eE][+-]?[\d_]+)?[jJ]?)\b)'
    r'|(?P<ident>\b[A-Za-z_]\w*\b)'
    r'|(?P<op>[+\-*/%@&|^~<>=!:]+)'
)

_SHARED_MARKDOWN_LEXER = None


def _markdown_lexer():
    global _SHARED_MARKDOWN_LEXER
    if _SHARED_MARKDOWN_LEXER is None:
        from pygments.lexers.markup import MarkdownLexer
        _SHARED_MARKDOWN_LEXER = MarkdownLexer(ensurenl=False, stripnl=False)
    return _SHARED_MARKDOWN_LEXER


def _parse_style_spec(spec):
    fmt = QTextCharFormat()
    if not spec:
        return fmt
    for part in spec.split():
        if part == 'bold':
            fmt.setFontWeight(QFont.Weight.Bold)
        elif part == 'italic':
            fmt.setFontItalic(True)
        elif part.startswith('#'):
            fmt.setForeground(QColor(part))
    return fmt


def _utf16_len(text):
    return len(text.encode('utf-16-le')) // 2


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.language = 'python'
        self.style = AtelierDarkStyle
        self.formats = {}
        self._native_formats = {}
        self.style_identity = None
        self.highlighted_blocks = 0
        self.document_lexer = None
        self.document_tokens = []
        self.refresh_timer = QTimer(self, singleShot=True, interval=150)
        self.refresh_timer.timeout.connect(self.refresh_document_tokens)
        document.contentsChange.connect(self.schedule_document_tokens)

    @property
    def markdown(self):
        return _markdown_lexer()

    def set_language(self, language):
        self.language = language
        self.refresh_timer.stop()
        self.document_tokens = []
        if language in DOCUMENT_LEXERS:
            from pygments.lexers import get_lexer_by_name
            self.document_lexer = get_lexer_by_name(language)
        else:
            self.document_lexer = None
        if self.document_lexer:
            self.refresh_document_tokens()
        else:
            self.rehighlight()

    def schedule_document_tokens(self, position, removed, added):
        if self.document_lexer and (removed or added):
            self.refresh_timer.start()

    def refresh_document_tokens(self):
        document = self.document()
        if not self.document_lexer or document is None:
            return
        source = document.toPlainText()
        lines = source.split('\n')
        starts = [0]
        for line in lines[:-1]:
            starts.append(starts[-1] + len(line) + 1)
        self.document_tokens = [(line, []) for line in lines]
        if len(source) <= 1_000_000 and len(lines) <= 20000:
            for offset, token, value in self.document_lexer.get_tokens_unprocessed(source):
                line_index = bisect_right(starts, offset) - 1
                column = offset - starts[line_index]
                for part in value.split('\n'):
                    if part and line_index < len(lines) and len(lines[line_index]) <= 20000:
                        start = _utf16_len(lines[line_index][:column])
                        length = _utf16_len(part)
                        self.document_tokens[line_index][1].append((start, length, token))
                    line_index += 1
                    column = 0
        self.rehighlight()

    def _ensure_formats(self):
        if self.style_identity is not self.style:
            self.style_identity = self.style
            self.formats.clear()
            self._native_formats = {
                key: _parse_style_spec(spec)
                for key, spec in getattr(self.style, 'tokens', {}).items()
            }

    def native_fmt(self, key):
        self._ensure_formats()
        return self._native_formats.get(key)

    def fmt(self, token):
        self._ensure_formats()
        if token not in self.formats:
            pg_style = self.style.pygments_style() if hasattr(self.style, 'pygments_style') else self.style
            styled_token = token
            while not pg_style.styles_token(styled_token):
                styled_token = styled_token.parent
            style = pg_style.style_for_token(styled_token)
            fmt = QTextCharFormat()
            if style['color']:
                fmt.setForeground(QColor('#' + style['color']))
            if style['bold']:
                fmt.setFontWeight(QFont.Weight.Bold)
            fmt.setFontItalic(style['italic'])
            self.formats[token] = fmt
        return self.formats[token]

    def paint_pygments(self, text, offset=0, lexer=None):
        from pygments import lex
        position = _utf16_len(text[:offset])
        for token, value in lex(text[offset:], lexer):
            length = _utf16_len(value)
            self.setFormat(position, length, self.fmt(token))
            position += length

    @staticmethod
    def closing(text, delimiter, start):
        while True:
            position = text.find(delimiter, start)
            if position < 0:
                return -1
            backslashes = len(text[:position]) - len(text[:position].rstrip('\\'))
            if backslashes % 2 == 0:
                return position
            start = position + 1

    def _highlight_python_block(self, text, state):
        self._ensure_formats()
        nf = self._native_formats
        ascii_fast = text.isascii()

        def u16(index):
            return index if ascii_fast else _utf16_len(text[:index])

        pos = 0
        total = len(text)
        if state in (1, 2):
            delimiter = "'''" if state == 1 else '"""'
            end = self.closing(text, delimiter, 0)
            if end < 0:
                self.setFormat(0, u16(total), nf['string'])
                self.setCurrentBlockState(state)
                return
            pos = end + 3
            self.setFormat(0, u16(pos), nf['string'])

        expect_decl = None
        while pos < total:
            match = _PY_TOKEN_RE.search(text, pos)
            if match is None:
                break
            kind = match.lastgroup
            m_start, m_end = match.span()
            if kind == 'comment':
                self.setFormat(u16(m_start), u16(m_end) - u16(m_start), nf['comment'])
                break
            if kind == 'triple':
                raw = match.group()
                delimiter = raw[-3:]
                end = self.closing(text, delimiter, m_end)
                if end < 0:
                    self.setFormat(u16(m_start), u16(total) - u16(m_start), nf['string'])
                    self.setCurrentBlockState(1 if delimiter == "'''" else 2)
                    return
                stop = end + 3
                self.setFormat(u16(m_start), u16(stop) - u16(m_start), nf['string'])
                pos = stop
                expect_decl = None
                continue
            if kind == 'string':
                self.setFormat(u16(m_start), u16(m_end) - u16(m_start), nf['string'])
                expect_decl = None
            elif kind == 'decorator':
                self.setFormat(u16(m_start), u16(m_end) - u16(m_start), nf['decorator'])
                expect_decl = None
            elif kind == 'number':
                self.setFormat(u16(m_start), u16(m_end) - u16(m_start), nf['number'])
                expect_decl = None
            elif kind == 'op':
                self.setFormat(u16(m_start), u16(m_end) - u16(m_start), nf['operator'])
                expect_decl = None
            elif kind == 'ident':
                word = match.group()
                fmt = None
                if expect_decl == 'def':
                    fmt = nf['magic'] if (word.startswith('__') and word.endswith('__')) else nf['function']
                    expect_decl = None
                elif expect_decl == 'class':
                    fmt = nf['class']
                    expect_decl = None
                elif word in _PY_KEYWORDS:
                    fmt = nf['keyword']
                    if word == 'def':
                        expect_decl = 'def'
                    elif word == 'class':
                        expect_decl = 'class'
                elif word in _PY_CONSTANTS:
                    fmt = nf['constant']
                elif word in _PY_PSEUDO:
                    fmt = nf['pseudo']
                elif word in _PY_EXCEPTIONS:
                    fmt = nf['exception']
                elif word in _PY_BUILTINS:
                    fmt = nf['builtin']
                elif word in _PY_SOFT_KEYWORDS and text[:m_start].strip() == '':
                    fmt = nf['keyword']
                elif m_end < total and text[m_end] == '(' and (m_start == 0 or text[m_start - 1] != '.'):
                    fmt = nf['function']
                if fmt is not None:
                    self.setFormat(u16(m_start), u16(m_end) - u16(m_start), fmt)
            pos = m_end

    def highlightBlock(self, text):
        self.highlighted_blocks += 1
        self.setCurrentBlockState(0)
        state = self.previousBlockState()
        if self.language == 'text' or len(text) > 20000 or self.document().blockCount() > 20000:
            return
        if self.document_lexer:
            index = self.currentBlock().blockNumber()
            if index < len(self.document_tokens):
                cached_text, tokens = self.document_tokens[index]
                if cached_text == text:
                    for start, length, token in tokens:
                        self.setFormat(start, length, self.fmt(token))
            return
        if self.language == 'markdown':
            match = re.match(r'^\s*(`{3,}|~{3,})', text)
            if state in (3, 4):
                if not match or (match[1][0] == '`') != (state == 3):
                    self._highlight_python_block(text, 0)
                    self.setCurrentBlockState(state)
                    return
            elif match:
                self.setCurrentBlockState(3 if match[1][0] == '`' else 4)
            self.paint_pygments(text, lexer=self.markdown)
            return
        self._highlight_python_block(text, state)
