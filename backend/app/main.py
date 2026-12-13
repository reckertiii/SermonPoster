from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings, get_settings
from app.database import init_db
from app.routers import auth, files, jobs, settings as settings_router, speakers, users, youtube


def _resolve_static_dir(cfg: Settings) -> Path | None:
    if cfg.static_dir and cfg.static_dir.is_dir():
        return cfg.static_dir.resolve()
    local_dist = (Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()
    if local_dist.is_dir():
        return local_dist
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    cfg = get_settings()
    cfg.ensure_directories()
    init_db(cfg)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="GCF Sermon Poster",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(files.router)
    app.include_router(speakers.router)
    app.include_router(youtube.router)
    app.include_router(settings_router.router)
    app.include_router(jobs.router)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    cfg = get_settings()
    static_dir = _resolve_static_dir(cfg)
    if static_dir:
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_html = static_dir / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found")
            candidate = (static_dir / full_path).resolve()
            if (
                full_path
                and candidate.is_relative_to(static_dir)
                and candidate.is_file()
            ):
                return FileResponse(str(candidate))
            if index_html.is_file():
                return FileResponse(str(index_html))
            raise HTTPException(status_code=404, detail="Frontend bundle not found")

    return app


app = create_app()
