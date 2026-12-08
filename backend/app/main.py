from fastapi import FastAPI

app = FastAPI(title="TechDesk")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
