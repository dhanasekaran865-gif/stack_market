from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.auction_engine import process_expired_auctions
from app.config import get_settings
from app.database import DemoSessionLocal, SessionLocal, init_db
from app.demo_service import ensure_demo_seeded, stop_demo_simulation
from app.routers import admin, auctions, auth, demo, public, team, ws
from app.seed import seed_core_data
from app.ws_manager import demo_ws_manager, ws_manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger("stack_market")


async def _timer_watcher_loop():
    while True:
        try:
            await process_expired_auctions(SessionLocal, manager=ws_manager, namespace="prod")
            await process_expired_auctions(DemoSessionLocal, manager=demo_ws_manager, namespace="demo")
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Timer watcher error: %s", exc)
        await asyncio.sleep(0.5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    init_db()
    db = SessionLocal()
    try:
        seed_core_data(db, is_demo=False)
    finally:
        db.close()

    ensure_demo_seeded()

    timer_task = None
    if settings.ENABLE_BACKGROUND_TIMER:
        timer_task = asyncio.create_task(_timer_watcher_loop())
        logger.info("Authoritative server-side auction timer watcher started.")

    yield

    stop_demo_simulation()
    if timer_task:
        timer_task.cancel()
        try:
            await timer_task
        except asyncio.CancelledError:
            pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description="Real-time technology auction platform for 40 teams across 4 simultaneous groups.",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(admin.router)
    app.include_router(auctions.router)
    app.include_router(team.router)
    app.include_router(public.router)
    app.include_router(demo.router)
    app.include_router(ws.router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "service": "STACK MARKET API"}

    return app


app = create_app()
