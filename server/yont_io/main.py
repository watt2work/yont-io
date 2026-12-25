import asyncio
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.sessions import SessionMiddleware

from . import (
    CORE_VERSION,
    admin,
    admin_access,
    admin_analytics,
    admin_billing,
    admin_costs,
    admin_development,
    admin_mail,
    admin_operations,
    admin_users,
    ai,
    artifact_jobs,
    artifacts,
    auth,
    dataport,
    event_console,
    event_reports,
    explorer,
    explorer_requests,
    extensions,
    feedback,
    feedback_fde,
    forge,
    landing,
    login,
    notifications,
    plant_cards,
    report_voice,
    studies,
    study_worker,
    trend,
    vision,
    workspace,
)
from .config import settings
from .db import connect, start_pools, stop_pools
from .domain import initialize as initialize_domain
from .domain.api import router as domain_router
from .install import initialize_install
from .observability import BodyLimit, RequestContext, configure_logging


@asynccontextmanager
async def lifespan(app):
    settings.validate()
    configure_logging(settings.log_level)
    initialize_install()
    try:
        if not settings.platform_sites:
            initialize_domain(settings.database_url, settings.journal_url, settings.site_id, seed=settings.seed)
            notifications.install()
            start_pools()
            stop = asyncio.Event()
            interrupt = threading.Event()  # tells the blocking feedback recovery to yield at its next stage
            scans = asyncio.create_task(study_worker.run(stop))
            maintenance = asyncio.create_task(admin_operations.scheduler(stop))
            tasks = [scans, maintenance]
            recovery = asyncio.create_task(asyncio.to_thread(feedback_fde.resume, interrupt))
            try:
                yield
            finally:
                stop.set()
                interrupt.set()
                await asyncio.gather(recovery, *tasks)
        else:
            start_pools()
            yield
    finally:
        stop_pools()


app = FastAPI(
    title="yont.io",
    version=CORE_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/v1/openapi.json",
)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie=settings.cookie_name + "_oidc",
    https_only=settings.secure_cookies,
    same_site="lax",
    max_age=600,
)


@app.middleware("http")
async def origins(request: Request, call_next):
    path = request.url.path
    if settings.artifact_origin and request.url.hostname == urlsplit(settings.artifact_origin).hostname:
        if not path.startswith("/artifact-view/"):
            return JSONResponse({"detail": "Köken kapsamı dışında."}, status_code=404)
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and origin not in settings.allowed_origins:
            # The development server proxies the application API from its own loopback origin.
            dev = settings.mode == "pilot" and origin in {"http://127.0.0.1:5173", "http://127.0.0.1:4173"}
            if not dev:
                return JSONResponse({"detail": "İstek kökeni geçersiz."}, status_code=403)
    response = await call_next(request)
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


app.add_middleware(BodyLimit)
app.add_middleware(RequestContext)  # added last = outermost: every response, even a 403 from above, is logged

if settings.identity_url:
    app.add_api_route("/api/v1/session", auth.me, methods=["GET"])
else:
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(login.router, prefix="/api/v1")
    app.include_router(admin_users.router, prefix="/api/v1")
    app.include_router(admin_analytics.router, prefix="/api/v1/session")
    app.include_router(landing.router, prefix="/api/v1")
    app.include_router(dataport.account, prefix="/api/v1")

for router in [] if settings.platform_sites else [
    workspace.router,
    feedback.router,
    feedback_fde.router,
    plant_cards.router,
    studies.router,
    vision.router,
    trend.router,
    dataport.router,
    report_voice.router,
    explorer.router,
    explorer_requests.router,
    event_console.router,
    event_reports.router,
    domain_router,
    admin.router,
    admin_access.router,
    admin_billing.router,
    admin_costs.router,
    admin_development.router,
    admin_mail.router,
    admin_operations.router,
    artifacts.router,
    artifact_jobs.router,
    extensions.router,
    forge.router,
    notifications.router,
    ai.router,
]:
    app.include_router(router, prefix="/api/v1")
if not settings.platform_sites:
    app.include_router(admin_analytics.router, prefix="/api/v1/admin")
    app.include_router(artifacts.viewer)


def trial_installed():
    from importlib.util import find_spec

    return find_spec("yont_io.santralpilot") is not None


def require_simulation():
    if not settings.synthetic:
        raise HTTPException(404)


# The site image does not ship the trial handlers or their example records.
if not settings.site_only and trial_installed():
    from . import santralpilot

    app.include_router(santralpilot.router, prefix="/api/v1", dependencies=[Depends(require_simulation)])


@app.get("/health/live")
def live():
    return {"status": "up"}


@app.get("/health/fleet")
def fleet_health():
    if not (settings.fleet_demo and settings.platform_sites and settings.fleet_progress_file):
        raise HTTPException(404)
    try:
        source_time = int(Path(settings.fleet_progress_file).read_text())
    except (ValueError, OSError):
        source_time = 0
    # This is the oldest acknowledged source time across all hosted demo facilities.
    fresh = 0 <= time.time() - source_time <= 60
    return JSONResponse({"status": "ready" if fresh else "unavailable", "source_time": source_time},
                        status_code=200 if fresh else 503, headers={"Cache-Control": "no-store"})


@app.get("/health/ready")
def ready():
    failed = []
    for name, dsn in (("database", None), ("journal", settings.journal_url)):
        if name == "journal" and not dsn:
            continue  # a platform portal has no journal of its own
        try:
            with connect(dsn) as db:
                db.execute("SELECT 1")
        except psycopg.Error:
            failed.append(name)
    if failed:
        return JSONResponse({"status": "unavailable", "failed": failed}, status_code=503)
    return {
        "status": "ready",
        "version": app.version,
        "distribution": "synthetic" if settings.synthetic else "site",
        "revision": settings.revision,
    }


@app.get("/{path:path}", include_in_schema=False)
def web(path: str, request: Request):
    if path.startswith(("api/", "health/", "artifact-view/", "sites/")):
        raise HTTPException(404)
    base = settings.web_dist.resolve()
    resource = (base / path).resolve()
    if not resource.is_relative_to(base) or path.startswith("."):
        raise HTTPException(404)
    # Block bookmarks and stale files before trying the filesystem or the SPA fallback.
    route = resource.relative_to(base).as_posix().casefold()
    if any(route == name or route.startswith(name + "/") for name in (
        "case-images", "santralpilot/c01", "hydro-observe", "cfb-observe",
    )):
        return JSONResponse(
            {"detail": "Content withdrawn for source review. İçerik kaynak incelemesi için yayından çekildi."},
            status_code=410, headers={"Cache-Control": "no-store"},
        )
    if route.startswith("scenes/"):
        if settings.platform_sites:
            raise HTTPException(404)
        principal = auth.get_principal(request)
        auth.require_site(principal, settings.site_id)
        with connect() as db:
            ids = [
                r["id"]
                for r in db.execute(
                    "SELECT id FROM sw_asset WHERE site_id=%s", (settings.site_id,)
                ).fetchall()
            ]
        if principal.equipment_ids is not None and not set(ids) <= principal.equipment_ids:
            raise HTTPException(403, "Bu sahne için ekipman izni gerekli.")
    if resource.is_file():
        return FileResponse(
            resource,
            media_type="image/webp" if resource.suffix.lower() == ".webp" else None,
            headers={"Cache-Control": "private, no-store"} if route.startswith("scenes/") else {},
        )
    index = base / "index.html"
    if "." in Path(path).name or not index.is_file():
        raise HTTPException(404)
    if (
        settings.legacy_site_target in settings.platform_sites
        and settings.site_id not in settings.platform_sites
        and request.query_params.getlist("site") == [settings.site_id]
    ):
        query = request.url.include_query_params(site=settings.legacy_site_target).query
        return RedirectResponse("?" + query, status_code=307, headers={"Cache-Control": "no-store"})
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
