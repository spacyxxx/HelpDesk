"""Inicia a instalação local do HelpDesk com autenticação por senha."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from prepare_local import prepare

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".env"


def compose(*args: str, capture: bool = False) -> str:
    # A shell configured for another project must not redirect this installation.
    env = {
        key: value for key, value in os.environ.items()
        if not key.startswith(("COMPOSE_", "POSTGRES_"))
        and key not in {"JWT_SECRET", "BACKEND_PORT", "HELPDESK_DEMO"}
    }
    result = subprocess.run(
        ["docker", "compose", "--env-file", ".env", "-f", "compose.yaml", *args],
        cwd=ROOT, env=env, check=True, encoding="utf-8",
        stdout=subprocess.PIPE if capture else None,
    )
    return (result.stdout or "").strip()


def available_port() -> int:
    for port in range(8000, 8101):
        with socket.socket() as server:
            try:
                server.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise SystemExit("Nenhuma porta livre entre 8000 e 8100.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop"], nargs="?", default="start")
    action = parser.parse_args().action
    if action == "stop" and not (CONFIG.exists() and (ROOT / "compose.yaml").exists()):
        raise SystemExit("Não há uma instalação configurada nesta pasta.")
    port = available_port() if not CONFIG.exists() else None
    prepare(ROOT)
    if port is not None:
        with CONFIG.open("a", encoding="ascii") as output:
            output.write(f"BACKEND_PORT={port}\n")

    config = json.loads(compose("config", "--format", "json", capture=True))
    backend = config["services"]["backend"]["environment"]
    if (backend.get("POSTGRES_DB") == "helpdesk_demo" or backend.get("HELPDESK_DEMO") == "1"
            or config["name"].startswith("helpdesk-demo-")):
        raise SystemExit("Esta pasta está configurada para demonstração. Use a instalação normal.")
    if action == "stop":
        compose("stop")
        return

    print("Preparando o HelpDesk e o PostgreSQL...", flush=True)
    compose("build", "backend")
    compose("up", "-d", "--wait", "db")
    compose("run", "--rm", "--no-deps", "backend", "python", "-m", "alembic",
            "-c", "alembic.ini", "upgrade", "head")
    compose("up", "-d", "--wait", "backend")
    compose("exec", "backend", "python", "-m", "app.manage_users", "bootstrap")
    address = compose("port", "backend", "8000", capture=True)
    print(f"Abra http://{address}/ e entre com seu e-mail e senha.")


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as error:
        sys.exit(f"Confira a instalação do Docker e os arquivos do projeto. {error}")
    except subprocess.CalledProcessError:
        sys.exit("Confira a mensagem acima e execute o comando novamente. Veja docs/instalacao.md.")
    except KeyboardInterrupt:
        sys.exit("Interrompido. Execute o comando novamente para continuar.")
