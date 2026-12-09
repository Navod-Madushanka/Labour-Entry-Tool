"""``/api/profile``: the profile to take to another PC, and taking one in (app/profile.py)."""

from __future__ import annotations

import asyncio
import datetime as dt
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import profile

router = APIRouter(prefix="/api/profile")


def _paths(request: Request) -> tuple[Path, Path | None]:
    cfg = request.app.state.config
    return Path(cfg.audit.db), Path(cfg.history_db) if getattr(cfg, "history_db", None) else None


class ExportRequest(BaseModel):
    browser: dict[str, str] = Field(default_factory=dict)  # the page's own data (labour.* keys)


@router.post("/export")
async def export(body: ExportRequest, request: Request) -> Response:
    audit, history = _paths(request)
    browser = {k: v for k, v in body.browser.items() if k.startswith("labour.")}
    data = await asyncio.to_thread(
        profile.export, audit, history, request.app.state.session.settings, browser
    )
    name = f"Labour Entry Tool profile {dt.date.today():%Y-%m-%d}.ltprofile"
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})  # fmt: skip


@router.post("/import", response_model=profile.ImportResult)
async def take_in(request: Request) -> profile.ImportResult:
    data = await request.body()
    if not data:
        raise HTTPException(422, "The file is empty.")
    if len(data) > profile.MAX_BYTES:
        raise HTTPException(413, "The file is too large for a profile.")
    audit, history = _paths(request)
    try:
        return await asyncio.to_thread(
            profile.take_in, data, audit, history, request.app.state.session.settings
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
