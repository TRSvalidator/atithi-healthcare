"""Atithi OS Healthcare Edition — V1 routing backend."""

from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.core.his import his_client
from app.core.router import engine
from app.routers import tickets, whatsapp

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


async def _sla_worker() -> None:
    while True:
        await asyncio.sleep(settings.sla_sweep_interval_seconds)
        await asyncio.to_thread(engine.run_escalation_sweep)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_sla_worker())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.include_router(whatsapp.router)
app.include_router(tickets.router)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "app_name": settings.app_name,
            "patients": his_client.all_patients(),
        },
    )
