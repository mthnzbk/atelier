import ast
import builtins
import os
import sys
from pathlib import Path
from atelier.projects.scan import IGNORED

_BUILTINS = frozenset(dir(builtins)) | {'__file__', '__name__', '__doc__', '__package__', '__spec__', '__annotations__'}


def _undefined_names(tree, line=None):
    """Find referenced names not bound in any enclosing scope (zero-dependency AST check)."""
    missing = set()

    def collect_scope_defs(nodes):
        bound = set()
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(node.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    bound.add((alias.asname or alias.name).split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name != '*':
                        bound.add(alias.asname or alias.name)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                bound.update(node.names)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler, ast.If, ast.While, ast.Match)):
                for child in ast.walk(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                        continue
                    if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                        bound.add(child.id)
                    elif isinstance(child, ast.ExceptHandler) and child.name:
                        bound.add(child.name)
        return bound

    def walk_node(node, env):
        if isinstance(node, ast.Module):
            inner = env | collect_scope_defs(node.body)
            for stmt in node.body:
                walk_node(stmt, inner)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                walk_node(dec, env)
            for default in (*node.args.defaults, *node.args.kw_defaults):
                if default is not None:
                    walk_node(default, env)
            for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs,
                        *(a for a in (node.args.vararg, node.args.kwarg) if a)):
                if arg.annotation is not None:
                    walk_node(arg.annotation, env)
            if node.returns is not None:
                walk_node(node.returns, env)
            params = {arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg)}
            inner = env | params | collect_scope_defs(node.body)
            for stmt in node.body:
                walk_node(stmt, inner)
        elif isinstance(node, ast.ClassDef):
            for dec in node.decorator_list:
                walk_node(dec, env)
            for base in node.bases:
                walk_node(base, env)
            for kw in node.keywords:
                walk_node(kw.value, env)
            inner = env | collect_scope_defs(node.body)
            for stmt in node.body:
                walk_node(stmt, inner)
        elif isinstance(node, ast.Lambda):
            params = {arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg)}
            walk_node(node.body, env | params)
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = set(env)
            for gen in node.generators:
                walk_node(gen.iter, inner)
                for target in ast.walk(gen.target):
                    if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store):
                        inner.add(target.id)
                for cond in gen.ifs:
                    walk_node(cond, inner)
            if isinstance(node, ast.DictComp):
                walk_node(node.key, inner)
                walk_node(node.value, inner)
            else:
                walk_node(node.elt, inner)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if node.id not in env and (line is None or node.lineno == line + 1):
                missing.add(node.id)
        else:
            for child in ast.iter_child_nodes(node):
                walk_node(child, env)

    walk_node(tree, set(_BUILTINS))
    return missing

COMMON={'Path':'from pathlib import Path','PurePath':'from pathlib import PurePath','datetime':'from datetime import datetime',
        'date':'from datetime import date','timedelta':'from datetime import timedelta','dataclass':'from dataclasses import dataclass',
        'Counter':'from collections import Counter','defaultdict':'from collections import defaultdict','deque':'from collections import deque',
        'Optional':'from typing import Optional','Any':'from typing import Any','Callable':'from typing import Callable',
        'json':'import json','os':'import os','sys':'import sys','re':'import re','math':'import math','time':'import time',
        'subprocess':'import subprocess','shutil':'import shutil','threading':'import threading','asyncio':'import asyncio'}
COMMON.update({name: f'from typing import {name}' for name in (
    'List', 'Dict', 'Tuple', 'Set', 'FrozenSet', 'Union', 'Iterable', 'Iterator',
    'Sequence', 'Mapping', 'MutableMapping', 'Generator', 'Type', 'TypeVar',
    'Literal', 'Protocol', 'TypedDict', 'Final', 'ClassVar', 'Generic', 'Self',
    'Awaitable', 'Coroutine', 'NamedTuple', 'NoReturn', 'TYPE_CHECKING',
)})


def missing_imports(root,source,name=None,line=None):
    tree=ast.parse(source)
    missing=_undefined_names(tree, line=line)
    if name is not None:
        missing.intersection_update({name})
    if not missing:
        return []
    candidates={(name,COMMON[name]) for name in missing if name in COMMON}
    candidates.update((name,'import '+name) for name in missing if name in sys.stdlib_module_names)
    count=0
    for folder,dirs,files in os.walk(root):
        dirs[:]=[name for name in dirs if name not in IGNORED and not Path(folder,name).is_symlink()]
        for name in files:
            if not name.endswith('.py'):continue
            path=Path(folder,name);count+=1
            if count>3000:return sorted(candidates)
            try:
                if path.is_symlink() or path.stat().st_size>1_000_000:continue
                parts=list(path.relative_to(root).with_suffix('').parts)
                if parts[-1]=='__init__':parts.pop()
                if not parts or not all(part.isidentifier() for part in parts):continue
                module='.'.join(parts)
                if parts[-1] in missing:candidates.add((parts[-1],('from '+'.'.join(parts[:-1])+' import '+parts[-1]) if len(parts)>1 else 'import '+module))
                body=ast.parse(path.read_text(encoding='utf-8')).body
                for node in body:
                    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.name in missing:
                        candidates.add((node.name,f'from {module} import {node.name}'))
            except (OSError,UnicodeError,SyntaxError):continue
    return sorted(candidates)


def import_insertion_line(source, tree=None):
    tree = ast.parse(source) if tree is None else tree
    lines = source.splitlines(True)
    position=tree.body[0].lineno-1 if tree.body else len(lines)
    for index,node in enumerate(tree.body):
        if index==0 and isinstance(node,ast.Expr) and isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):
            position=node.end_lineno;continue
        if isinstance(node,ast.ImportFrom) and node.module=='__future__':position=node.end_lineno;continue
        break
    return position


def insert_import(source,statement):
    lines = source.splitlines(True)
    changes = []
    for edit in import_edits(source, statement):
        region = edit['range']
        offsets = []
        for position in (region['start'], region['end']):
            line, column = position['line'], position['character']
            prefix = lines[line].encode('utf-16-le')[:column * 2].decode('utf-16-le') if line < len(lines) else ''
            offsets.append(sum(map(len, lines[:line])) + len(prefix))
        changes.append((*offsets, edit['newText']))
    for start, end, value in sorted(changes, reverse=True):
        source = source[:start] + value + source[end:]
    return source


def parse_import_header(source):
    """Keep the valid prefix when the user is still writing a statement."""
    fragment = source
    while True:
        try:
            tree = ast.parse(fragment)
            return tree, fragment
        except SyntaxError as error:
            shorter = ''.join(fragment.splitlines(True)[:max(0, (error.lineno or 1) - 1)])
            if shorter == fragment:
                shorter = ''
            fragment = shorter


def import_edits(source, statement, *, parsed=None):
    """Return insertions which preserve comments and existing import formatting."""
    requested = ast.parse(statement).body[0]
    lines = source.splitlines(True)
    tree, fragment = parsed if parsed is not None else parse_import_header(source)

    def insertion(line, column, text):
        position = {'line': line, 'character': column}
        return {'range': {'start': position, 'end': position}, 'newText': text}

    def column(node):
        text = lines[node.end_lineno - 1].encode('utf-8')[:node.end_col_offset].decode('utf-8')
        return len(text.encode('utf-16-le')) // 2

    for node in tree.body:
        if isinstance(node, type(requested)) and ast.dump(node, include_attributes=False) == ast.dump(requested, include_attributes=False):
            return []
        if isinstance(requested, ast.Import) and isinstance(node, ast.Import):
            aliases = {(alias.name, alias.asname) for alias in node.names}
            if all((alias.name, alias.asname) in aliases for alias in requested.names):
                return []
        if (isinstance(requested, ast.ImportFrom) and isinstance(node, ast.ImportFrom)
                and node.module == requested.module and node.level == requested.level
                and all(alias.name != '*' for alias in node.names)):
            aliases = {(alias.name, alias.asname) for alias in node.names}
            missing = [alias for alias in requested.names if (alias.name, alias.asname) not in aliases]
            if not missing:
                return []
            names = ', '.join(alias.name + (f' as {alias.asname}' if alias.asname else '') for alias in missing)
            last = node.names[-1]
            closing_line = lines[node.end_lineno - 1]
            if node.lineno != node.end_lineno and closing_line.lstrip().startswith(')'):
                first = node.names[0]
                indentation = lines[first.lineno - 1][:first.col_offset]
                if indentation.strip():
                    indentation = closing_line[:len(closing_line) - len(closing_line.lstrip())] + '    '
                between = ''.join(lines[last.end_lineno - 1:node.end_lineno - 1])
                between = between[len(lines[last.end_lineno - 1].encode('utf-8')[:last.end_col_offset].decode('utf-8')):]
                changes = []
                if not between.lstrip().startswith(','):
                    changes.append(insertion(last.end_lineno - 1, column(last), ','))
                changes.append(insertion(node.end_lineno - 1, 0, f'{indentation}{names},\n'))
                return changes
            return [insertion(last.end_lineno - 1, column(last), ', ' + names)]
    line = import_insertion_line(fragment, tree)
    prefix = '\n' if line == len(lines) and lines and not lines[-1].endswith('\n') else ''
    return [insertion(line, 0, prefix + statement + '\n')]


def code_changes(root,path,kind,name=None,start=0,end=0):
    from atelier.languages.rope_project import DirectoryProject
    from rope.refactor.extract import ExtractMethod,ExtractVariable
    from rope.refactor.importutils import ImportOrganizer
    project=DirectoryProject(str(root),ropefolder=None)
    try:
        resource=project.get_resource(Path(path).relative_to(root).as_posix())
        changes=ImportOrganizer(project).organize_imports(resource) if kind=='imports' else \
            (ExtractMethod if kind=='method' else ExtractVariable)(project,resource,start,end).get_changes(name)
        return project,changes
    except Exception:project.close();raise
