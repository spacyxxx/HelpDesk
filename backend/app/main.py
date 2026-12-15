import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from .database.session import get_session_factory
from .routers import auth, categories, dashboard, notifications, tickets, users
from .services.notification_delivery import notify_pending_sla
from .services.tickets import TicketActionError

DEMO = os.getenv("HELPDESK_DEMO") == "1" and os.getenv("POSTGRES_DB") == "helpdesk_demo"


def _check_deadlines() -> None:
    with get_session_factory().begin() as session:
        notify_pending_sla(session)


async def _watch_deadlines(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(_check_deadlines)
        except Exception as error:
            logging.getLogger(__name__).error(
                "Falha ao gerar alertas de SLA (%s). Nova tentativa em 30 s.", type(error).__name__
            )
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if DEMO:
        from .seed_demo import initialize_demo

        await asyncio.to_thread(initialize_demo)
    stop = asyncio.Event()
    task = asyncio.create_task(_watch_deadlines(stop))
    try:
        yield
    finally:
        stop.set()
        await task


app = FastAPI(title="HelpDesk", lifespan=lifespan)
app.add_exception_handler(TicketActionError, tickets.ticket_action_error)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(tickets.router)
app.include_router(dashboard.router)
app.include_router(notifications.router)
app.include_router(users.router)
if DEMO:
    from .routers.demo import router as demo_router

    app.include_router(demo_router)
frontend_directory = Path(__file__).with_name("web")


class FrontendStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/static", FrontendStaticFiles(directory=frontend_directory / "static"), name="static")


@app.get("/", include_in_schema=False)
def frontend() -> Response:
    if DEMO:
        page = (frontend_directory / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(
            page.replace('<html lang="pt-BR">', '<html lang="pt-BR" data-demo>'),
            headers={"Cache-Control": "no-store"},
        )
    return FileResponse(frontend_directory / "index.html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request, error: RequestValidationError
) -> JSONResponse:
    details = [
        {"loc": item["loc"], "type": item["type"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": details},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
