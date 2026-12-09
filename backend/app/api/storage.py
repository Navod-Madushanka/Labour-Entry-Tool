"""``/api/storage``: the space the tool uses on this PC, and "Clean up now" (housekeeping)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request

from app import housekeeping

router = APIRouter(prefix="/api/storage")


@router.get("", response_model=housekeeping.Usage)
async def usage(request: Request) -> housekeeping.Usage:
    return await asyncio.to_thread(housekeeping.usage, request.app)


@router.post("/clean", response_model=housekeeping.Cleaned)
async def clean(request: Request) -> housekeeping.Cleaned:
    return await asyncio.to_thread(housekeeping.run, request.app)
