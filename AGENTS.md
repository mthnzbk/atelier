# Repository Guidelines

## Project Structure & Module Organization

Atelier is a fast, lightweight PySide6 Python editor. `main.pyw` starts the GUI or a compiled worker process.

- `atelier/app/window.py` composes window features from `atelier/app/features/`.
- `atelier/editor/`, `atelier/languages/`, and `atelier/ui/` contain editing (native fast Python `QSyntaxHighlighter`, multi-cursor, folding, minimap), language services (`ty server` LSP + `ruff` formatting/linting + auto-import), and UI widgets (rich completion popup, Welcome view, New Project Wizard, SVG icons, Gece/Açık themes).
- `atelier/projects/`, `storage/`, `search/`, and `git/` manage project templates/environments, atomic storage/sessions, search, and lightweight Git operations.
- `atelier/runtime/` and `atelier/workers/` handle subprocesses. Debugger and terminal have dedicated packages (`atelier/debugger/`, `atelier/terminal/`).
- `atelier/assets/` contains the application logo and form indicator SVGs. `tests/` holds unit & integration tests, `examples/` sample projects, and `docs/` verification notes.
- `build_nuitka.py` builds the Windows x64 distribution (bundling `ty` and `ruff` binaries under `support/bin/`).

## Build, Test, and Development Commands

Use CPython 3.12+ for development (CPython 3.12 for the MinGW64 build path). Run commands from the repository root in an activated virtual environment.

```powershell
python -m pip install -r requirements.txt
pythonw main.pyw
python -m pyflakes atelier tests tools main.pyw build_nuitka.py
python -m unittest discover -s tests -t . -v
```

To prepare Windows x64 releases:

```powershell
python -m pip install -r requirements-build.txt
python build_nuitka.py --dry-run
python build_nuitka.py --release --compiler mingw64
```

The default compiler uses Visual Studio C++ Build Tools and Windows SDK. Release ZIPs appear under `dist/`.

## Coding Style & Naming Conventions

Use four-space indentation, `snake_case` functions and modules, `PascalCase` classes, and `UPPER_CASE` constants. Follow nearby APIs and reuse existing document, worker, and import-edit helpers. Ruff supplies Python formatting and import sorting. Keep formatting changes focused.

Keep blocking work outside the Qt event loop. Stop timers and subprocesses when their owning window or project closes. Keep startup lazy (`pyte`, `markdown`, and non-Python `Pygments` lexers must not be imported at startup).

## Testing Guidelines

Repository tests use `unittest` and QtTest. Name files `test_*.py` and methods `test_<behavior>`. Run relevant tests first, for example:

```powershell
python -m unittest -v tests.test_new_features tests.test_bug_fixes
```

Use temporary projects and isolated QSettings profiles. Integration tests exercise real `ty server` LSP, Git, debugger, and terminal processes. Windows terminal checks require ConPTY access. Verify UI changes in both `Gece` and `Açık` themes.

## Commit & Pull Request Guidelines

History uses short imperative subjects such as “Offer quick fixes for missing typing imports.” Keep commits focused and describe behavior. PR descriptions should explain the change and validation, link relevant issues, and include screenshots for visual changes. Keep commits local unless publishing is explicitly requested.

## Configuration & Project Trust

Respect project trust before launching project tools. Use `ATELIER_SETTINGS_FILE` for an isolated INI profile. Resolve assets and tool/worker paths through `atelier/runtime/paths.py`. Keep environments, credentials, caches, and build outputs outside commits.
