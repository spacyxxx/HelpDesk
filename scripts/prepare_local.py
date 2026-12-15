"""Prepare a local Compose installation without replacing existing files."""

import argparse
import secrets
from pathlib import Path


def prepare(root: Path, *, demo: bool = False) -> None:
    template = (root / "docker-compose.example.yml").read_bytes()
    compose = root / "compose.yaml"
    env = root / ".env"
    if demo and (env.exists() or compose.exists()):
        raise SystemExit("Para criar uma demonstração, use uma cópia nova do projeto.")
    if compose.exists() and not env.exists():
        raise SystemExit(
            "Já existe um compose.yaml sem .env. Restaure a configuração "
            "original ou use uma pasta nova para outra instalação."
        )

    if not env.exists():
        with env.open("x", encoding="ascii") as output:
            env.chmod(0o600)
            output.write(
                f"COMPOSE_PROJECT_NAME=helpdesk-{secrets.token_hex(6)}\n"
                f"POSTGRES_DB={'helpdesk_demo' if demo else 'helpdesk'}\n"
                "POSTGRES_USER=helpdesk\n"
                f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n"
                f"JWT_SECRET={secrets.token_hex(48)}\n"
            )
            if demo:
                output.write("BACKEND_PORT=8001\n")

    if not compose.exists():
        with compose.open("xb") as output:
            output.write(template)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Preparar banco de demonstração")
    prepare(Path(__file__).resolve().parents[1], demo=parser.parse_args().demo)
    print("Configuração local pronta. Arquivos existentes foram preservados.")
