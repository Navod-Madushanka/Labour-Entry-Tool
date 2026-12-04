"""Printing time cards (``/api/timecards``): one card per calling name, printed by Excel.

For each name the job writes it into the time card's Calling Name cell, lets Excel fill the card,
and prints the sheet with the page setup and printer chosen in Excel (no print dialog). It runs
card by card on the Excel thread, so it can be paused, resumed or stopped between cards; at the
end the cell gets its original value back. After a stop (or a printer error) the job keeps the
names not printed yet, and "continue" prints those, not the whole list again. Nothing is saved.
"""

from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.entries import run_service
from app.excel.adapter import WorkbookError
from app.service import EntryService, EpfFixed, TimeCardSheet
from app.timecards import MAX_LIST_BYTES, names_from_file

router = APIRouter(prefix="/api/timecards")

PAUSE = 1.0  # seconds between cards: lets the print queue take each job in turn


class PrintRequest(BaseModel):
    sheet: str
    cell: str
    names: list[str] = Field(min_length=1, max_length=2000)
    copies: int = Field(1, ge=1, le=5)
    user: str = Field(min_length=1)


class Job(BaseModel):
    running: bool = False
    practice: bool = False
    sheet: str | None = None
    total: int = 0
    done: int = 0
    current: str | None = None
    printed: list[str] = Field(default_factory=list)
    stopped: bool = False
    paused: bool = False  # pause asked: waits after the card being printed (current) is done
    left: list[str] = Field(default_factory=list)  # not printed yet, after a stop or an error
    error: str | None = None
    user: str | None = None


class _State:
    def __init__(self) -> None:
        self.job = Job()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.lock = threading.Lock()
        self.body: PrintRequest | None = None  # the last job's request (for continue)


def _state(request: Request) -> _State:
    if not hasattr(request.app.state, "timecards"):
        request.app.state.timecards = _State()
    return request.app.state.timecards


@router.get("", response_model=list[TimeCardSheet])
async def sheets(request: Request) -> list[TimeCardSheet]:
    return await run_service(request, lambda s: s.timecard_sheets())


class EpfRequest(BaseModel):
    sheet: str
    cell: str  # the card's calling name cell (the lookup's key)
    undo: EpfFixed | None = None  # put back what the fix replaced


@router.post("/epf", response_model=EpfFixed | None)
async def fix_epf(body: EpfRequest, request: Request) -> EpfFixed | None:
    """The card's EPF No. looked up from Labour Detail (one cell of that one card sheet), or that
    cell put back as it was (undo)."""
    if _state(request).job.running:
        raise HTTPException(409, "Cards are printing: wait until they are done.")
    if body.undo is not None:
        u = body.undo
        await run_service(request, lambda s: s.undo_timecard_epf(body.sheet, body.cell, u.cell, u.before))
        return None
    return await run_service(request, lambda s: s.fix_timecard_epf(body.sheet, body.cell))


class NameList(BaseModel):
    names: list[str]  # in the file's order; ones not in Labour Detail are kept, to be shown
    source: str  # where in the file they were found, e.g. "Sheet1, column A"


@router.post("/list", response_model=NameList)
async def name_list(request: Request, filename: str = Query(...)) -> NameList:
    """A list of calling names from an Excel (.xlsx) or .csv file sent as the request body. The file
    is only read, in memory: nothing is saved."""
    data = await request.body()
    if not data:
        raise HTTPException(422, "The file is empty.")
    if len(data) > MAX_LIST_BYTES:
        raise HTTPException(413, "The file is too large for a list of names.")
    known = await run_service(request, lambda s: {w.calling_name for w in s.master().workers})
    try:
        names, source = names_from_file(filename, data, known)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # not a workbook, damaged
        raise HTTPException(422, f"Could not read {filename} ({exc}).") from exc
    return NameList(names=names, source=source)


@router.get("/job", response_model=Job)
def job(request: Request) -> Job:
    return _state(request).job


@router.post("/stop", response_model=Job)
def stop(request: Request) -> Job:
    _state(request).stop.set()
    return _state(request).job


@router.post("/pause", response_model=Job)
def pause(request: Request) -> Job:
    """Wait after the card being printed; resume goes on with the next one."""
    st = _state(request)
    if st.job.running:
        st.pause.set()
        st.job.paused = True
    return st.job


@router.post("/resume", response_model=Job)
async def resume(request: Request) -> Job:
    """Go on after a pause; after a stop or an error, print the cards not printed yet."""
    st = _state(request)
    with st.lock:
        if st.job.running:
            st.pause.clear()
            st.job.paused = False
            return st.job
        if not st.job.left or st.body is None:
            raise HTTPException(409, "Nothing left to print.")
        body = st.body.model_copy(update={"names": st.job.left})
        service: EntryService = request.app.state.get_service()
        original = await run_service(request, lambda s: s.timecard_cell(body.sheet, body.cell))
        st.stop.clear()
        st.pause.clear()
        prev = st.job
        st.job = prev.model_copy(update={"running": True, "stopped": False, "paused": False,
                                         "error": None, "left": [], "current": None,
                                         "printed": list(prev.printed)})  # fmt: skip
    worker = request.app.state.worker
    threading.Thread(target=_run, args=(st, worker, service, body, original), daemon=True).start()
    return st.job


@router.post("/print", response_model=Job)
async def start(body: PrintRequest, request: Request) -> Job:
    st = _state(request)
    with st.lock:
        if st.job.running:
            raise HTTPException(409, "Time cards are already printing. Wait, or press Stop.")
        service: EntryService = request.app.state.get_service()
        known = await run_service(request, lambda s: {w.calling_name for w in s.master().workers})
        missing = [n for n in body.names if n not in known]
        if missing:
            raise HTTPException(422, f"Not in Labour Detail: {', '.join(missing[:10])}")
        original = await run_service(request, lambda s: s.timecard_cell(body.sheet, body.cell))
        st.stop.clear()
        st.pause.clear()
        st.body = body
        st.job = Job(running=True, practice=service.mode == "demo", sheet=body.sheet,
                     total=len(body.names), user=body.user)  # fmt: skip
    worker = request.app.state.worker
    threading.Thread(target=_run, args=(st, worker, service, body, original), daemon=True).start()
    return st.job


def _run(st: _State, worker, service: EntryService, body: PrintRequest, original) -> None:
    job = st.job
    i = 0
    try:
        for i, name in enumerate(body.names):
            job.current = None
            while st.pause.is_set() and not st.stop.is_set():  # paused between cards
                time.sleep(0.1)
            if st.stop.is_set():
                job.stopped = True
                break
            job.current = name
            worker.call(service.print_timecard, body.sheet, body.cell, name, body.copies)
            job.printed.append(name)
            job.done += 1
            i += 1
            time.sleep(0.15 if job.practice else PAUSE)
    except (WorkbookError, KeyError, ValueError) as exc:
        job.error = str(exc)
    except Exception as exc:  # keep the job state truthful whatever happens
        job.error = f"Printing stopped: {exc}"
    finally:
        job.left = list(body.names[i:]) if (job.stopped or job.error) else []
        job.paused = False
        st.pause.clear()
        try:
            worker.call(service.restore_timecard_cell, body.sheet, body.cell, original)
        except Exception as exc:
            job.error = (
                job.error + " " if job.error else ""
            ) + f"Could not put back {body.cell}: {exc}"
        job.current = None
        job.running = False
