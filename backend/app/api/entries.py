"""Live workbook routes (PLAN.md §6 Phase 2): status, preview, entries, batches/undo, save.

Every call runs on the single Excel worker thread. Writes need a user name (asked once per
browser in the UI) and go through ``EntryService.commit``: nothing is written unless every entry
passes its checks and every warning is acknowledged.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Callable
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.audit.store import Batch
from app.domain.writes import EntryInput, EntryPlan
from app.excel.adapter import LowMemoryError, NotConnectedError, WorkbookError
from app.service import (
    CommitResult,
    DayView,
    EntryService,
    HeaderFixResult,
    MasterView,
    MedicalPlan,
    MedicalRequest,
    MedicalResult,
    PreviousMonth,
    Status,
    UndoResult,
)

router = APIRouter(prefix="/api")

log = logging.getLogger("labour.excel")
EXCEL_WAIT = 120.0  # seconds before a request gives up on a silent Excel (a full read takes ~20)


class PreviewRequest(BaseModel):
    entries: list[EntryInput] = Field(min_length=1)


class PreviewResponse(BaseModel):
    plans: list[EntryPlan]


class CommitRequest(PreviewRequest):
    user: str = Field(min_length=1)
    dry_run: bool = False
    supervisor: str | None = Field(None, max_length=80)  # whose manpower sheet (paper) this is
    # entries that already belong to a supervisor and keep them ("sheet|calling name" -> name):
    # a correction (e.g. an SQL UPDATE) does not move them to whoever is chosen for the rest
    owners: dict[str, str] | None = Field(None, max_length=5000)


class UserRequest(BaseModel):
    user: str = Field(min_length=1)


class HeaderFixRequest(UserRequest):
    fields: list[Literal["date", "day_type", "sheet_no"]] = Field(min_length=1)
    approve: bool = False  # the user saw the old and new values and said yes


async def run_service(
    request: Request, fn: Callable[[EntryService], Any], wait: float | None = None
) -> Any:
    """Run ``fn(service)`` on the Excel thread and map workbook errors to HTTP errors. A read
    (GET) that finds the connection lost attaches to the workbook again and is tried once more:
    Excel often answers again a moment later (after printing, a dialog). Writes are never repeated.
    """
    service: EntryService = request.app.state.get_service()
    timeout = EXCEL_WAIT if wait is None else wait
    worker = request.app.state.get_worker()
    if (stuck := worker.busy_for()) > STUCK:
        # Excel has not answered the job before for a while: say so now instead of queueing behind
        # it for two minutes (requests piling up behind one stuck call looked like a lost connection)
        raise HTTPException(503, busy_text(stuck))
    try:
        try:
            return await asyncio.wait_for(request.app.state.get_worker().run(fn, service), timeout)
        except NotConnectedError:
            if request.method != "GET":
                raise
            service.disconnect()
            log.info("%s: lost the connection to Excel; attaching again", request.url.path)
            return await asyncio.wait_for(request.app.state.get_worker().run(fn, service), timeout)
    except TimeoutError as exc:
        raise HTTPException(
            504,
            "Excel isn't answering. Check Excel for an open message box or dialog (or a cell "
            "being edited), close it, then try again.",
        ) from exc
    except NotConnectedError as exc:
        service.disconnect()  # reattach on the next call
        raise HTTPException(503, str(exc)) from exc
    except LowMemoryError as exc:  # the page offers "Open it anyway"
        raise HTTPException(507, str(exc)) from exc
    except WorkbookError as exc:
        raise HTTPException(409, str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc


STUCK = 15.0  # seconds a job may hold the Excel thread before new requests are told "busy"


def busy_text(seconds: float) -> str:
    return (
        f"Excel is busy: it has not answered for {seconds:.0f} s. Check Excel for an open dialog or "
        "message box, a cell being edited, or a long calculation, and finish it. The tool waits "
        "for Excel: nothing is lost, the connection is still there."
    )


@router.get("/status", response_model=Status)
async def get_status(request: Request) -> Status:
    if (reason := request.app.state.excel_disabled) is not None:
        return Status(connected=False, error=reason)
    if not request.app.state.has_service():
        return Status(connected=False, error="No workbook chosen yet.")
    # Polled every 10 s: while Excel is busy with a job, answer from the last status at once (with
    # how long Excel has been busy) instead of queueing a call into Excel behind it.
    last: Status | None = getattr(request.app.state, "last_status", None)
    from app import autosave

    on = autosave.enabled(request.app)
    if (busy := request.app.state.get_worker().busy_for()) > 3 and last is not None and last.connected:
        return last.model_copy(update={"excel_busy": round(busy), "autosave": on})
    status = await run_service(request, lambda s: s.status())
    status.autosave = on
    request.app.state.last_status = status
    return status


class AutosaveRequest(BaseModel):
    on: bool


@router.post("/autosave")
def set_autosave(body: AutosaveRequest, request: Request) -> dict:
    """The "Auto-save" switch: kept in the tool's settings (works with the page closed too)."""
    from app import autosave

    autosave.set_enabled(request.app, body.on)
    return {"autosave": body.on}


def unchanged_or_json(request: Request, view: BaseModel, exclude: Any = None) -> Response:
    """``view`` as JSON with an ETag (a hash of the JSON). When the browser already holds the same
    (If-None-Match), only "304 Not Modified" goes back: a re-read of Excel that found nothing new
    (back from Excel, every few minutes all day) costs the screen nothing, instead of the whole of
    Labour Detail or a day sheet parsed and every view built again."""
    body = view.model_dump_json(exclude=exclude).encode()
    tag = f'"{hashlib.blake2b(body, digest_size=12).hexdigest()}"'
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    if tag in request.headers.get("if-none-match", ""):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type="application/json", headers=headers)


@router.get("/master", response_model=MasterView)
async def master(request: Request, fresh: bool = False) -> Response:
    """Workers (Labour Detail order = block order), activity codes, day types, sheets."""
    return unchanged_or_json(request, await run_service(request, lambda s: s.master_view(fresh)))


# Excel's cached formula results stay on the server (they are for verification): about two
# thirds of a day's size, and the screen shows the computed values instead.
WITHOUT_CACHED = {"entries": {"__all__": {"entry": {"cached"}}}}


@router.get("/days/{sheet}", response_model=DayView, response_model_exclude=WITHOUT_CACHED)
async def day(sheet: str, request: Request, fresh: bool = False) -> Response:
    """One day sheet: header with its checks, and every entry with computed values and issues."""
    view = await run_service(request, lambda s: s.day_view(sheet, fresh))
    return unchanged_or_json(request, view, WITHOUT_CACHED)


@router.get("/previous-month", response_model=PreviousMonth)
async def previous_month(request: Request) -> PreviousMonth:
    """The previous month's last day sheets (0, -1, …) for the suggestions on the first days.
    Only the file's path comes from the Excel thread; the file is read beside it."""
    service: EntryService = request.app.state.get_service()
    prev = await run_service(request, lambda s: s.previous_source())
    await run_in_threadpool(service.load_previous, prev)
    return service.previous_month_view()


@router.post("/days/{sheet}/header-fix", response_model=HeaderFixResult)
async def header_fix(sheet: str, body: HeaderFixRequest, request: Request) -> HeaderFixResult:
    """Write the expected date / day type / sheet number (F3, H3, F4). Needs ``approve``: header
    cells are outside the normal input cells (PLAN.md §2 rule 2)."""
    if not body.approve:
        raise HTTPException(422, "A header fix needs the user's explicit approval.")
    return await run_service(request, lambda s: s.fix_header(sheet, body.fields, body.user))


class MedicalWriteRequest(MedicalRequest):
    user: str = Field(min_length=1)
    approve: bool = False  # adding a Labour Detail row needs the user's explicit approval


@router.post("/medical/preview", response_model=MedicalPlan)
async def medical_preview(body: MedicalRequest, request: Request) -> MedicalPlan:
    """The medical line, its Labour Detail row (new or existing), the dates and every check."""
    return await run_service(request, lambda s: s.medical_preview(body))


@router.post("/medical", response_model=MedicalResult)
async def medical(body: MedicalWriteRequest, request: Request) -> MedicalResult:
    """Add '<base> M' to Labour Detail if needed (one batch), then write the days (another)."""
    if not body.approve:
        raise HTTPException(422, "Medical leave needs the user's explicit approval.")
    req = MedicalRequest(**body.model_dump(exclude={"user", "approve"}))
    return await run_service(request, lambda s: s.medical_leave(req, body.user))


@router.post("/preview", response_model=PreviewResponse)
async def preview(body: PreviewRequest, request: Request) -> PreviewResponse:
    """Plan and check entries against the cached sheets (fast; for typing); writes nothing.
    A commit re-reads the sheets and checks again."""
    return PreviewResponse(plans=await run_service(request, lambda s: s.preview(body.entries)))


@router.post("/entries", response_model=CommitResult)
async def commit(body: CommitRequest, request: Request) -> CommitResult:
    """Write a batch (or check it with ``dry_run``). Status ``rejected`` lists what blocks it."""
    return await run_service(
        request,
        lambda s: s.commit(
            body.entries,
            body.user,
            dry_run=body.dry_run,
            supervisor=body.supervisor,
            owners=body.owners,
        ),
    )


@router.get("/batches", response_model=list[Batch])
async def batches(request: Request, limit: int = 20) -> list[Batch]:
    return await run_service(request, lambda s: s.recent_batches(min(max(limit, 1), 200)))


@router.post("/batches/{batch_id}/undo", response_model=UndoResult)
async def undo(batch_id: int, body: UserRequest, request: Request) -> UndoResult:
    return await run_service(request, lambda s: s.undo(batch_id, body.user))


@router.post("/save")
async def save(request: Request) -> dict[str, bool]:
    """Save the workbook in Excel (only on the user's request, PLAN.md §8)."""
    await run_service(request, lambda s: s.save())
    return {"saved": True}
