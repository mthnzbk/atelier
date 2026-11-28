"""PyCharm-style project templates and scaffolding generator."""
from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from atelier.git.ignore import PYTHON_IGNORES


@dataclass(frozen=True)
class ProjectTemplate:
    id: str
    name: str
    subtitle: str
    description: str
    icon_key: str
    default_port: int = 0
    supports_crud: bool = False
    supports_src_layout: bool = False
    has_requirements: bool = False


TEMPLATES = (
    ProjectTemplate(
        id='pure_python',
        name='Pure Python',
        subtitle='Standart Python projesi',
        description='Temiz bir giriş dosyası, pytest test iskeleti, .gitignore ve atelier.toml ile sade Python projesi oluşturur.',
        icon_key='python',
        supports_src_layout=True,
        has_requirements=False,
    ),
    ProjectTemplate(
        id='fastapi',
        name='FastAPI',
        subtitle='REST API · Uvicorn & Pydantic',
        description='FastAPI uygulaması, Pydantic şemaları, örnek CRUD router’ı, TestClient testleri, requirements.txt ve Uvicorn çalıştırma profili hazırlar.',
        icon_key='ruff_check',
        default_port=8000,
        supports_crud=True,
        has_requirements=True,
    ),
    ProjectTemplate(
        id='pyside6',
        name='PySide6 Masaüstü',
        subtitle='Qt 6 masaüstü arayüzü',
        description='PySide6 tabanlı modern bir pencere iskeleti, requirements.txt ve çalıştırma profiliyle masaüstü uygulaması oluşturur.',
        icon_key='split',
        has_requirements=True,
    ),
)

TEMPLATE_MAP = {template.id: template for template in TEMPLATES}


def slugify_package(name):
    normalized = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii')
    slug = re.sub(r'[^a-zA-Z0-9]+', '_', normalized).strip('_').lower()
    if not slug or slug[0].isdigit():
        slug = 'app_' + (slug or 'project')
    return slug


def default_gitignore():
    return '# Python / Atelier\n' + '\n'.join(PYTHON_IGNORES) + '\n'


def build_template_files(template_id, project_name, options=None):
    options = options or {}
    if template_id not in TEMPLATE_MAP:
        raise ValueError(f'Bilinmeyen proje şablonu: {template_id}')
    pkg = slugify_package(project_name)
    include_tests = options.get('include_tests', True)
    port = int(options.get('port') or TEMPLATE_MAP[template_id].default_port or 8000)
    include_crud = options.get('include_crud', True)
    src_layout = options.get('src_layout', False)

    files = {'.gitignore': default_gitignore()}
    dependencies = []
    entry = 'main.py'

    if template_id == 'pure_python':
        if src_layout:
            entry = f'src/{pkg}/main.py'
            files[f'src/{pkg}/__init__.py'] = f'"""{project_name} paketi."""\n'
            files[entry] = (
                f'"""{project_name} giriş noktası."""\n\n\n'
                'def greet(name: str = "Atelier") -> str:\n'
                '    return f"Merhaba, {name}!"\n\n\n'
                'def main() -> None:\n'
                '    print(greet())\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n'
            )
            if include_tests:
                files['tests/__init__.py'] = ''
                files['tests/test_main.py'] = (
                    'import sys\nfrom pathlib import Path\n\n'
                    'sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))\n'
                    f'from {pkg}.main import greet\n\n\n'
                    'def test_greet():\n'
                    '    assert greet("Dünya") == "Merhaba, Dünya!"\n'
                )
        else:
            entry = 'main.py'
            files['main.py'] = (
                f'"""{project_name} giriş noktası."""\n\n\n'
                'def greet(name: str = "Atelier") -> str:\n'
                '    return f"Merhaba, {name}!"\n\n\n'
                'def main() -> None:\n'
                '    print(greet())\n\n\n'
                'if __name__ == "__main__":\n'
                '    main()\n'
            )
            if include_tests:
                files['tests/test_main.py'] = (
                    'from main import greet\n\n\n'
                    'def test_greet():\n'
                    '    assert greet("Dünya") == "Merhaba, Dünya!"\n'
                )
        files['README.md'] = (
            f'# {project_name}\n\n'
            'Atelier ile oluşturulmuş Pure Python projesi.\n\n'
            '## Çalıştırma\n\n'
            f'```powershell\npython {entry}\n```\n'
        )
        files['atelier.toml'] = (
            'default_profile = "app"\n\n'
            '[profiles.app]\n'
            f'file = "{entry}"\n'
            'cwd = "."\n\n'
            '[tasks.test]\n'
            'label = "Testleri çalıştır"\n'
            'args = ["-m", "pytest", "-q"]\n'
            'cwd = "."\n'
        )
        if include_tests:
            dependencies.append('pytest>=8')

    elif template_id == 'fastapi':
        entry = 'app/main.py'
        dependencies = ['fastapi>=0.115', 'uvicorn[standard]>=0.32', 'pydantic>=2.9']
        if include_tests:
            dependencies.extend(['pytest>=8', 'httpx>=0.27'])
        files['requirements.txt'] = '\n'.join(dependencies) + '\n'
        files['.env.example'] = f'APP_NAME={project_name}\nAPP_PORT={port}\n'
        files['app/__init__.py'] = ''
        if include_crud:
            files['app/schemas.py'] = (
                'from pydantic import BaseModel, Field\n\n\n'
                'class ItemCreate(BaseModel):\n'
                '    name: str = Field(..., min_length=1, max_length=120)\n'
                '    description: str = ""\n\n\n'
                'class ItemRead(ItemCreate):\n'
                '    id: int\n'
            )
            files['app/routers/__init__.py'] = ''
            files['app/routers/items.py'] = (
                'from fastapi import APIRouter, HTTPException\n'
                'from app.schemas import ItemCreate, ItemRead\n\n'
                'router = APIRouter(prefix="/items", tags=["items"])\n'
                '_store: dict[int, ItemRead] = {}\n'
                '_next_id = 1\n\n\n'
                '@router.get("", response_model=list[ItemRead])\n'
                'def list_items() -> list[ItemRead]:\n'
                '    return list(_store.values())\n\n\n'
                '@router.post("", response_model=ItemRead, status_code=201)\n'
                'def create_item(payload: ItemCreate) -> ItemRead:\n'
                '    global _next_id\n'
                '    item = ItemRead(id=_next_id, **payload.model_dump())\n'
                '    _store[_next_id] = item\n'
                '    _next_id += 1\n'
                '    return item\n\n\n'
                '@router.get("/{item_id}", response_model=ItemRead)\n'
                'def get_item(item_id: int) -> ItemRead:\n'
                '    if item_id not in _store:\n'
                '        raise HTTPException(status_code=404, detail="Öğe bulunamadı")\n'
                '    return _store[item_id]\n\n\n'
                '@router.delete("/{item_id}", status_code=204)\n'
                'def delete_item(item_id: int) -> None:\n'
                '    if item_id not in _store:\n'
                '        raise HTTPException(status_code=404, detail="Öğe bulunamadı")\n'
                '    del _store[item_id]\n'
            )
            router_import = 'from app.routers.items import router as items_router\n'
            router_mount = 'app.include_router(items_router)\n'
        else:
            router_import = ''
            router_mount = ''
        files['app/main.py'] = (
            'import os\n'
            'from fastapi import FastAPI\n'
            f'{router_import}\n'
            f'app = FastAPI(title="{project_name}", version="0.1.0")\n'
            f'{router_mount}\n\n'
            '@app.get("/health")\n'
            'def health() -> dict[str, str]:\n'
            '    return {"status": "ok"}\n\n\n'
            'if __name__ == "__main__":\n'
            '    import uvicorn\n\n'
            f'    uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.getenv("APP_PORT", "{port}")), reload=True)\n'
        )
        if include_tests:
            crud_test = (
                '\n\ndef test_items_crud():\n'
                '    created = client.post("/items", json={"name": "Örnek", "description": "Test"})\n'
                '    assert created.status_code == 201\n'
                '    item_id = created.json()["id"]\n'
                '    assert client.get(f"/items/{item_id}").status_code == 200\n'
                '    assert client.delete(f"/items/{item_id}").status_code == 204\n'
            ) if include_crud else ''
            files['tests/test_api.py'] = (
                'from fastapi.testclient import TestClient\n'
                'from app.main import app\n\n'
                'client = TestClient(app)\n\n\n'
                'def test_health():\n'
                '    response = client.get("/health")\n'
                '    assert response.status_code == 200\n'
                '    assert response.json() == {"status": "ok"}\n'
                f'{crud_test}'
            )
        files['README.md'] = (
            f'# {project_name}\n\n'
            'Atelier ile oluşturulmuş FastAPI projesi.\n\n'
            '## Geliştirme Sunucusu\n\n'
            f'```powershell\npython -m uvicorn app.main:app --reload --port {port}\n```\n\n'
            f'API belgeleri: http://127.0.0.1:{port}/docs\n'
        )
        files['atelier.toml'] = (
            'default_profile = "dev"\n\n'
            '[profiles.dev]\n'
            'file = "app/main.py"\n'
            'cwd = "."\n\n'
            '[tasks.serve]\n'
            'label = "FastAPI sunucusunu başlat (reload)"\n'
            f'args = ["-m", "uvicorn", "app.main:app", "--reload", "--port", "{port}"]\n'
            'cwd = "."\n\n'
            '[tasks.test]\n'
            'label = "API testlerini çalıştır"\n'
            'args = ["-m", "pytest", "-q"]\n'
            'cwd = "."\n'
        )

    elif template_id == 'pyside6':
        entry = 'main.py'
        dependencies = ['PySide6-Essentials>=6.8']
        if include_tests:
            dependencies.append('pytest>=8')
        files['requirements.txt'] = '\n'.join(dependencies) + '\n'
        files['main.py'] = (
            'import sys\n'
            'from PySide6.QtCore import Qt\n'
            'from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget\n\n\n'
            'class MainWindow(QMainWindow):\n'
            '    def __init__(self):\n'
            '        super().__init__()\n'
            f'        self.setWindowTitle("{project_name}")\n'
            '        self.resize(640, 420)\n'
            '        self.clicks = 0\n'
            '        container = QWidget()\n'
            '        layout = QVBoxLayout(container)\n'
            f'        self.label = QLabel("{project_name} hazır.")\n'
            '        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)\n'
            '        button = QPushButton("Tıkla")\n'
            '        button.clicked.connect(self.on_click)\n'
            '        layout.addWidget(self.label)\n'
            '        layout.addWidget(button)\n'
            '        self.setCentralWidget(container)\n\n'
            '    def on_click(self):\n'
            '        self.clicks += 1\n'
            '        self.label.setText(f"{self.clicks} kez tıklandı.")\n\n\n'
            'def main():\n'
            '    app = QApplication(sys.argv)\n'
            '    window = MainWindow()\n'
            '    window.show()\n'
            '    raise SystemExit(app.exec())\n\n\n'
            'if __name__ == "__main__":\n'
            '    main()\n'
        )
        files['README.md'] = f'# {project_name}\n\nPySide6 masaüstü uygulaması.\n\n```powershell\npython main.py\n```\n'
        files['atelier.toml'] = (
            'default_profile = "gui"\n\n'
            '[profiles.gui]\n'
            'file = "main.py"\n'
            'cwd = "."\n'
        )

    return files, entry, dependencies


def scaffold_project(template_id, target_dir, project_name, options=None):
    target = Path(target_dir).expanduser().resolve()
    if target.exists():
        if not target.is_dir():
            raise ValueError('Hedef yol mevcut bir dosya.')
        if any(target.iterdir()):
            raise ValueError('Hedef klasör boş değil. Yeni veya boş bir klasör seçin.')
    files, entry, dependencies = build_template_files(template_id, project_name, options)
    target.mkdir(parents=True, exist_ok=True)
    created = []
    for relative, content in files.items():
        destination = (target / relative).resolve()
        if not destination.is_relative_to(target):
            raise ValueError('Geçersiz şablon dosya yolu: ' + relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding='utf-8')
        created.append(destination)
    return {
        'root': target,
        'entry': target / entry,
        'requirements': target / 'requirements.txt' if (target / 'requirements.txt').is_file() else None,
        'dependencies': dependencies,
        'files': created,
    }
