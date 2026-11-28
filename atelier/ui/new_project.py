"""PyCharm-style New Project Wizard dialog."""
import shutil
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
    QPushButton, QSpinBox, QSplitter, QVBoxLayout, QWidget,
)

from atelier.projects.environments import (
    clean_environment, discover_pythons, environment_python, valid_python_path,
)
from atelier.projects.templates import TEMPLATES, scaffold_project
from atelier.runtime.process_tree import kill_qprocess
from atelier.ui.icons import icon
from atelier.i18n import tr


class NewProjectDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.created_root = None
        self.created_entry = None
        self.created_interpreter = ''
        self.steps = []
        self.step_index = 0
        self.busy = False
        self.cancelled = False

        self.setWindowTitle(tr('Yeni Proje Oluştur'))
        self.resize(900, 580)
        self.process = QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_output)
        self.process.finished.connect(self._step_finished)
        self.process.errorOccurred.connect(self._step_error)

        root_layout = QVBoxLayout(self)
        split = QSplitter()
        root_layout.addWidget(split, 1)

        # Left pane: Template picker (PyCharm style)
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 6, 0)
        left_title = QLabel(tr('Proje Türü'))
        left_title.setStyleSheet('font-weight: 600; font-size: 13px;')
        left_layout.addWidget(left_title)
        self.template_list = QListWidget()
        self.template_list.setIconSize(QSize(20, 20))
        self.template_list.setMinimumWidth(250)
        for template in TEMPLATES:
            item = QListWidgetItem(icon(template.icon_key), f'{template.name}\n{template.subtitle}')
            item.setData(Qt.ItemDataRole.UserRole, template)
            item.setSizeHint(QSize(235, 48))
            self.template_list.addItem(item)
        left_layout.addWidget(self.template_list, 1)
        split.addWidget(left)

        # Right pane: Configuration & environment
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 0, 0, 0)
        self.header_title = QLabel()
        self.header_title.setStyleSheet('font-size: 16px; font-weight: 700;')
        self.header_desc = QLabel()
        self.header_desc.setWordWrap(True)
        right_layout.addWidget(self.header_title)
        right_layout.addWidget(self.header_desc)

        location_box = QGroupBox(tr('Proje Konumu'))
        loc_form = QFormLayout(location_box)
        self.name_edit = QLineEdit('yeni_proje')
        self.name_edit.textChanged.connect(self._update_preview)
        loc_form.addRow(tr('Proje adı'), self.name_edit)
        base_row = QHBoxLayout()
        default_parent = window.root.parent if window.root.parent.is_dir() else Path.home()
        self.location_edit = QLineEdit(str(default_parent))
        self.location_edit.textChanged.connect(self._update_preview)
        base_row.addWidget(self.location_edit, 1)
        self.browse_button = QPushButton(tr('Gözat…'))
        self.browse_button.clicked.connect(self._browse_location)
        base_row.addWidget(self.browse_button)
        loc_form.addRow(tr('Üst klasör'), base_row)
        self.full_path_label = QLabel()
        self.full_path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.full_path_label.setWordWrap(True)
        loc_form.addRow(tr('Oluşturulacak klasör'), self.full_path_label)
        right_layout.addWidget(location_box)

        self.options_box = QGroupBox(tr('Şablon Ayarları'))
        opt_form = QFormLayout(self.options_box)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(8000)
        self.port_spin.setMaximumWidth(115)
        self.port_label = QLabel(tr('Geliştirme portu'))
        opt_form.addRow(self.port_label, self.port_spin)
        self.crud_check = QCheckBox(tr('Örnek CRUD router ve Pydantic şemaları oluştur'))
        self.crud_check.setChecked(True)
        opt_form.addRow(self.crud_check)
        self.src_layout_check = QCheckBox(tr('src/ paket yerleşimi kullan'))
        self.src_layout_check.setChecked(False)
        opt_form.addRow(self.src_layout_check)
        self.tests_check = QCheckBox(tr('pytest test dosyası oluştur'))
        self.tests_check.setChecked(True)
        opt_form.addRow(self.tests_check)
        right_layout.addWidget(self.options_box)

        env_box = QGroupBox(tr('Python Ortamı ve Altyapı'))
        env_form = QFormLayout(env_box)
        self.python_combo = QComboBox()
        self.python_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.python_combo.setMinimumContentsLength(24)
        pythons = discover_pythons(window.root, window.interpreter, system_only=True)
        if window.interpreter and valid_python_path(window.interpreter) and window.interpreter not in pythons:
            pythons.insert(0, window.interpreter)
        for path in pythons:
            self.python_combo.addItem(path, path)
        env_form.addRow(tr('Temel Python'), self.python_combo)
        self.create_venv_check = QCheckBox(tr('Proje kökünde yeni sanal ortam (.venv) oluştur'))
        self.create_venv_check.setChecked(bool(pythons))
        self.create_venv_check.setEnabled(bool(pythons))
        self.create_venv_check.toggled.connect(self._update_install_state)
        env_form.addRow(self.create_venv_check)
        self.install_deps_check = QCheckBox(tr('Şablon bağımlılıklarını otomatik kur (pip install)'))
        self.install_deps_check.setChecked(False)
        env_form.addRow(self.install_deps_check)
        self.git_init_check = QCheckBox(tr('Git deposu başlat (git init)'))
        self.git_init_check.setChecked(bool(shutil.which('git')))
        self.git_init_check.setEnabled(bool(shutil.which('git')))
        env_form.addRow(self.git_init_check)
        right_layout.addWidget(env_box)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        right_layout.addWidget(self.progress)
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumHeight(120)
        self.log.setVisible(False)
        right_layout.addWidget(self.log)
        right_layout.addStretch()

        split.addWidget(right)
        split.setSizes([270, 610])

        footer = QHBoxLayout()
        self.status_label = QLabel(tr('Şablon ve konum seçin.'))
        footer.addWidget(self.status_label, 1)
        self.cancel_button = QPushButton(tr('İptal'))
        self.cancel_button.clicked.connect(self._cancel_or_close)
        footer.addWidget(self.cancel_button)
        self.create_button = QPushButton(tr('Proje Oluştur'))
        self.create_button.setProperty('accentButton', True)
        self.create_button.setDefault(True)
        self.create_button.clicked.connect(self.create_project)
        footer.addWidget(self.create_button)
        root_layout.addLayout(footer)

        self.template_list.currentRowChanged.connect(self._template_changed)
        self.template_list.setCurrentRow(0)
        self._update_preview()

    def current_template(self):
        item = self.template_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else TEMPLATES[0]

    def _template_changed(self, _index):
        template = self.current_template()
        self.header_title.setText(template.name)
        self.header_desc.setText(template.description)
        has_port = template.default_port > 0
        self.port_label.setVisible(has_port)
        self.port_spin.setVisible(has_port)
        if has_port:
            self.port_spin.setValue(template.default_port)
        self.crud_check.setVisible(template.supports_crud)
        self.src_layout_check.setVisible(template.supports_src_layout)
        self.install_deps_check.setChecked(template.has_requirements and self.create_venv_check.isChecked())
        self._update_install_state()

    def _update_install_state(self):
        template = self.current_template()
        can_install = template.has_requirements and self.create_venv_check.isChecked() and bool(self.python_combo.currentData())
        self.install_deps_check.setEnabled(can_install)
        if not can_install:
            self.install_deps_check.setChecked(False)

    def _browse_location(self):
        folder = QFileDialog.getExistingDirectory(self, 'Üst proje klasörü seç', self.location_edit.text())
        if folder:
            self.location_edit.setText(folder)

    def target_directory(self):
        name = self.name_edit.text().strip()
        base = self.location_edit.text().strip()
        if not name or not base:
            return None
        return Path(base).expanduser() / name

    def _update_preview(self):
        target = self.target_directory()
        self.full_path_label.setText(str(target) if target else 'Proje adı ve konum girin')

    def _set_controls_enabled(self, enabled):
        for widget in (
            self.template_list, self.name_edit, self.location_edit, self.browse_button,
            self.port_spin, self.crud_check, self.src_layout_check, self.tests_check,
            self.python_combo, self.create_venv_check, self.install_deps_check,
            self.git_init_check, self.create_button,
        ):
            widget.setEnabled(enabled)
        if enabled:
            self._update_install_state()
            self.git_init_check.setEnabled(bool(shutil.which('git')))
            self.create_venv_check.setEnabled(bool(self.python_combo.currentData()))

    def create_project(self):
        if self.busy:
            return
        name = self.name_edit.text().strip()
        if not name or any(ch in name for ch in '/\\:*?"<>|'):
            self.window.message('Geçerli bir proje adı girin.')
            return
        target = self.target_directory()
        if target is None:
            self.window.message('Proje konumu seçin.')
            return
        template = self.current_template()
        options = {
            'port': self.port_spin.value(),
            'include_crud': self.crud_check.isChecked(),
            'src_layout': self.src_layout_check.isChecked(),
            'include_tests': self.tests_check.isChecked(),
        }
        try:
            result = scaffold_project(template.id, target, name, options)
        except (OSError, ValueError) as error:
            self.window.message(str(error))
            return

        self.created_root = result['root']
        self.created_entry = result['entry']
        base_python = self.python_combo.currentData() or ''
        venv_dir = self.created_root / '.venv'
        venv_python = environment_python(venv_dir)
        self.created_interpreter = str(venv_python) if (self.create_venv_check.isChecked() and base_python) else base_python

        self.steps = []
        if self.create_venv_check.isChecked() and base_python:
            self.steps.append(('Sanal ortam (.venv) oluşturuluyor…', base_python, ['-m', 'venv', str(venv_dir)]))
        if self.install_deps_check.isChecked() and result['requirements'] and self.create_venv_check.isChecked() and base_python:
            self.steps.append((
                'Bağımlılıklar kuruluyor (pip)…',
                str(venv_python),
                ['-m', 'pip', 'install', '--no-input', '-r', str(result['requirements'])],
            ))
        if self.git_init_check.isChecked() and (git := shutil.which('git')):
            self.steps.append(('Git deposu başlatılıyor…', git, ['init']))

        if not self.steps:
            self.accept()
            return

        self.busy = True
        self.cancelled = False
        self.step_index = 0
        self._set_controls_enabled(False)
        self.cancel_button.setText('Durdur')
        self.progress.setRange(0, len(self.steps))
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.log.clear()
        self.log.setVisible(True)
        self.log.appendPlainText(f'Proje dosyaları oluşturuldu: {self.created_root}')
        self._run_next_step()

    def _run_next_step(self):
        if self.cancelled:
            self._finish_busy('İşlem durduruldu. Oluşturulan proje dosyaları açılabilir.', accept=True)
            return
        if self.step_index >= len(self.steps):
            self.progress.setValue(len(self.steps))
            self._finish_busy('Proje hazır.', accept=True)
            return
        label, program, args = self.steps[self.step_index]
        self.status_label.setText(label)
        self.log.appendPlainText(f'\n> {label}')
        self.process.setWorkingDirectory(str(self.created_root))
        self.process.setProcessEnvironment(clean_environment())
        self.process.start(program, args)

    def _read_output(self):
        text = bytes(self.process.readAllStandardOutput()).decode('utf-8', 'replace')
        if text:
            self.log.appendPlainText(text.rstrip())

    def _step_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.log.appendPlainText(self.process.errorString())
            self._step_finished(-1, QProcess.ExitStatus.CrashExit)

    def _step_finished(self, code, status):
        if not self.busy:
            return
        self._read_output()
        if self.cancelled:
            self._finish_busy('İşlem durduruldu.', accept=False)
            return
        if code != 0 or status != QProcess.ExitStatus.NormalExit:
            self.log.appendPlainText(f'Adım hata kodu {code} ile bitti; proje yine de açılabilir.')
            if not valid_python_path(self.created_interpreter):
                self.created_interpreter = self.python_combo.currentData() or ''
            self._finish_busy('Bazı ortam adımları tamamlanamadı. Ayrıntılar yukarıda.', accept=False)
            self.create_button.setText('Projeyi Aç')
            self.create_button.clicked.disconnect()
            self.create_button.clicked.connect(self.accept)
            self.create_button.setEnabled(True)
            return
        self.step_index += 1
        self.progress.setValue(self.step_index)
        self._run_next_step()

    def _finish_busy(self, message, *, accept):
        self.busy = False
        self.status_label.setText(message)
        self.cancel_button.setText('Kapat')
        self._set_controls_enabled(True)
        if accept:
            self.accept()

    def _cancel_or_close(self):
        if self.busy:
            self.cancelled = True
            kill_qprocess(self.process, 500)
            return
        self.reject()

    def reject(self):
        if self.busy:
            self.cancelled = True
            kill_qprocess(self.process, 500)
            self.busy = False
        super().reject()
