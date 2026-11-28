"""Offline checks for lightweight Python environment selection and .venv creation."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest

from PySide6.QtCore import QProcess, QSettings
import tests.test_application as base
from atelier.projects.environments import PythonEnvironmentDialog, environment_python, discover_pythons


class V8Integration(unittest.TestCase):
    setUpClass = classmethod(base.StudioIntegration.setUpClass.__func__)
    setUp = base.StudioIntegration.setUp
    tearDown = base.StudioIntegration.tearDown
    wait = base.StudioIntegration.wait
    file = base.StudioIntegration.file

    def idle(self, dialog):
        try:
            self.wait(lambda: dialog.operation is None, timeout=45)
        except AssertionError:
            self.fail(
                f'Operation: {dialog.operation}; state: {dialog.process.state()}; '
                f'status: {dialog.status.text()}\n{dialog.log.toPlainText()}'
            )

    def test_environment_creation_and_selection(self):
        w = self.window
        dialog = PythonEnvironmentDialog(w)
        dialog.show()
        try:
            self.idle(dialog)
            self.assertIsNotNone(dialog.metadata, dialog.log.toPlainText())
            target = self.root / '.venv'
            dialog.venv_path.setText(str(target))
            dialog.create_environment()
            self.idle(dialog)
            python = str(environment_python(target))
            self.assertEqual(python, dialog.python, dialog.log.toPlainText())
            self.assertTrue((target / '.gitignore').is_file())
            self.assertNotEqual(dialog.metadata['base'], dialog.metadata['prefix'])
            self.assertIn(python, discover_pythons(self.root, w.interpreter))
            from atelier.projects.settings import ProjectSettings
            fresh = QSettings(str(self.root / 'fresh.ini'), QSettings.Format.IniFormat)
            self.assertEqual(python, ProjectSettings(fresh).load(self.root, 'fallback')['interpreter'])
            old = w.lsp
            dialog.use_environment()
            self.assertIsNot(old, w.lsp)
            self.wait(lambda: w.lsp.initialized)
            self.assertEqual(python, w.interpreter)
            self.assertEqual(python, w.project_profiles.load(self.root, '')['interpreter'])
            self.assertNotEqual(python, w.project_profiles.load(self.root / 'other', 'fallback')['interpreter'])
            self.file('identity.py', 'import sys\nprint("ENV_PREFIX=" + sys.prefix)\n')
            w.run_file()
            self.wait(lambda: 'ENV_PREFIX=' in w.output.toPlainText())
            self.wait(lambda: w.runner.state() == QProcess.ProcessState.NotRunning)
            self.assertIn(str(target), w.output.toPlainText())
            dialog.create_environment()  # Must never overwrite an existing directory.
            self.assertIsNone(dialog.operation)
            self.assertIn('zaten var', self.messages[-1])
        finally:
            self.idle(dialog)
            dialog.reject()

    def test_failure_and_cancellation(self):
        dialog = PythonEnvironmentDialog(self.window)
        try:
            self.idle(dialog)
            dialog.start(['-c', 'import time; time.sleep(20)'], 'check')
            self.wait(lambda: dialog.process.state() == QProcess.ProcessState.Running)
            dialog.cancel()
            self.idle(dialog)
            self.assertIn('durduruldu', dialog.status.text())
            self.assertTrue(dialog.environments.isEnabled())
            dialog.start(['-c', 'raise SystemExit(3)'], 'check')
            self.idle(dialog)
            self.assertIn('başarısız', dialog.status.text())
            self.assertTrue(dialog.environments.isEnabled())
            dialog.start(['-c', 'print(1)'], 'check', str(self.root / 'missing-python'))
            self.idle(dialog)
            self.assertIn('başarısız', dialog.status.text())
        finally:
            dialog.reject()


if __name__ == '__main__':
    unittest.main()
