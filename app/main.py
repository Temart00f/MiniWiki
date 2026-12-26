import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, demo
from .export import router as export_router
from .pages import router
from .storage import database, initialize


@asynccontextmanager
async def lifespan(app):
    initialize()
    auth.bootstrap()
    if os.getenv("WIKI_DEMO") == "1":
        demo.seed()
    yield


app = FastAPI(
    title="MiniWiki",
    version="1.0",
    docs_url="/api/docs",
    redoc_url=None,
    lifespan=lifespan,
)
app.include_router(auth.router)
app.include_router(export_router)
app.include_router(router)


@app.get("/health", tags=["Сервис"])
def health():
    """Проверить подключение к таблице страниц."""
    with database() as db:
        db.execute("SELECT id FROM pages LIMIT 1")
        return {"ok": True}


@app.exception_handler(RequestValidationError)
async def bad_request(request, exc):
    """Не возвращать введённый пароль и тело запроса при ошибке полей."""
    error = exc.errors()[0]
    field = str(error["loc"][-1])
    message = error["msg"].removeprefix("Value error, ")
    if field == "password":
        message = "Проверьте длину пароля"
    if field == "username":
        message = "Логин может содержать латиницу, цифры и знаки . _ -"
    return JSONResponse({"detail": message}, status_code=422)


STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def safety_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path == "api" or path.startswith("api/"):
        raise HTTPException(404, "Неизвестный метод")
    return FileResponse(STATIC / "index.html")
