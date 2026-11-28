"""Python completion context and ordering for partially written code."""
import ast
from collections import Counter
from io import StringIO
import tokenize


MARKER = '__atelier_completion_position__'


def completion_tree(source, start, end):
    text = source[:start] + MARKER + source[end:]
    try:
        return ast.parse(text)
    except SyntaxError:
        pass
    text = source[:start] + MARKER
    brackets = []
    try:
        for token in tokenize.generate_tokens(StringIO(text).readline):
            if token.type == tokenize.OP:
                if token.string in ('(', '[', '{'):
                    brackets.append(token.string)
                elif token.string in (')', ']', '}') and brackets:
                    brackets.pop()
    except (tokenize.TokenError, IndentationError):
        pass
    closing = ''.join({'(': ')', '[': ']', '{': '}'}[value] for value in reversed(brackets))
    for suffix in (closing, closing + ':\n    pass'):
        try:
            return ast.parse(text + suffix)
        except SyntaxError:
            continue
    return None


def contains_marker(node):
    return any(isinstance(child, ast.Name) and child.id == MARKER for child in ast.walk(node))


def is_type_context(source, start, end):
    tree = completion_tree(source, start, end)
    if tree is None:
        return False
    for node in ast.walk(tree):
        annotation = getattr(node, 'annotation', None)
        if annotation is not None and contains_marker(annotation):
            return True
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns and contains_marker(node.returns):
                return True
        if isinstance(node, ast.ClassDef) and any(contains_marker(base) for base in node.bases):
            return True
    return False


class Bindings(ast.NodeVisitor):
    def __init__(self):
        self.names = set()
        self.imported = set()

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Store):
            self.names.add(node.id)

    def visit_Import(self, node):
        self.imported.update(alias.asname or alias.name.split('.')[0] for alias in node.names)

    def visit_ImportFrom(self, node):
        self.imported.update(alias.asname or alias.name for alias in node.names)

    def visit_FunctionDef(self, node):
        self.names.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass


def rank_completions(items, source, start, end):
    tree = completion_tree(source, start, end)
    if tree is None:
        return sorted(items, key=lambda item: bool(item.get('additionalTextEdits')))
    scopes = [tree]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and contains_marker(node):
            scopes.append(node)
    bindings = []
    for scope in scopes:
        visitor = Bindings()
        body = scope.body if isinstance(scope.body, list) else [scope.body]
        for node in body:
            visitor.visit(node)
        if hasattr(scope, 'args'):
            visitor.names.update(arg.arg for arg in ast.walk(scope.args) if isinstance(arg, ast.arg))
        bindings.append(visitor)
    usage = Counter(node.id for node in ast.walk(tree) if isinstance(node, ast.Name)
                    and isinstance(node.ctx, ast.Load) and node.id != MARKER)
    imported = set().union(*(binding.imported for binding in bindings))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)

    prefix = source[start:end]
    prefix_lower = prefix.lower()

    def priority(item):
        name = (item.get('filterText') or item['label']).split('(')[0].strip()
        if prefix:
            if name == prefix:
                match_rank = 0
            elif name.startswith(prefix):
                match_rank = 1
            elif name.lower().startswith(prefix_lower):
                match_rank = 2
            elif prefix_lower in name.lower():
                match_rank = 3
            else:
                match_rank = 4
        else:
            match_rank = 0
        autoimport = bool(item.get('additionalTextEdits'))
        scope = next((index for index, binding in enumerate(reversed(bindings))
                      if name in binding.names), len(bindings))
        if name in imported:
            scope = min(scope, len(bindings))
        elif scope == len(bindings):
            scope += 1
        module = item.get('_import_module', '')
        known_module = any(module == used or module.startswith(used + '.') for used in modules)
        return autoimport, match_rank, scope, not known_module if autoimport else False, -usage[name], item.get('sortText') or name.lower()

    return sorted(items, key=priority)
