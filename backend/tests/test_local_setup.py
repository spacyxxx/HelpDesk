import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]


def run_setup(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    script = folder / "scripts" / "prepare_local.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "scripts" / script.name, script)
    shutil.copyfile(ROOT / "docker-compose.example.yml", folder / "docker-compose.example.yml")
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(script), *args],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_demo_requires_fresh_configuration(tmp_path: Path) -> None:
    assert run_setup(tmp_path, "--demo").returncode == 0
    env = tmp_path / ".env"
    assert dotenv_values(env)["POSTGRES_DB"] == "helpdesk_demo"
    assert dotenv_values(env)["BACKEND_PORT"] == "8001"
    before = env.read_bytes()
    assert run_setup(tmp_path, "--demo").returncode != 0
    assert env.read_bytes() == before


def test_new_installations_have_independent_settings(tmp_path: Path) -> None:
    installations = []
    for folder in (tmp_path / "first", tmp_path / "second"):
        result = run_setup(folder)
        assert result.returncode == 0
        settings = dotenv_values(folder / ".env")
        assert settings["POSTGRES_DB"] == "helpdesk"
        for key in ("POSTGRES_PASSWORD", "JWT_SECRET"):
            value = settings[key]
            assert value and len(value) >= 32
            assert value not in result.stdout + result.stderr
        assert settings["POSTGRES_PASSWORD"] != settings["JWT_SECRET"]
        installations.append(settings)

    for key in ("COMPOSE_PROJECT_NAME", "POSTGRES_PASSWORD", "JWT_SECRET"):
        assert installations[0][key] != installations[1][key]


def test_setup_preserves_existing_files(tmp_path: Path) -> None:
    compose = tmp_path / "compose.yaml"
    env = tmp_path / ".env"
    compose.write_bytes(b"services: {}")
    assert run_setup(tmp_path).returncode != 0
    assert not env.exists()
    env.write_bytes(b"BACKEND_PORT=8001")
    assert run_setup(tmp_path).returncode == 0
    assert env.read_bytes() == b"BACKEND_PORT=8001"
    assert compose.read_bytes() == b"services: {}"
