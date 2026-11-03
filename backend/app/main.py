import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import ai, alerts, dashboard, data_sources, imports, inventory, logistics, prices, purchase_orders, reports, rpa, settings, suppliers, work_orders
from app.core.config import settings as app_settings
from app.core.database import SessionLocal, init_db
from app.services.mock_data_service import seed_if_empty
from app.services.rpa_service import ensure_runtime
from app.workers.file_watcher import FileWatcher

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("scia")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    ensure_runtime()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    watcher = FileWatcher()
    watcher.start()
    yield
    watcher.stop()


app = FastAPI(title="SCIA 供应链智能监控", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[item.strip() for item in app_settings.cors_origins.split(",") if item.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (
    dashboard,
    inventory,
    purchase_orders,
    suppliers,
    logistics,
    prices,
    alerts,
    work_orders,
    ai,
    rpa,
    data_sources,
    imports,
    reports,
    settings,
):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    logger.exception("请求失败 %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": f"系统处理失败：{exc}"})
