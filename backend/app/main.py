from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .routers import auth, categories, tickets, users
from .services.tickets import TicketActionError

app = FastAPI(title="HelpDesk")
app.add_exception_handler(TicketActionError, tickets.ticket_action_error)
app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(tickets.router)
app.include_router(users.router)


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
