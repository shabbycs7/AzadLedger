"""Azad Ledger Agent backend.   uvicorn app.main:app --reload"""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from . import website
from .agents import orchestrator
from .agents.monitoring import scan
from .clock import now
from .config import get_settings
from .db import SessionLocal
from .services import english
from .routers import admin, auth, cases, directory, lawyers, legal, tools, worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("azad_ledger")


def _scan_once() -> None:
    with SessionLocal() as db:
        res = scan(db, now())
        if res["referrals_with_action"]:
            log.info("monitoring acted on %s referral(s)", len(res["referrals_with_action"]))


async def _monitor(minutes: int) -> None:
    while True:
        try:
            await asyncio.to_thread(_scan_once)
        except Exception:
            log.exception("monitoring pass failed; trying again later")
        await asyncio.sleep(minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    if s.is_production and (s.demo_mode or s.open_dashboards or not s.cookie_secure):
        raise RuntimeError("In production set DEMO_MODE=false, OPEN_DASHBOARDS=false and COOKIE_SECURE=true, and serve over HTTPS.")
    if s.open_dashboards:
        log.warning("OPEN_DASHBOARDS is on: anyone using this computer can open the staff dashboards without a password. For demonstrations only.")
    tasks = [asyncio.create_task(asyncio.to_thread(orchestrator.recover))]
    if s.monitoring_interval_minutes > 0:
        tasks.append(asyncio.create_task(_monitor(s.monitoring_interval_minutes)))
    english.in_background(after=20)
    yield
    for t in tasks:
        t.cancel()
    orchestrator.shutdown()


settings = get_settings()
app = FastAPI(title="Azad Ledger Agent", version="4.0.0", lifespan=lifespan, docs_url=None if settings.is_production else "/docs", redoc_url=None, openapi_url=None if settings.is_production else "/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "Authorization", "X-Azad-Ledger"])


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith("/api"):
        resp.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc: RequestValidationError):
    """Plain-language message; submitted values are not echoed back or logged."""
    parts = []
    for err in exc.errors()[:5]:
        field = " ".join(str(x) for x in err["loc"] if x not in ("body", "query", "path")).replace("_", " ")
        parts.append(f"{field}: {err['msg'].removeprefix('Value error, ')}" if field else err["msg"].removeprefix("Value error, "))
    return JSONResponse({"detail": "Please check: " + "; ".join(parts)}, status_code=422)


@app.exception_handler(Exception)
async def crashed(request: Request, exc: Exception):
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Something went wrong on our side. Please try again."}, status_code=500)


@app.get("/api/health", tags=["Health"])
def health() -> dict:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok", "demo_mode": settings.demo_mode}


for r in (auth, worker, cases, directory, legal, lawyers, tools, admin):
    app.include_router(r.router)

if settings.site_dir:
    website.serve(app, settings.site_dir)
