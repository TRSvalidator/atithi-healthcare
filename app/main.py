"""Atithi OS Healthcare Edition — WhatsApp-native hospital routing backend."""

from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import settings
from app.core.auth import COOKIE_NAME, auth_required, read_session
from app.core.db import init_db
from app.core.his import his_client
from app.core.llm import enabled as llm_enabled
from app.core.router import engine
from app.core.whatsapp_client import sender
from app.routers import auth, tickets, whatsapp

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


async def _sla_worker() -> None:
    while True:
        await asyncio.sleep(settings.sla_sweep_interval_seconds)
        await asyncio.to_thread(engine.run_escalation_sweep)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(_sla_worker())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title=settings.app_name, version="1.1.0", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(whatsapp.router)
app.include_router(tickets.router)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/health")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": settings.app_name,
        "whatsapp_delivery": "twilio" if sender.enabled else "logged",
        "classifier": "llm+rules" if llm_enabled() else "rules",
        "staff_auth": auth_required(),
    }


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "login.html", {"app_name": settings.app_name})


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    if auth_required():
        token = request.cookies.get(COOKIE_NAME)
        if token is None or read_session(token) is None:
            return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "app_name": settings.app_name,
            "patients": his_client.all_patients(),
        },
    )
