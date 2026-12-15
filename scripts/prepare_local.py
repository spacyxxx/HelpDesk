"""Prepare a local Compose installation without replacing existing files."""

import secrets
from pathlib import Path


def prepare(root: Path) -> None:
    template = (root / "compose.example.yaml").read_bytes()
    compose = root / "compose.yaml"
    env = root / ".env"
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
                "POSTGRES_DB=helpdesk\n"
                "POSTGRES_USER=helpdesk\n"
                f"POSTGRES_PASSWORD={secrets.token_hex(24)}\n"
                f"JWT_SECRET={secrets.token_hex(48)}\n"
            )

    if not compose.exists():
        with compose.open("xb") as output:
            output.write(template)


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parents[1])
    print("Configuração local pronta. Arquivos existentes foram preservados.")
