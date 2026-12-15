import argparse
import warnings
from getpass import GetPassWarning, getpass

from pydantic import ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .database.session import get_session_factory
from .models import User, UserRole
from .schemas.user import UserCreate, UserProfile
from .services.users import create_user, list_users, update_user


def read_password() -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        password = getpass("Senha: ")
        if password != getpass("Confirme a senha: "):
            raise ValueError("As senhas não conferem.")
    return password


def bootstrap_admin(session: Session) -> None:
    if session.scalar(select(func.current_database())) == "helpdesk_demo":
        raise ValueError("Use o banco da instalação normal.")
    has_admin = select(User.id).where(User.role == UserRole.ADMIN).limit(1)
    if session.scalar(has_admin) is not None:
        return
    print("Cadastre o primeiro administrador do HelpDesk.")
    while True:
        try:
            profile = UserProfile(
                name=input("Nome: "), email=input("E-mail: ").strip(), role=UserRole.ADMIN
            )
            break
        except ValidationError:
            print("Informe um nome de até 150 caracteres e um e-mail válido.")
    while True:
        try:
            print("Use de 6 a 30 caracteres. A senha fica oculta durante a digitação.")
            data = UserCreate(**profile.model_dump(), password=read_password())
            break
        except ValidationError:
            print("Tamanho de senha inválido.")
        except ValueError as error:
            print(error)

    # Serialize concurrent installations only after the interactive prompts.
    session.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))
    if session.scalar(has_admin) is None:
        create_user(session, data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gerenciar usuários do HelpDesk.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("bootstrap")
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
            if args.command == "bootstrap":
                bootstrap_admin(session)
                return
            if args.command == "list":
                users = list_users(session)
            else:
                profile = UserProfile(name=args.name, email=args.email, role=args.role)
                if args.command == "create":
                    data = UserCreate(**profile.model_dump(), password=read_password())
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
