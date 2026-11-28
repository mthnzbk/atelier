"""Terminate process trees cleanly across Windows and POSIX."""
import os
import signal
import subprocess


def kill_process_tree(pid):
    if not pid or pid <= 0:
        return
    if os.name == 'nt':
        try:
            subprocess.run(
                ['taskkill', '/PID', str(pid), '/T', '/F'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def kill_qprocess(process, wait_ms=500):
    if process is None:
        return
    try:
        pid = process.processId()
        if pid:
            kill_process_tree(pid)
        process.kill()
        if wait_ms:
            process.waitForFinished(wait_ms)
    except RuntimeError:
        pass
