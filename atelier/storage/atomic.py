"""Atomic file write helper with fsync, permission preservation, and Windows lock retries."""
import os
import shutil
import time
import uuid
from pathlib import Path


def atomic_write_bytes(target, payload, *, verify_unchanged=None, stat_provider=None):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f'{target.name}.{uuid.uuid4().hex}.tmp')
    existing_mode = None
    if os.name != 'nt':
        try:
            existing_mode = target.stat().st_mode
        except OSError:
            existing_mode = None
    try:
        with temporary.open('wb') as handle:
            handle.write(payload)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        if existing_mode is not None:
            try:
                os.chmod(temporary, existing_mode)
            except OSError:
                pass
        if verify_unchanged is not None:
            verify_unchanged()
        expected = stat_provider(target) if stat_provider else None
        for delay in (0.015, 0.035, 0.070, 0.120, None):
            try:
                os.replace(temporary, target)
                break
            except OSError as error:
                if os.name != 'nt' or getattr(error, 'winerror', None) not in (5, 32, 33) or delay is None:
                    raise
                time.sleep(delay)
                if stat_provider and stat_provider(target) != expected:
                    raise OSError(
                        'Dosya kayıt sırasında dışarıda değişti; yerel içerik korunuyor.') from error
    finally:
        if temporary.exists():
            try:
                temporary.unlink()
            except OSError:
                pass


def atomic_write_text(target, text, encoding='utf-8'):
    atomic_write_bytes(target, text.encode(encoding))


def preserve_mode(source, target):
    if os.name != 'nt' and Path(source).exists():
        try:
            shutil.copymode(source, target)
        except OSError:
            pass
