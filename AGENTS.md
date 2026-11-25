# Repository Guidelines

## Project Structure & Module Organization

Atelier is a PySide6 Python editor. `main.py` starts the GUI or a compiled worker process.

- `atelier/app/window.py` composes window features from `atelier/app/features/`.
- `atelier/editor/`, `atelier/languages/`, and `atelier/ui/` contain editing, language services, and dialogs.
- `atelier/projects/`, `storage/`, `search/`, and `git/` manage project operations.
- `atelier/runtime/` and `atelier/workers/` handle subprocesses. Debugger, terminal, and test-panel code have dedicated packages.
- `atelier/assets/` contains icons. `tests/` holds integration tests, `examples/` sample projects, and `docs/` verification notes.
- `build_nuitka.py` builds the current Windows distribution. `tools/` also contains legacy installer utilities.

## Build, Test, and Development Commands

Use CPython 3.12 for development and the MinGW64 build path. Run commands from the repository root in an activated virtual environment.

```powershell
python -m pip install -r requirements.txt
python main.py
python -m pyflakes atelier tests tools main.py build_nuitka.py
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

Use four-space indentation, `snake_case` functions and modules, `PascalCase` classes, and `UPPER_CASE` constants. Follow nearby APIs and reuse existing document, worker, and import-edit helpers. Autopep8 supplies Python formatting. Keep formatting changes focused.

Keep blocking work outside the Qt event loop. Stop timers and subprocesses when their owning window or project closes.

## Testing Guidelines

Repository tests use `unittest` and QtTest. Name files `test_*.py` and methods `test_<behavior>`. Run relevant tests first, for example:

```powershell
python -m unittest -v tests.test_application
```

Use temporary projects and isolated QSettings profiles. Integration tests exercise real LSP, Git, and terminal processes. Windows terminal checks require ConPTY access. Verify UI changes in both themes.

## Commit & Pull Request Guidelines

History uses short imperative subjects such as “Offer quick fixes for missing typing imports.” Keep commits focused and describe behavior. PR descriptions should explain the change and validation, link relevant issues, and include screenshots for visual changes. Keep commits local unless publishing is explicitly requested.

## Configuration & Project Trust

Respect project trust before launching project tools. Use `ATELIER_SETTINGS_FILE` for an isolated INI profile. Resolve assets and worker paths through `atelier/runtime/paths.py`. Keep environments, credentials, caches, and build outputs outside commits.
