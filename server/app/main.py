"""Point d'entrée du serveur Mind the Gap."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import routes_admin, routes_auth, routes_lessons, routes_me, routes_sessions
from app.auth.service import AuthError, ensure_admin
from app.config import get_settings
from app.data import db as database

API_VERSION = 1
SERVER_DIR = Path(__file__).resolve().parent.parent
log = logging.getLogger("mind_the_gap")


def run_migrations(url: str) -> None:
    cfg = Config(str(SERVER_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(SERVER_DIR / "migrations"))
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    run_migrations(settings.database_url)
    database.init_engine(settings.database_url)
    with next(database.get_db()) as db:
        link = ensure_admin(db)
    if link:
        log.warning("Compte admin à activer : ouvre ce lien pour obtenir ton mot de passe :\n%s", link)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Mind the Gap", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Api-Version"],
        max_age=600,
        # Chrome : une page publique (github.io) qui appelle une adresse privée (le Mac via Tailscale)
        allow_private_network=True,
    )

    @app.exception_handler(AuthError)
    async def auth_error_handler(_: Request, exc: AuthError):
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)

    @app.exception_handler(HTTPException)
    async def http_error_handler(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
        return JSONResponse(detail, status_code=exc.status_code)

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/v1/version")
    def version():
        return {"api": API_VERSION, "server": app.version}

    for router in (routes_auth.router, routes_me.router, routes_admin.router, routes_sessions.router, routes_lessons.router):
        app.include_router(router, prefix="/api/v1")
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
