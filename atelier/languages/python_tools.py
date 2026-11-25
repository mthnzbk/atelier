import ast,os,sys
from pathlib import Path
from pyflakes.checker import Checker
from atelier.projects.scan import IGNORED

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
    missing={message.message_args[0] for message in Checker(tree).messages
             if message.__class__.__name__=='UndefinedName'
             and (line is None or message.lineno == line + 1)}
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
