"""Start, stop or reset the isolated local HelpDesk demonstration."""

import argparse
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".helpdesk-demo.env"


def free_port() -> int:
    for port in range(8001, 8101):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("Nenhuma porta livre entre 8001 e 8100.")


def settings() -> dict[str, str]:
    if not CONFIG.exists():
        with CONFIG.open("x", encoding="ascii") as file:
            CONFIG.chmod(0o600)
            file.write(
                f"DEMO_PROJECT=helpdesk-demo-{secrets.token_hex(6)}\n"
                f"DEMO_PORT={free_port()}\n"
                f"DEMO_PASSWORD={secrets.token_hex(24)}\n"
                f"DEMO_SECRET={secrets.token_hex(48)}\n"
            )
    values = dict(line.split("=", 1) for line in CONFIG.read_text().splitlines())
    if not re.fullmatch(r"helpdesk-demo-[0-9a-f]{12}", values.get("DEMO_PROJECT", "")):
        raise SystemExit("Projeto de demonstração inválido.")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "reset"], nargs="?", default="start")
    action = parser.parse_args().action
    if action != "start" and not CONFIG.exists():
        raise SystemExit("Não há demonstração configurada nesta pasta.")
    config = settings()

    def compose(*args: str) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "DEMO_"))}
        subprocess.run(
            ["docker", "compose", "-p", config["DEMO_PROJECT"], "--env-file", CONFIG,
             "-f", "docker-compose.demo.yml", *args],
            cwd=ROOT, env=env, check=True,
        )

    if action == "stop":
        compose("stop")
        return
    if action == "reset":
        if input("Apagar todos os dados da demo? Digite RESET para confirmar: ") != "RESET":
            return
        compose("down", "--volumes")
        CONFIG.unlink()
        config = settings()
    compose("build", "backend")
    compose("up", "-d", "--wait", "db")
    compose("run", "--rm", "--no-deps", "backend", "python", "-m", "alembic",
            "-c", "alembic.ini", "upgrade", "head")
    compose("up", "-d", "--wait", "backend")
    print(f"Abra http://127.0.0.1:{config['DEMO_PORT']}/ e escolha um perfil.")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        sys.exit(f"Confira o Docker e o Compose. {error}")
