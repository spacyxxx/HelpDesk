from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .routers import auth, categories, tickets, users
from .services.tickets import TicketActionError

app = FastAPI(title="HelpDesk")
app.add_exception_handler(TicketActionError, tickets.ticket_action_error)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(tickets.router)
app.include_router(users.router)
frontend_directory = Path(__file__).with_name("web")
app.mount("/static", StaticFiles(directory=frontend_directory / "static"), name="static")


@app.get("/", include_in_schema=False)
def frontend() -> FileResponse:
    return FileResponse(frontend_directory / "index.html")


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
