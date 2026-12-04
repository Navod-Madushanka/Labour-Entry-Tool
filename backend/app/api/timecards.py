"""Printing time cards (``/api/timecards``): one card per calling name, printed by Excel.

For each name the job writes it into the time card's Calling Name cell, lets Excel fill the card,
and prints the sheet with the page setup and printer chosen in Excel (no print dialog). It runs
card by card on the Excel thread, so it can be paused, resumed or stopped between cards; at the
end the cell gets its original value back. After a stop (or a printer error) the job keeps the
names not printed yet, and "continue" prints those, not the whole list again. Nothing is saved.
"""

from __future__ import annotations

import asyncio
import threading
import time

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.entries import EXCEL_WAIT, STUCK, busy_text, run_service
from app.excel.adapter import WorkbookError
from app.service import EntryService, EpfFixed, TimeCardSheet
from app.timecards import MAX_LIST_BYTES, names_from_file

router = APIRouter(prefix="/api/timecards")

PAUSE = 1.0  # seconds between cards: lets the print queue take each job in turn


class PrintRequest(BaseModel):
    sheet: str
    cell: str
    epf_cell: str | None = None  # fill in each worker's EPF No. there (put back after the run)
    names: list[str] = Field(min_length=1, max_length=2000)
    copies: int = Field(1, ge=1, le=5)
    user: str = Field(min_length=1)


class PrintPart(BaseModel):
    """One workbook's share of a run over every open workbook."""

    workbook: str
    sheet: str
    cell: str
    names: list[str] = Field(min_length=1, max_length=2000)
    epf_cell: str | None = None


class PrintAllRequest(BaseModel):
    parts: list[PrintPart] = Field(min_length=1, max_length=20)
    copies: int = Field(1, ge=1, le=5)
    user: str = Field(min_length=1)


class Job(BaseModel):
    running: bool = False
    practice: bool = False
    sheet: str | None = None
    workbook: str | None = None  # the workbook being printed from (a run over several)
    workbooks: int = 1  # how many workbooks the run covers
    total: int = 0
    done: int = 0
    current: str | None = None
    printed: list[str] = Field(default_factory=list)
    stopped: bool = False
    paused: bool = False  # pause asked: waits after the card being printed (current) is done
    left: list[str] = Field(default_factory=list)  # not printed yet, after a stop or an error
    error: str | None = None
    user: str | None = None
    epf_filled: int = 0  # cards the tool typed the EPF No. on
    no_epf: list[str] = Field(default_factory=list)  # printed with it blank: none in Labour Detail


class _State:
    def __init__(self) -> None:
        self.job = Job()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.lock = threading.Lock()
        self.left: list[_Part] = []  # what a stopped run has not printed yet (for continue)


class _Part:
    """Cards to print from one workbook: its service, card sheet, calling name cell and names."""

    def __init__(self, workbook: str | None, service: EntryService, sheet: str, cell: str,
                 names: list[str], copies: int, epf_cell: str | None = None) -> None:  # fmt: skip
        self.workbook, self.service, self.sheet, self.cell = workbook, service, sheet, cell
        self.names, self.copies, self.epf_cell = list(names), copies, epf_cell

    def rest(self, names: list[str]) -> _Part:
        return _Part(self.workbook, self.service, self.sheet, self.cell, names, self.copies,
                     self.epf_cell)  # fmt: skip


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
        if not st.job.left or not st.left:
            raise HTTPException(409, "Nothing left to print.")
        parts = st.left
        st.stop.clear()
        st.pause.clear()
        prev = st.job
        st.job = prev.model_copy(update={"running": True, "stopped": False, "paused": False,
                                         "error": None, "left": [], "current": None,
                                         "printed": list(prev.printed)})  # fmt: skip
    _launch(request, st, parts)
    return st.job


def _launch(request: Request, st: _State, parts: list[_Part]) -> None:
    worker = request.app.state.worker
    threading.Thread(target=_run, args=(st, worker, parts), daemon=True).start()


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
        # a time card sheet and a single cell, never a day sheet (422 otherwise), before anything
        await run_service(request, lambda s: s._check_card_target(body.sheet, body.cell))
        if body.epf_cell:
            await run_service(request, lambda s: s.check_epf_target(body.sheet, body.cell, body.epf_cell))
        st.stop.clear()
        st.pause.clear()
        parts = [_Part(None, service, body.sheet, body.cell, body.names, body.copies, body.epf_cell)]
        st.job = Job(running=True, practice=service.mode == "demo", sheet=body.sheet,
                     total=len(body.names), user=body.user)  # fmt: skip
    _launch(request, st, parts)
    return st.job


@router.post("/print-all", response_model=Job)
async def start_all(body: PrintAllRequest, request: Request) -> Job:
    """One run over several open workbooks: each part's cards from its own workbook's card sheet,
    one workbook after the other; pause, stop and continue work across them."""
    st = _state(request)
    books = request.app.state.session.books
    with st.lock:
        if st.job.running:
            raise HTTPException(409, "Time cards are already printing. Wait, or press Stop.")
        parts = []
        for part in body.parts:
            book = books.get(part.workbook)
            if book is None or book.service is None:
                raise HTTPException(409, f"{part.workbook} is not open in the tool.")
            service = book.service
            try:
                service._check_card_target(part.sheet, part.cell)
            except ValueError as exc:
                raise HTTPException(422, f"{part.workbook}: {exc}") from exc
            if part.epf_cell:
                try:
                    await asyncio.wait_for(request.app.state.get_worker().run(
                        lambda s, p=part: s.check_epf_target(p.sheet, p.cell, p.epf_cell), service), EXCEL_WAIT)
                except (ValueError, WorkbookError) as exc:
                    raise HTTPException(422, f"{part.workbook}: {exc}") from exc
            known = await asyncio.wait_for(
                request.app.state.get_worker().run(lambda s: {w.calling_name for w in s.master().workers}, service),
                EXCEL_WAIT,
            )
            missing = [n for n in part.names if n not in known]
            if missing:
                raise HTTPException(422, f"Not in Labour Detail of {part.workbook}: {', '.join(missing[:10])}")
            parts.append(_Part(part.workbook, service, part.sheet, part.cell, part.names, body.copies,
                               part.epf_cell))  # fmt: skip
        st.stop.clear()
        st.pause.clear()
        st.job = Job(running=True, practice=all(p.service.mode == "demo" for p in parts),
                     sheet=parts[0].sheet, workbook=parts[0].workbook, workbooks=len(parts),
                     total=sum(len(p.names) for p in parts), user=body.user)  # fmt: skip
    _launch(request, st, parts)
    return st.job


def _run(st: _State, worker, parts: list[_Part]) -> None:
    """Card after card, part after part; each part's calling name cell gets its value back once its
    cards are done (or the run stops). What is not printed is kept for "continue"."""
    job = st.job
    st.left = []
    for n, part in enumerate(parts):
        job.workbook, job.sheet = part.workbook, part.sheet
        try:
            original = worker.call(part.service.timecard_cell, part.sheet, part.cell)
            # the EPF No. cell's own formula, put back when this card sheet's run ends
            epf_before = (worker.call(part.service.timecard_formula, part.sheet, part.epf_cell)
                          if part.epf_cell else None)  # fmt: skip
        except Exception as exc:
            job.error = f"{part.workbook or part.sheet}: {exc}"
            st.left = parts[n:]
            break
        i = 0
        try:
            for i, name in enumerate(part.names):
                job.current = None
                while st.pause.is_set() and not st.stop.is_set():  # paused between cards
                    time.sleep(0.1)
                if st.stop.is_set():
                    job.stopped = True
                    break
                job.current = name
                epf = worker.call(part.service.print_timecard, part.sheet, part.cell, name,
                                  part.copies, part.epf_cell)  # fmt: skip
                if epf is not None:
                    job.epf_filled += 1
                    if not epf:
                        job.no_epf.append(name)
                job.printed.append(name)
                job.done += 1
                i += 1
                time.sleep(0.15 if job.practice else PAUSE)
        except (WorkbookError, KeyError, ValueError) as exc:
            job.error = str(exc)
        except Exception as exc:  # keep the job state truthful whatever happens
            job.error = f"Printing stopped: {exc}"
        finally:
            try:
                worker.call(part.service.restore_timecard_cell, part.sheet, part.cell, original)
            except Exception as exc:
                job.error = (job.error + " " if job.error else "") + f"Could not put back {part.cell}: {exc}"
            if part.epf_cell:
                try:
                    worker.call(part.service.restore_timecard_formula, part.sheet, part.epf_cell, epf_before)
                except Exception as exc:
                    job.error = (job.error + " " if job.error else "") + f"Could not put back {part.epf_cell}: {exc}"
        if job.stopped or job.error:
            rest = part.rest(part.names[i:])
            st.left = ([rest] if rest.names else []) + parts[n + 1:]
            break
    job.left = [name for p in st.left for name in p.names]
    job.paused = False
    st.pause.clear()
    job.current = None
    job.running = False



# --- the EPF No. on the cards of every open workbook ---------------------------------------------


class BookCards(BaseModel):
    workbook: str
    practice: bool = False
    sheets: list[TimeCardSheet] = Field(default_factory=list)
    note: str | None = None  # why it could not be checked


class EpfAllItem(BaseModel):
    workbook: str
    sheet: str
    cell: str  # the card's calling name cell
    undo: EpfFixed | None = None  # put back what the fix replaced


class EpfAllRequest(BaseModel):
    items: list[EpfAllItem] = Field(min_length=1, max_length=200)


class EpfAllResult(BaseModel):
    workbook: str
    sheet: str
    fixed: EpfFixed | None = None
    error: str | None = None


async def _on_book(request: Request, book, fn, *args):
    """One short job for one workbook on the Excel thread (never one long one for them all)."""
    worker = request.app.state.get_worker()
    if (stuck := worker.busy_for()) > STUCK:
        raise HTTPException(503, busy_text(stuck))
    try:
        return await asyncio.wait_for(worker.run(fn, book.service, *args), EXCEL_WAIT)
    except TimeoutError as exc:
        raise HTTPException(504, busy_text(EXCEL_WAIT)) from exc


@router.get("/epf/all", response_model=list[BookCards])
async def epf_all(request: Request) -> list[BookCards]:
    """Every workbook open in the tool, its time card sheets and their EPF No. check."""
    out = []
    for name, book in request.app.state.session.books.items():
        if book.service is None:
            out.append(BookCards(workbook=name, note="Not connected yet: open it in the tool first."))
            continue
        if book.service.mode == "demo":  # its cards listed (to print in practice), not checked
            cards = await _on_book(request, book, lambda s: s.timecard_sheets())
            out.append(BookCards(workbook=name, practice=True, sheets=cards, note="Practice copy: not checked."))
            continue
        try:
            cards = await _on_book(request, book, lambda s: s.timecard_sheets())
            out.append(BookCards(workbook=name, sheets=cards,
                                 note=None if cards else "No time card sheet."))  # fmt: skip
        except (WorkbookError, KeyError, ValueError) as exc:
            out.append(BookCards(workbook=name, note=f"Could not be read: {exc}"))
    return out


@router.post("/epf/all", response_model=list[EpfAllResult])
async def epf_fix_all(body: EpfAllRequest, request: Request) -> list[EpfAllResult]:
    """Fix (or undo) the EPF No. of the cards listed, each in its own workbook: one cell of each
    card, one card after another; a card that fails is reported and the others go on."""
    if _state(request).job.running:
        raise HTTPException(409, "Cards are printing: wait until they are done.")
    books = request.app.state.session.books
    out = []
    for it in body.items:
        book = books.get(it.workbook)
        if book is None or book.service is None:
            out.append(EpfAllResult(workbook=it.workbook, sheet=it.sheet, error="Not open in the tool."))
            continue
        try:
            if it.undo is not None:
                u = it.undo
                await _on_book(request, book, lambda s: s.undo_timecard_epf(it.sheet, it.cell, u.cell, u.before))
                out.append(EpfAllResult(workbook=it.workbook, sheet=it.sheet))
            else:
                fixed = await _on_book(request, book, lambda s: s.fix_timecard_epf(it.sheet, it.cell))
                out.append(EpfAllResult(workbook=it.workbook, sheet=it.sheet, fixed=fixed))
        except (WorkbookError, KeyError, ValueError) as exc:
            out.append(EpfAllResult(workbook=it.workbook, sheet=it.sheet, error=str(exc)))
    return out
