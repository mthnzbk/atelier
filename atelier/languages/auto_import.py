"""Import completion suggestions and import-statement completion without delaying LSP."""
import ast
import importlib.util
import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer, Signal

from atelier.languages.python_tools import COMMON, import_edits, parse_import_header
from atelier.projects.environments import clean_environment
from atelier.runtime.paths import worker_script


_MODULE_EXPORT_CACHE = {}


def _parse_module_exports(path):
    """Extract top-level classes, functions, and assignments from a .py/.pyi file via AST."""
    key = str(path)
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return []
    cached = _MODULE_EXPORT_CACHE.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        text = path.read_text(encoding='utf-8', errors='replace')
        tree = ast.parse(text)
    except (OSError, SyntaxError, ValueError):
        return []
    exports = {}
    all_names = None
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            exports[node.name] = 7
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            exports[node.name] = 3
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    if target.id == '__all__' and isinstance(node.value, (ast.List, ast.Tuple, ast.Set)):
                        all_names = [
                            elt.value for elt in node.value.elts
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                        ]
                    elif not target.id.startswith('_'):
                        exports.setdefault(target.id, 6)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if not node.target.id.startswith('_'):
                exports.setdefault(node.target.id, 6)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                name = alias.asname or alias.name
                if name != '*' and not name.startswith('_'):
                    exports.setdefault(name, 6)
    if all_names:
        rows = [(name, exports.get(name, 6)) for name in all_names if name]
    else:
        rows = [(name, kind) for name, kind in exports.items() if not name.startswith('_')]
    rows.sort(key=lambda item: item[0].lower())
    _MODULE_EXPORT_CACHE[key] = (mtime, rows)
    return rows


def detect_import_context(source, cursor_pos):
    """Detect whether cursor_pos is inside `from <mod> import ...` or `import ...`.

    Returns `('from', module_name, already_imported_set)` or `('import', '', already_imported_set)` or `None`.
    Handles both single-line (`from a import b, c`) and multi-line parenthesized imports.
    """
    before_cursor = source[:cursor_pos]
    line_start = before_cursor.rfind('\n') + 1
    current_line = before_cursor[line_start:]
    if '#' in current_line:
        return None

    # 1. Single-line `from <mod> import ...`
    m = re.match(r'^\s*from\s+(\.*[\w.]*)\s+import\s+(.*)$', current_line)
    if m:
        module, rest = m.group(1), m.group(2)
        if module:
            rest_clean = rest.lstrip('(')
            parts = [p.strip() for p in rest_clean.split(',')]
            already = {p.split()[0] for p in parts[:-1] if p.split()}
            return ('from', module, already)

    # 2. Single-line `import ...`
    m = re.match(r'^\s*import\s+(.*)$', current_line)
    if m:
        rest = m.group(1)
        parts = [p.strip() for p in rest.split(',')]
        already = {p.split()[0] for p in parts[:-1] if p.split()}
        return ('import', '', already)

    # 3. Multi-line parenthesized `from <mod> import (\n    A,\n    B`
    window = before_cursor[max(0, len(before_cursor) - 2000):]
    last_from = list(re.finditer(r'(?m)^\s*from\s+(\.*[\w.]*)\s+import\s*\(', window))
    if last_from:
        match = last_from[-1]
        tail = window[match.end():]
        if ')' not in tail and match.group(1):
            parts = [p.strip() for p in re.split(r'[,\n]', tail)]
            already = {p.split()[0] for p in parts[:-1] if p.split() and not p.startswith('#')}
            return ('from', match.group(1), already)

    return None


def _resolve_module_file(root, doc_path, module):
    """Find a .py or __init__.py file for `module` in project or stdlib without executing it."""
    if module.startswith('.'):
        dots = len(module) - len(module.lstrip('.'))
        rel_name = module.lstrip('.')
        base = doc_path.parent if doc_path else Path(root)
        for _ in range(max(0, dots - 1)):
            base = base.parent
        parts = rel_name.split('.') if rel_name else []
        candidate_dir = base.joinpath(*parts) if parts else base
        for p in (candidate_dir.with_suffix('.py'), candidate_dir / '__init__.py'):
            if p.is_file():
                return p
        return None

    parts = module.split('.')
    for base in (Path(root), Path(root) / 'src'):
        candidate = base.joinpath(*parts)
        for p in (candidate.with_suffix('.py'), candidate / '__init__.py'):
            if p.is_file():
                return p
    try:
        spec = importlib.util.find_spec(module)
        if spec and spec.origin and spec.origin.endswith(('.py', '.pyi')):
            path = Path(spec.origin)
            if path.is_file():
                return path
    except (ImportError, ValueError, AttributeError, OSError):
        pass
    return None


class AutoImportIndex(QProcess):
    loaded = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.requested = False
        self.rows = []
        self.finished.connect(self.load)
        self.timeout = QTimer(self, singleShot=True, interval=15000)
        self.timeout.timeout.connect(self.kill)

    def invalidate(self):
        self.requested = False
        self.rows = []

    def reset(self):
        self.invalidate()
        self.timeout.stop()
        if self.state() != QProcess.ProcessState.NotRunning:
            self.kill()
            self.waitForFinished(700)

    def load(self, code, *_):
        self.timeout.stop()
        if self.requested and code == 0:
            try:
                self.rows = json.loads(bytes(self.readAllStandardOutput()))
                self.loaded.emit()
            except ValueError:
                pass

    def _ensure_started(self):
        if not self.requested and self.state() == QProcess.ProcessState.NotRunning and self.window.interpreter:
            self.requested = True
            self.setProcessEnvironment(clean_environment())
            self.start(self.window.interpreter,
                       ['-I', '-u', str(worker_script('import_index.py')), str(self.window.root)])
            self.timeout.start()

    def import_context_suggestions(self, doc, editor, source, cursor_pos, prefix, ordinary):
        """Provide completions inside `from mod import a, <prefix>` and `import a, <prefix>`."""
        ctx = detect_import_context(source, cursor_pos)
        if ctx is None:
            return []
        kind_ctx, module, already = ctx
        self._ensure_started()
        ordinary_names = {item['label'].split('(')[0] for item in ordinary if 'label' in item}
        prefix_lower = prefix.lower()
        results = []

        if kind_ctx == 'from':
            candidates = {}
            for name, mod, kind in self.rows:
                if mod == module:
                    candidates.setdefault(name, kind)
            for name, stmt in COMMON.items():
                if stmt.startswith(f'from {module} import '):
                    candidates.setdefault(name, 7 if name[0].isupper() else 3)
            mod_file = _resolve_module_file(self.window.root, doc.path, module)
            if mod_file:
                for name, kind in _parse_module_exports(mod_file):
                    candidates.setdefault(name, kind)
            for name, kind in sorted(candidates.items(), key=lambda pair: (not pair[0].startswith(prefix), pair[0].lower())):
                if name in already or name in ordinary_names:
                    continue
                if prefix and prefix_lower not in name.lower():
                    continue
                results.append(dict(label=name, kind=kind, detail=f'{module}.{name}'))
                if len(results) >= 80:
                    break
        elif kind_ctx == 'import':
            modules = set(sys.stdlib_module_names)
            for _, mod, _ in self.rows:
                if mod:
                    modules.add(mod.split('.')[0])
                    modules.add(mod)
            for base in (Path(self.window.root), Path(self.window.root) / 'src'):
                if base.is_dir():
                    try:
                        for child in base.iterdir():
                            if child.is_file() and child.suffix == '.py' and child.stem.isidentifier():
                                modules.add(child.stem)
                            elif child.is_dir() and (child / '__init__.py').is_file() and child.name.isidentifier():
                                modules.add(child.name)
                    except OSError:
                        pass
            for mod in sorted(modules, key=lambda m: (not m.startswith(prefix), m.lower())):
                if mod.startswith('_') or mod in already or mod in ordinary_names:
                    continue
                if prefix and prefix_lower not in mod.lower():
                    continue
                results.append(dict(label=mod, kind=9, detail='modül'))
                if len(results) >= 80:
                    break
        return results

    def suggestions(self, doc, editor, before, prefix, ordinary):
        leading = before[:-len(prefix)] if prefix else before
        if (len(prefix) < 2 or leading.endswith('.') or
                re.match(r'\s*(?:from|import|def|class)\b', leading) or
                editor.textCursor().block().previous().userState() in (1, 2) or
                '#' in leading or any(leading.count(quote) % 2 for quote in ('"', "'"))):
            return []
        self._ensure_started()
        source = editor.toPlainText()
        lines = source.split('\n')
        # Exclude names already in local/imported scope, NOT auto-import items from ty
        in_scope = {
            item['label'].split('(')[0]
            for item in ordinary
            if 'label' in item and not item.get('additionalTextEdits')
        }
        in_scope.update(match[1] for match in re.finditer(r'^\s*(?:class|def)\s+(\w+)', source, re.MULTILINE))
        ordinary_auto = set()
        for item in ordinary:
            if 'label' in item and item.get('additionalTextEdits'):
                for edit in item['additionalTextEdits']:
                    match = re.match(r'^\s*(?:from\s+([\w.]+)\s+import\s+|import\s+([\w.]+))', edit.get('newText', ''))
                    if match:
                        ordinary_auto.add((item['label'].split('(')[0], match[1] or match[2]))
        choices = {}
        if doc.path and doc.path.is_relative_to(self.window.root):
            parts = doc.path.relative_to(self.window.root).with_suffix('').parts
            own_module = '.'.join(parts[:-1] if parts[-1] == '__init__' else parts)
        else:
            own_module = ''
        for name, module, kind in self.rows:
            if name.startswith(prefix) and name not in in_scope and module != own_module:
                if (name, module) not in ordinary_auto:
                    choices.setdefault((name, f'from {module} import {name}'), kind)
        for name, statement in COMMON.items():
            if name.startswith(prefix) and name not in in_scope:
                mod = statement.split()[1]
                if (name, mod) not in ordinary_auto:
                    kind = 7 if name[0].isupper() and not statement.startswith('from typing import ') else 0
                    choices[(name, statement)] = kind
        result = []
        source_lines = {text.strip() for text in lines}
        parsed = parse_import_header(source)
        for (name, statement), kind in sorted(choices.items(), key=lambda row: (row[0][0] != prefix, row[0])):
            if statement in source_lines:
                continue
            edits = import_edits(source, statement, parsed=parsed)
            if not edits:
                continue
            result.append(dict(label=name, kind=kind, detail=statement, _import_module=statement.split()[1],
                               additionalTextEdits=edits))
            if len(result) == 30:
                break
        return result
