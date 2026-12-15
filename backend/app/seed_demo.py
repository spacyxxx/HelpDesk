"""Populate a fresh, explicitly selected PostgreSQL demonstration database."""

import secrets
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .database.session import get_session_factory
from .models import (
    Category, Notification, Ticket, TicketComment, TicketEvent, TicketPriority, TicketStatus,
    User, UserRole,
)
from .schemas.ticket import CategoryWrite, TicketCommentCreate, TicketCreate, TicketStatusChange
from .schemas.user import UserCreate
from .services import tickets
from .services.categories import save_category
from .services.notification_delivery import notify_pending_sla
from .services.users import create_user

ACCOUNTS = (
    (UserRole.ADMIN, "Marina Costa", "admin@example.com"),
    (UserRole.TECHNICIAN, "Diego Martins", "tecnico@example.com"),
    (UserRole.EMPLOYEE, "Ana Ribeiro", "funcionario@example.com"),
)


class DemoUnavailable(Exception):
    pass


def _historical_cases(
    session: Session, categories: dict[str, int], admin: User,
    team: list[User], staff: list[User],
) -> None:
    cases = (
        ("Equipamentos", "Teclado sem resposta", "Troquei o cabo USB."),
        ("Redes", "Wi-Fi instável", "Ajustei o canal do ponto de acesso."),
        ("Sistemas", "Erro ao gerar relatório", "Atualizei o módulo de exportação."),
        ("Acessos", "Pasta compartilhada indisponível", "Corrigi o grupo de acesso."),
        ("E-mail", "Mensagens retidas", "Liberei a fila de envio."),
        ("Telefonia", "Ramal sem áudio", "Reconfigurei o ramal."),
        ("Segurança", "Certificado expirado", "Renovei o certificado."),
        ("Infraestrutura", "Falha na sala de reunião", "Reconectei o projetor."),
    )
    areas = ("Recepção", "Financeiro", "Compras", "Comercial", "RH", "Logística")
    now = datetime.now(UTC)
    for i in range(42):
        category, subject, solution = cases[i % len(cases)]
        area = areas[i // len(cases)]
        requester, agent = staff[i % len(staff)], team[i % len(team)]
        data = TicketCreate(
            title=f"{subject} • {area}", category_id=categories[category],
            description=f"{subject} no setor {area}. Precisamos de ajuda para retomar o trabalho.",
        )
        code = tickets.create_ticket(session, data, requester.id).public_id
        priority = list(TicketPriority)[(i + i // 8) % 4]
        if priority != TicketPriority.MEDIUM:
            tickets.change_priority(session, admin, code, priority)
        tickets.claim_ticket(session, agent, code)
        for author, message in (
            (agent, "Vou verificar. O problema afeta outras pessoas?"),
            (requester, "Só no meu posto de trabalho." if i % 2 else "Sim, em dois postos."),
            (agent, solution + " Pode testar novamente?"),
        ):
            tickets.create_public_comment(
                session, author, code, TicketCommentCreate(content=message)
            )
        tickets.change_status(session, agent, code, TicketStatusChange(
            status=TicketStatus.RESOLVED, solution=solution,
        ))
        if i % 5:
            tickets.change_status(
                session, requester, code, TicketStatusChange(status=TicketStatus.CLOSED)
            )
        opened = now - timedelta(days=1 + i * 7 % 29, minutes=i * 13 % 420)
        answered = opened + timedelta(minutes=4 + i * 11 % 45)
        resolved = answered + timedelta(minutes=25 + i * 37 % 350)
        _date_case(session, code, opened, answered, resolved)


def _date_case(
    session: Session, code: str, opened: datetime, answered: datetime, resolved: datetime,
) -> None:
    """Keep SLA timestamps, activity and notification dates on the same timeline."""
    ticket = session.scalars(select(Ticket).where(Ticket.public_id == code)).one()
    closed = resolved + timedelta(minutes=12)
    ticket.created_at, ticket.first_response_at, ticket.resolved_at = opened, answered, resolved
    ticket.updated_at = closed if ticket.status == TicketStatus.CLOSED else resolved
    times = {
        "CREATED": opened, "PRIORITY_CHANGED": opened + timedelta(minutes=1),
        "ASSIGNED": answered, "RESOLVED": resolved,
    }
    comments = {}
    query = select(TicketComment).where(TicketComment.ticket_id == ticket.id)
    for index, comment in enumerate(session.scalars(query.order_by(TicketComment.id)), 1):
        comment.created_at = answered + (resolved - answered) * index / 4
        comments[comment.id] = comment.created_at
    events = {}
    for event in session.scalars(select(TicketEvent).where(TicketEvent.ticket_id == ticket.id)):
        fallback = closed if event.new_values.get("status") == "CLOSED" else answered
        event.created_at = times.get(event.event_type.value, fallback)
        events[event.id] = event.created_at
        for field in ("previous_values", "new_values"):
            values = getattr(event, field)
            if values:
                values = values.copy()
                for key, when in (("first_response_at", answered), ("resolved_at", resolved)):
                    if values.get(key):
                        values[key] = when.isoformat()
                setattr(event, field, values)
    for notice in session.scalars(select(Notification).where(Notification.ticket_id == ticket.id)):
        source = comments if notice.kind.value == "COMMENT" else events
        notice.created_at = source[notice.source_id]
        notice.read_at = notice.created_at + timedelta(minutes=3)


def _populate(session: Session) -> dict[str, str]:
    # All other application records depend on users or categories via foreign keys.
    session.execute(text("LOCK TABLE users, categories IN SHARE ROW EXCLUSIVE MODE NOWAIT"))
    if any(session.scalar(select(model.id).limit(1)) is not None for model in (User, Category)):
        raise DemoUnavailable("O banco já contém dados. Use uma instalação nova.")

    passwords = {}
    def account(role: UserRole, name: str, email: str) -> User:
        passwords[email] = secrets.token_urlsafe(15)
        return create_user(
            session, UserCreate(name=name, email=email, role=role, password=passwords[email])
        )

    users = {role: account(role, name, email) for role, name, email in ACCOUNTS}
    admin = users[UserRole.ADMIN]
    technician = users[UserRole.TECHNICIAN]
    employee = users[UserRole.EMPLOYEE]
    team = [technician] + [
        account(UserRole.TECHNICIAN, name, f"suporte{i}@example.com")
        for i, name in enumerate(("Lívia Souza", "João Lima", "Davi Ramos", "Clara Reis"), 1)
    ]
    staff = [employee] + [
        account(UserRole.EMPLOYEE, name, f"pessoa{i}@example.com")
        for i, name in enumerate((
            "Rita Luz", "Pedro Leal", "Iara Costa", "Bruno Silva", "Luana Cruz",
            "Igor Melo", "Lara Dias", "Nina Torres", "Rafael Alves", "Caio Gomes",
            "Julia Pires", "André Maia", "Beatriz Lopes", "Hugo Matos",
        ), 1)
    ]
    categories = {
        name: save_category(session, CategoryWrite(name=name)).id
        for name in ("Equipamentos", "Redes", "Sistemas", "Acessos", "E-mail",
                     "Telefonia", "Segurança", "Infraestrutura")
    }
    _historical_cases(session, categories, admin, team, staff)

    def open_case(category: str, title: str, description: str, minutes: int) -> str:
        data = TicketCreate(title=title, description=description, category_id=categories[category])
        code = tickets.create_ticket(session, data, employee.id).public_id
        # Only the opening event and its notifications exist at this point.
        opened = datetime.now(UTC) - timedelta(minutes=minutes)
        ticket_id = session.scalar(
            update(Ticket).where(Ticket.public_id == code)
            .values(created_at=opened, updated_at=opened).returning(Ticket.id)
        )
        for model in (TicketEvent, Notification):
            session.execute(
                update(model).where(model.ticket_id == ticket_id).values(created_at=opened)
            )
        return code

    for title, description, minutes, solution, close in (
        ("Leitor de PDF travando", "O aplicativo fecha ao abrir contratos.", 180,
         "Atualizei o leitor e validei a abertura dos documentos.", True),
        ("Planilha não abre", "O editor exibe um erro ao iniciar.", 120,
         "Reparei a instalação do editor.", False),
    ):
        code = open_case("Sistemas", title, description, minutes)
        tickets.claim_ticket(session, technician, code)
        tickets.change_status(session, technician, code, TicketStatusChange(
            status=TicketStatus.RESOLVED, solution=solution,
        ))
        if close:
            tickets.change_status(
                session, employee, code, TicketStatusChange(status=TicketStatus.CLOSED)
            )

    code = open_case("Equipamentos", "Monitor sem sinal", "A tela não liga.", 90)
    tickets.change_priority(session, admin, code, TicketPriority.LOW)
    tickets.claim_ticket(session, technician, code)
    tickets.create_public_comment(
        session, technician, code, TicketCommentCreate(content="Pode testar outra tomada?")
    )
    tickets.change_status(
        session, technician, code, TicketStatusChange(status=TicketStatus.WAITING_USER)
    )

    code = open_case("Redes", "Link de internet instável", "A conexão cai a cada minuto.", 65)
    tickets.claim_ticket(session, technician, code)
    tickets.change_status(
        session, technician, code, TicketStatusChange(status=TicketStatus.WAITING_THIRD_PARTY)
    )
    code = open_case("Sistemas", "Falha na emissão de notas", "O faturamento parou.", 40)
    tickets.change_priority(session, admin, code, TicketPriority.CRITICAL)
    code = open_case("Redes", "VPN desconecta", "A sessão cai durante reuniões.", 53)
    tickets.change_priority(session, admin, code, TicketPriority.HIGH)
    open_case("Acessos", "Pasta do financeiro", "Preciso consultar os relatórios.", 15)

    code = open_case("Equipamentos", "Impressora do financeiro parada", "A fila travou.", 10)
    tickets.claim_ticket(session, technician, code)
    tickets.create_public_comment(
        session, technician, code, TicketCommentCreate(content="Vou verificar a fila de impressão.")
    )
    tickets.create_internal_note(
        session, technician, code, TicketCommentCreate(content="Fila bloqueada no servidor.")
    )
    notify_pending_sla(session)
    return {email: passwords[email] for _, _, email in ACCOUNTS}


def _require_demo_database(outer: Session) -> None:
    if outer.scalar(select(func.current_database())) != "helpdesk_demo":
        raise DemoUnavailable("Banco não autorizado. Prepare uma instalação nova com --demo.")


def seed_demo(outer: Session) -> dict[str, str]:
    _require_demo_database(outer)
    # Service commits must never commit the surrounding installation transaction.
    with Session(outer.connection(), join_transaction_mode="rollback_only") as session:
        passwords = _populate(session)
        session.commit()
        return passwords


def initialize_demo() -> None:
    with get_session_factory().begin() as outer:
        _require_demo_database(outer)
        if outer.scalar(select(User.id).limit(1)) is None:
            seed_demo(outer)


def main() -> None:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Use um terminal interativo para receber as senhas.")
    try:
        with get_session_factory().begin() as outer:
            passwords = seed_demo(outer)
    except DemoUnavailable as error:
        raise SystemExit(str(error)) from None
    except SQLAlchemyError:
        raise SystemExit("Falha no banco. Confira as migrações e a conexão.") from None

    print("Demonstração criada. Guarde as senhas, exibidas apenas agora.")
    for role, _, email in ACCOUNTS:
        print(f"{role.value}  {email}  {passwords[email]}")


if __name__ == "__main__":
    main()
