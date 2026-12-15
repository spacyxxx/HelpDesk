from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models import Category, Ticket, TicketPriority, TicketStatus, UserRole
from app.schemas.user import UserCreate
from app.services.auth import create_access_token
from app.services.users import create_user

pytestmark = pytest.mark.anyio


async def test_reports_require_administrator_and_validate_filters(client, authorization) -> None:
    path = "/dashboard/reports"
    assert (await client.get(path)).status_code == 401
    for role in (UserRole.EMPLOYEE, UserRole.TECHNICIAN):
        assert (await client.get(path, headers=authorization[role])).status_code == 403

    admin = authorization[UserRole.ADMIN]
    for params in (
        {"period": "8"}, {"technician": "unknown"}, {"category_id": 0},
        {"priority": "URGENT"}, {"technician": 2_147_483_648}, {"requester_id": 1},
    ):
        assert (await client.get(path, headers=admin, params=params)).status_code == 422


async def test_sla_policies_match_reports_and_are_only_visible_to_staff(
    client, authorization,
) -> None:
    admin = authorization[UserRole.ADMIN]
    reports = await client.get("/dashboard/reports", headers=admin)
    policies = reports.json()["sla_policies"]
    assert len(policies) == 4
    for role in (UserRole.TECHNICIAN, UserRole.ADMIN):
        overview = await client.get("/dashboard/overview", headers=authorization[role])
        assert overview.status_code == 200
        assert overview.json()["sla_policies"] == policies
    employee = await client.get("/dashboard/overview", headers=authorization[UserRole.EMPLOYEE])
    assert employee.status_code == 200
    assert "sla_policies" not in employee.json()


async def test_dashboard_uses_current_role_with_an_existing_token(
    client, authorization, password,
) -> None:
    admin = authorization[UserRole.ADMIN]
    profile = {"name": "Gestora", "email": "dashboard-role@example.com", "role": "admin"}
    created = await client.post("/users", headers=admin, json={**profile, "password": password})
    assert created.status_code == 201
    login = await client.post(
        "/auth/login", json={"email": profile["email"], "password": password},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (await client.get("/dashboard/reports", headers=headers)).status_code == 200

    user_path = f"/users/{created.json()['id']}"
    changed = await client.put(user_path, headers=admin, json={**profile, "role": "employee"})
    assert changed.status_code == 200
    assert (await client.get("/dashboard/reports", headers=headers)).status_code == 403
    overview = await client.get("/dashboard/overview", headers=headers)
    assert overview.status_code == 200
    assert overview.json() == {
        "metrics": {
            "total": 0, "opened": 0, "in_progress": 0, "resolved_today": 0, "by_status": [],
        },
        "recent_tickets": [],
        "recent_activity": [],
    }

    # A second administrator must restore the role before this session can manage users.
    assert (await client.put(user_path, headers=headers, json=profile)).status_code == 403
    restored = await client.put(user_path, headers=admin, json=profile)
    assert restored.status_code == 200
    current = await client.get("/auth/me", headers=headers)
    assert current.status_code == 200
    assert current.json()["role"] == "admin"
    assert (await client.get("/users", headers=headers)).status_code == 200
    assert (await client.get("/dashboard/reports", headers=headers)).status_code == 200


async def test_report_api_returns_real_filtered_metrics_and_empty_period(
    client, authorization, test_db,
) -> None:
    with Session(test_db) as session, session.begin():
        category = Category(name="Recorte dos relatórios HTTP")
        session.add(category)
        session.flush()
        category_id = category.id

    employee = authorization[UserRole.EMPLOYEE]
    created = await client.post(
        "/tickets", headers=employee,
        json={
            "title": "Equipamento sem acesso", "description": "Solicitação",
            "category_id": category_id,
        },
    )
    assert created.status_code == 201

    admin = authorization[UserRole.ADMIN]
    params = {
        "period": "7", "category_id": category_id, "technician": "none", "priority": "MEDIUM",
    }
    response = await client.get("/dashboard/reports", headers=admin, params=params)
    assert response.status_code == 200
    report = response.json()
    assert report["total"] == report["opened"] == 1
    assert report["mean_resolution_hours"] is None
    assert len(report["by_day"]) == 7 and report["by_day"][-1]["total"] == 1
    assert report["by_technician"] == [
        {"technician_id": None, "name": "Sem responsável", "total": 1},
    ]

    params["priority"] = "CRITICAL"
    response = await client.get("/dashboard/reports", headers=admin, params=params)
    assert response.status_code == 200
    assert response.json()["total"] == 0 and response.json()["by_day"] == []


async def test_report_tracks_resolution_reopening_and_closure(
    client, authorization, accounts, test_db,
) -> None:
    technician_id = accounts[UserRole.TECHNICIAN][0]
    with Session(test_db) as session, session.begin():
        category = Category(name="Média de resolução HTTP")
        session.add(category)
        session.flush()
        ticket = Ticket(
            title="Falha de acesso", description="Solicitação", category_id=category.id,
            requester_id=accounts[UserRole.EMPLOYEE][0], assignee_id=technician_id,
            priority=TicketPriority.HIGH, status=TicketStatus.IN_PROGRESS,
            created_at=datetime.now(UTC) - timedelta(hours=2, minutes=30),
        )
        session.add(ticket)
        session.flush()
        path = f"/tickets/{ticket.public_id}/status"
        params = {"category_id": category.id, "technician": technician_id, "priority": "HIGH"}

    async def change_status(role: UserRole, status: str) -> dict:
        data = {"status": status}
        if status == "RESOLVED":
            data["solution"] = "Acesso restabelecido"
        response = await client.patch(path, headers=authorization[role], json=data)
        assert response.status_code == 200
        report = await client.get(
            "/dashboard/reports", headers=authorization[UserRole.ADMIN], params=params,
        )
        assert report.status_code == 200
        metrics = report.json()
        assert metrics["total"] == 1
        assert metrics["by_status"] == [{"status": status, "total": 1}]
        if status == "RESOLVED":
            detail = response.json()
            elapsed = (
                datetime.fromisoformat(detail["resolved_at"])
                - datetime.fromisoformat(detail["created_at"])
            )
            assert metrics["resolved"] == 1
            hours = elapsed.total_seconds() / 3600
            assert metrics["mean_resolution_hours"] == pytest.approx(hours)
        return metrics

    await change_status(UserRole.TECHNICIAN, "RESOLVED")
    reopened = await change_status(UserRole.EMPLOYEE, "IN_PROGRESS")
    assert reopened["resolved"] == 0 and reopened["in_progress"] == 1
    assert reopened["mean_resolution_hours"] is None

    resolved = await change_status(UserRole.TECHNICIAN, "RESOLVED")
    closed = await change_status(UserRole.EMPLOYEE, "CLOSED")
    assert closed["resolved"] == 1
    assert closed["mean_resolution_hours"] == resolved["mean_resolution_hours"]


async def test_overview_updates_tickets_and_internal_activity_on_reassignment(
    client, authorization, accounts, password, jwt_secret,
) -> None:
    admin = authorization[UserRole.ADMIN]
    employee = authorization[UserRole.EMPLOYEE]
    first = authorization[UserRole.TECHNICIAN]
    created = await client.post(
        "/users", headers=admin,
        json={
            "name": "Segunda técnica", "email": "dashboard-tech@example.com",
            "role": "technician", "password": password,
        },
    )
    assert created.status_code == 201
    second_id = created.json()["id"]
    second = {"Authorization": f"Bearer {create_access_token(second_id, jwt_secret)}"}

    async def overview(headers: dict) -> dict:
        response = await client.get("/dashboard/overview", headers=headers)
        assert response.status_code == 200
        return response.json()

    before = await overview(first)
    category = await client.post("/categories", headers=admin, json={"name": "Troca de técnico"})
    assert category.status_code == 201
    opened = await client.post(
        "/tickets", headers=employee,
        json={
            "title": "Troca de equipe", "description": "Teste",
            "category_id": category.json()["id"],
        },
    )
    assert opened.status_code == 201
    code = opened.json()["public_id"]
    path = f"/tickets/{code}"
    note = await client.post(f"{path}/notes", headers=admin, json={"content": "Triagem interna"})
    assert note.status_code == 201

    def activity(data: dict) -> list[str]:
        return [
            item["event_type"] for item in data["recent_activity"] if item["public_id"] == code
        ]

    available = await overview(first)
    assert available["metrics"]["opened"] == before["metrics"]["opened"] + 1
    for field in ("active", "on_time"):
        assert available["metrics"]["sla"][field] == before["metrics"]["sla"][field] + 1
    assert activity(available) == ["CREATED"]

    async def assign(technician_id: int, current: dict, other: dict) -> tuple[dict, dict]:
        changed = await client.patch(
            f"{path}/assignment", headers=admin, json={"technician_id": technician_id},
        )
        assert changed.status_code == 200
        assigned = await overview(current)
        assert assigned["recent_tickets"][0]["public_id"] == code
        assert "NOTE" in activity(assigned)
        hidden = await overview(other)
        assert all(item["public_id"] != code for item in hidden["recent_tickets"])
        assert not activity(hidden)
        return assigned, hidden

    await assign(accounts[UserRole.TECHNICIAN][0], first, second)
    reassigned, previous = await assign(second_id, second, first)
    assert previous["metrics"]["total"] == before["metrics"]["total"]
    assert previous["metrics"]["by_status"] == before["metrics"]["by_status"]
    assert previous["metrics"]["sla"] == before["metrics"]["sla"]
    assert reassigned["recent_tickets"][0]["assignee_name"] == "Segunda técnica"
    assert activity(reassigned) == ["REASSIGNED", "ASSIGNED", "NOTE", "CREATED"]
    own = await overview(employee)
    assert activity(own) == ["CREATED"]
    assert "sla" not in own["metrics"]


async def test_overview_limits_rows_and_filters_internal_activity(
    client, authorization, accounts, password, jwt_secret, test_db,
) -> None:
    with Session(test_db) as session, session.begin():
        category = Category(name="Visão geral HTTP")
        session.add(category)
        employee = create_user(
            session,
            UserCreate(
                name="Solicitante da visão geral", email="overview@example.com",
                role=UserRole.EMPLOYEE, password=password,
            ),
        )
        category_id, employee_id = category.id, employee.id

    access_token = create_access_token(employee_id, jwt_secret)
    requester = {"Authorization": f"Bearer {access_token}"}
    admin = authorization[UserRole.ADMIN]
    technician = authorization[UserRole.TECHNICIAN]
    public_ids = []
    for index in range(8):
        response = await client.post(
            "/tickets", headers=requester,
            json={
                "title": f"Chamado recente {index}", "description": "Solicitação",
                "category_id": category_id,
            },
        )
        assert response.status_code == 201
        public_ids.append(response.json()["public_id"])

    path = f"/tickets/{public_ids[-1]}"
    assigned = await client.patch(
        f"{path}/assignment", headers=admin,
        json={"technician_id": accounts[UserRole.TECHNICIAN][0]},
    )
    assert assigned.status_code == 200
    for index in range(9):
        comment = await client.post(
            f"{path}/comments", headers=requester, json={"content": f"Retorno {index}"},
        )
        assert comment.status_code == 201
    note = await client.post(
        f"{path}/notes", headers=technician, json={"content": "Nota da equipe"},
    )
    assert note.status_code == 201

    endpoint = "/dashboard/overview"
    assert (await client.get(endpoint)).status_code == 401
    public = (await client.get(endpoint, headers=requester)).json()
    assert public["metrics"]["total"] == public["metrics"]["opened"] == 8
    assert [row["public_id"] for row in public["recent_tickets"]] == public_ids[-1:-8:-1]
    assert all(row["assignee_name"] is None for row in public["recent_tickets"])
    assert len(public["recent_activity"]) == 16
    assert public["recent_activity"][0]["event_type"] == "COMMENT"
    assert all(not event["internal"] for event in public["recent_activity"])

    other_employee = await client.get(endpoint, headers=authorization[UserRole.EMPLOYEE])
    for key in ("recent_tickets", "recent_activity"):
        assert all(row["public_id"] not in public_ids for row in other_employee.json()[key])
    for headers in (admin, technician):
        staff = (await client.get(endpoint, headers=headers)).json()
        assert staff["recent_tickets"][0]["assignee_name"] == "technician"
        assert staff["recent_activity"][0]["event_type"] == "NOTE"
        assert staff["recent_activity"][0]["internal"] is True
        assert "content" not in staff["recent_activity"][0]
