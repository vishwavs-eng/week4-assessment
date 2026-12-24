"""Secrets hygiene tests (Day 5 Task 3).

Fake secret values are built dynamically so this test file itself does
not contain anything that looks like a real secret.
"""

import importlib.util
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_scanner():
    spec = importlib.util.spec_from_file_location(
        "check_secrets", PROJECT_ROOT / "scripts" / "check_secrets.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_project(tmp_path, files):
    (tmp_path / ".gitignore").write_text(".env\n!.env.example\n")
    for name, content in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return tmp_path


def test_project_has_no_hardcoded_secrets():
    scanner = _load_scanner()
    findings, warnings = scanner.scan(PROJECT_ROOT)
    assert findings == []
    # Local demo database values are warnings, documented as demo-only.
    assert warnings
    assert all("demo" in warning for warning in warnings)


def test_scanner_flags_api_key_and_real_env_file(tmp_path):
    scanner = _load_scanner()
    fake_key = "sk-" + "a" * 32
    root = _make_project(
        tmp_path,
        {
            "app.py": f'KEY = "{fake_key}"\n',
            ".env": "OPENAI_API_KEY=whatever\n",
        },
    )
    findings, _ = scanner.scan(root)
    assert any("api key" in finding for finding in findings)
    assert any(".env" in finding for finding in findings)


def test_scanner_flags_hardcoded_password(tmp_path):
    scanner = _load_scanner()
    root = _make_project(
        tmp_path,
        {"settings.py": 'DB_PASSWORD = "' + "hunter2hunter2" + '"\n'},
    )
    findings, _ = scanner.scan(root)
    assert findings


def test_scanner_allows_env_references_and_placeholders(tmp_path):
    scanner = _load_scanner()
    root = _make_project(
        tmp_path,
        {
            "docker-compose.yml": (
                "environment:\n"
                "  POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-" + "orders_admin_" + "password}\n"
            ),
            ".env.example": "OPENAI_API_KEY=\nPOSTGRES_PASSWORD=change-me\n",
        },
    )
    findings, warnings = scanner.scan(root)
    assert findings == []
    assert any("demo" in warning for warning in warnings)
