"""Build Atelier for Windows x64 or Linux x64 with Nuitka and package its tools."""

import argparse
from importlib.metadata import distribution
import os
from pathlib import Path
import platform
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

from atelier.version import APP_VERSION, NUMERIC_VERSION


PROJECT_ROOT = Path(__file__).resolve().parent
PYGMENTS_MODULES = (
    "lexers._mapping", "lexers.python", "lexers.markup", "lexers.data", "lexers.html",
    "lexers.css", "lexers.javascript", "lexers.configs", "lexers.sql",
)
TOOL_DISTRIBUTIONS = (
    "debugpy",
)


def is_windows():
    return sys.platform == "win32"


def exe_name():
    return "Atelier.exe" if is_windows() else "Atelier"


def release_name():
    if is_windows():
        return f"Atelier-{APP_VERSION}-windows-x64.zip"
    return f"Atelier-{APP_VERSION}-linux-x64.tar.gz"


def source_release_name():
    return f"Atelier-{APP_VERSION}-source.zip"


def entry_script():
    pyw = PROJECT_ROOT / "main.pyw"
    return pyw if pyw.is_file() else (PROJECT_ROOT / "main.py")


def compiler_command(output, compiler="msvc"):
    assets = PROJECT_ROOT / "atelier" / "assets"
    translations = PROJECT_ROOT / "atelier" / "translations"
    command = [
        sys.executable, "-m", "nuitka",
        "--mode=standalone",
        "--assume-yes-for-downloads",
        "--enable-plugin=pyside6",
        "--include-qt-plugins=sensible,imageformats,iconengines",
        "--noinclude-custom-mode=pygments:bytecode",
        *(f"--include-module=pygments.{name}" for name in PYGMENTS_MODULES),
        "--include-package=markdown.extensions",
        "--include-distribution-metadata=Markdown",
        f"--include-data-dir={assets}=atelier/assets",
        f"--include-data-dir={translations}=atelier/translations",
    ]
    if is_windows():
        toolchain = ["--mingw64"] if compiler == "mingw64" else ["--msvc=latest"]
        command.extend([
            f"--windows-icon-from-ico={output / 'atelier.ico'}",
            "--windows-console-mode=disable",
            *toolchain,
            "--product-name=Atelier",
            "--file-description=Atelier Python Studio",
            f"--file-version={NUMERIC_VERSION}",
            f"--product-version={NUMERIC_VERSION}",
        ])
    command.extend([
        f"--output-filename={exe_name()}",
        f"--output-dir={output}",
        str(entry_script()),
    ])
    return command


def write_windows_icon(target):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    image = QImage(str(PROJECT_ROOT / "atelier" / "assets" / "atelier-logo.png"))
    icon = image.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
    if not icon.save(str(target), "ICO"):
        raise RuntimeError("Windows uygulama simgesi oluşturulamadı.")


def stage_support(bundle):
    from atelier.runtime.paths import find_tool_binary
    support = bundle / "support"
    support.mkdir()
    for name in ("python_tool.py", "import_index.py"):
        shutil.copyfile(PROJECT_ROOT / "atelier" / "workers" / name, support / name)
    bin_dir = support / "bin"
    bin_dir.mkdir()
    for tool in ("ty", "ruff"):
        binary = find_tool_binary(tool)
        if binary and Path(binary).is_file():
            dst = bin_dir / Path(binary).name
            shutil.copy2(binary, dst)
            if not is_windows():
                os.chmod(dst, dst.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            print(f"Bundled {tool}: {dst}", flush=True)
        else:
            print(f"Warning: {tool} binary not found; skipping bundle.", flush=True)
    for name in TOOL_DISTRIBUTIONS:
        package = distribution(name)
        for entry in package.files or ():
            if (entry.is_absolute() or ".." in entry.parts or "__pycache__" in entry.parts
                    or entry.suffix in {".pyc", ".pyd", ".dll", ".so", ".dylib", ".exe"}):
                continue
            source = package.locate_file(entry)
            if source.is_file():
                target = support / "vendor" / entry
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)


def build(output, compiler="msvc"):
    if not (is_windows() or sys.platform.startswith("linux")):
        raise SystemExit("Bu build betiği Windows x64 veya Linux x64 CPython gerektirir.")
    if struct.calcsize("P") != 8 or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("Bu build betiği 64-bit x86_64 CPython gerektirir.")
    if sys.version_info < (3, 12):
        raise SystemExit("Bu build betiği CPython 3.12 veya üzerini gerektirir.")
    if is_windows() and compiler == "mingw64" and sys.version_info[:2] != (3, 12):
        raise SystemExit("MinGW64 seçeneği CPython 3.12 gerektirir.")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / "Atelier"
    if destination.exists():
        raise SystemExit(f"{destination} zaten var. Farklı bir --output-dir seçin.")
    with tempfile.TemporaryDirectory(prefix=".atelier-nuitka-", dir=output) as directory:
        staging = Path(directory)
        if is_windows():
            write_windows_icon(staging / "atelier.ico")
        subprocess.run(compiler_command(staging, compiler), cwd=PROJECT_ROOT, check=True)
        binary_name = exe_name()
        bundles = [folder for folder in staging.glob("*.dist") if (folder / binary_name).is_file()]
        if len(bundles) != 1:
            raise RuntimeError(f"Nuitka çıktı klasöründe {binary_name} bulunamadı.")
        bundle = bundles[0]
        stage_support(bundle)
        if not bundle.resolve().is_relative_to(output) or not destination.resolve().is_relative_to(output):
            raise RuntimeError("Dağıtım yolları çıktı klasörünün dışında.")
        bundle.rename(destination)
    return destination / exe_name()


def build_release(output, compiler="msvc"):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive_name = release_name()
    destination = output / archive_name
    if destination.exists():
        raise SystemExit(f"{destination} zaten var. Farklı bir --output-dir seçin.")
    with tempfile.TemporaryDirectory(prefix=".atelier-release-", dir=output) as directory:
        staging = Path(directory)
        bundle = build(staging, compiler).parent
        archive = staging / archive_name
        if is_windows():
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
                for file in sorted(bundle.rglob("*")):
                    relative_path = file.relative_to(staging)
                    if file.is_file() and "__pycache__" not in relative_path.parts:
                        zipped.write(file, relative_path)
        else:
            def _filter(info):
                if "__pycache__" in Path(info.name).parts:
                    return None
                return info

            with tarfile.open(archive, "w:gz") as tar:
                tar.add(bundle, arcname="Atelier", filter=_filter)
        archive.rename(destination)
    return destination


def build_source_archive(output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = output / source_release_name()
    if destination.exists():
        destination.unlink()
    subprocess.run(
        ["git", "archive", "--format=zip", f"--prefix=Atelier-{APP_VERSION}/", "-o", str(destination), "HEAD"],
        cwd=PROJECT_ROOT,
        check=True,
    )
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "dist")
    parser.add_argument("--compiler", choices=("msvc", "mingw64"), default="msvc")
    parser.add_argument("--release", action="store_true",
                        help="Sürümlü Windows (.zip) veya Linux (.tar.gz) dağıtım arşivini oluştur.")
    parser.add_argument("--source-archive", action="store_true",
                        help="Git HEAD üzerinden sürümlü kaynak kod ZIP arşivini oluştur.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Yalnızca derleme komutunu ve çıktı yolunu göster.")
    args = parser.parse_args()
    if args.source_archive:
        print(build_source_archive(args.output_dir))
    elif args.dry_run:
        print(subprocess.list2cmdline(
            compiler_command(args.output_dir.resolve() / ".nuitka-stage", args.compiler)))
        destination = args.output_dir.resolve()
        print(destination / release_name() if args.release else destination / "Atelier" / exe_name())
    else:
        command = build_release if args.release else build
        print(command(args.output_dir, args.compiler))


if __name__ == "__main__":
    main()
