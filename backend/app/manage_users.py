import argparse
import warnings
from getpass import GetPassWarning, getpass

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .database.session import get_session_factory
from .models import UserRole
from .schemas.user import UserCreate, UserProfile
from .services.users import create_user, list_users, update_user


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerenciar usuários do HelpDesk.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    create = commands.add_parser("create")
    update = commands.add_parser("update")
    update.add_argument("id", type=int)
    for command in (create, update):
        command.add_argument("--name", required=True)
        command.add_argument("--email", required=True)
        command.add_argument("--role", choices=list(UserRole), required=True)
    args = parser.parse_args()

    try:
        with get_session_factory().begin() as session:
            if args.command == "list":
                users = list_users(session)
            else:
                profile = UserProfile(name=args.name, email=args.email, role=args.role)
                if args.command == "create":
                    with warnings.catch_warnings():
                        warnings.simplefilter("error", GetPassWarning)
                        password = getpass("Senha: ")
                        if password != getpass("Confirme a senha: "):
                            raise ValueError("As senhas não conferem.")
                    data = UserCreate(**profile.model_dump(), password=password)
                    users = [create_user(session, data)]
                else:
                    users = [update_user(session, args.id, profile)]
            rows = [f"{user.id}\t{user.name}\t{user.email}\t{user.role}" for user in users]
    except (EOFError, GetPassWarning):
        parser.error("Use um terminal interativo para digitar a senha.")
    except (ValidationError, ValueError) as error:
        parser.error(str(error))
    except SQLAlchemyError:
        parser.error("Falha no banco de dados. Verifique a conexão e as migrações.")

    print("\n".join(rows) if rows else "Nenhum usuário cadastrado.")


if __name__ == "__main__":
    main()
