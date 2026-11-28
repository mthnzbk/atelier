import os
import shutil
import sys
from pathlib import Path


def compiled():
    return '__compiled__' in globals()


def application_root():
    if compiled():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def asset_path(name):
    return application_root() / 'atelier' / 'assets' / name


def translations_path(name=''):
    base = application_root() / 'atelier' / 'translations'
    return base / name if name else base


def worker_script(name):
    if compiled():
        return application_root() / 'support' / name
    return application_root() / 'atelier' / 'workers' / name


def worker_command(kind, *args):
    if compiled():
        return str(Path(sys.executable).resolve()), ['--atelier-worker', kind, *args]
    return runtime_python(), ['-u', str(worker_script('entry.py')), kind, *args]


def find_tool_binary(name, interpreter=''):
    """Locate a standalone CLI tool such as `ty` or `ruff` across bundle, envs, and PATH."""
    exe = f'{name}.exe' if os.name == 'nt' else name
    candidates = []
    if compiled():
        candidates.extend([
            application_root() / 'support' / 'bin' / exe,
            application_root() / 'support' / exe,
        ])
    for python_path in (interpreter, runtime_python()):
        if not python_path:
            continue
        folder = Path(python_path).parent
        candidates.extend([
            folder / exe,
            folder / 'Scripts' / exe,
            folder / 'bin' / exe,
        ])
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return shutil.which(name) or ''


def find_tool_command(name, interpreter='', extra_args=()):
    """Return `(program, args)` to execute a CLI tool (`ty` or `ruff`)."""
    binary = find_tool_binary(name, interpreter)
    if binary:
        return binary, list(extra_args)
    if not compiled():
        python = runtime_python() or interpreter
        if python:
            return python, ['-m', name, *extra_args]
    return name, list(extra_args)


def python_tool_arguments(kind):
    if compiled():
        return ['-I', '-u', str(application_root() / 'support' / 'python_tool.py'), kind]
    return ['-m', {'debug': 'debugpy.adapter'}[kind]]


def python_tool_command(kind, interpreter):
    if kind == 'lsp':
        return find_tool_command('ty', interpreter, ('server',))
    return (interpreter if compiled() else runtime_python()), python_tool_arguments(kind)


def runtime_python():
    if compiled():
        return ''
    executable = Path(sys.executable)
    if executable.name.lower() == 'pythonw.exe' and executable.with_name('python.exe').exists():
        executable = executable.with_name('python.exe')
    return str(executable)
