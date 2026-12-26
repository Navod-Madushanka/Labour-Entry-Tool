"""Printing time cards (``/api/timecards``): one card per calling name, printed by Excel.

For each name the job writes it into the time card's Calling Name cell, lets Excel fill the card,
and prints the sheet with the page setup and printer chosen in Excel (no print dialog). It runs
card by card on the Excel thread, so it can be paused, resumed or stopped between cards; at the
end the cell gets its original value back. After a stop (or a printer error) the job keeps the
names not printed yet, and "continue" prints those, not the whole list again. Nothing is saved.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.api.entries import EXCEL_WAIT, STUCK, busy_text, run_service
from app.books import workbook_kind
from app.excel.adapter import WorkbookError
from app.printsetup import PageSetup, PrintSetupView
from app.service import EntryService, TimeCardSheet
from app.timecards import MAX_LIST_BYTES, names_from_file

router = APIRouter(prefix="/api/timecards")
log = logging.getLogger("labour.timecards")

PAUSE = 1.0  # seconds between cards: lets the print queue take each job in turn


class PrintRequest(BaseModel):
    sheet: str
    cell: str
    names: list[str] = Field(min_length=1, max_length=2000)
    copies: int = Field(1, ge=1, le=5)
    user: str = Field(min_length=1)
    printer: str | None = None  # print to this printer (Excel's printer is put back after)
    tool_copy: bool = True  # print the tool's copy of the card (app/cardcopy.py), not Excel's card
    epf: bool | None = None  # the EPF number on the copy (None: on External cards only)


class PrintPart(BaseModel):
    """One workbook's share of a run over every open workbook."""

    workbook: str
    sheet: str
    cell: str
    names: list[str] = Field(min_length=1, max_length=2000)


class PrintAllRequest(BaseModel):
    parts: list[PrintPart] = Field(min_length=1, max_length=20)
    copies: int = Field(1, ge=1, le=5)
    user: str = Field(min_length=1)
    printer: str | None = None
    tool_copy: bool = True
    epf: bool | None = None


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
    tool_copy: bool = False  # the tool's copy is printed
    no_epf: list[str] = Field(default_factory=list)  # printed without an EPF No. (none in Labour Detail)


class _State:
    def __init__(self) -> None:
        self.job = Job()
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.lock = threading.Lock()
        self.left: list[_Part] = []  # what a stopped run has not printed yet (for continue)
        self.printer: str | None = None  # the printer the run prints to (None: Excel's)


class _Part:
    """Cards to print from one workbook: its service, card sheet, calling name cell and names."""

    def __init__(self, workbook: str | None, service: EntryService, sheet: str, cell: str,
                 names: list[str], copies: int, copy: bool = False, epf: bool | None = None,
                 page: PageSetup | None = None) -> None:  # fmt: skip
        self.workbook, self.service, self.sheet, self.cell = workbook, service, sheet, cell
        self.names, self.copies, self.copy, self.epf = list(names), copies, copy, epf
        self.page = page  # the tool's page setup saved for this card (None: the defaults)

    def rest(self, names: list[str]) -> "_Part":
        return _Part(self.workbook, self.service, self.sheet, self.cell, names, self.copies, self.copy,
                     self.epf, self.page)  # fmt: skip


# --- the tool's page setup for its copy of a card, kept per workbook kind and card sheet ------------

CARD_PAGES = "card_pages"


def _kind_of(request: Request, service: EntryService) -> str:
    for name, book in getattr(request.app.state.session, "books", {}).items():
        if book.service is service:
            return workbook_kind(name)
    return "_"


def _saved_page(request: Request, service: EntryService, sheet: str) -> PageSetup | None:
    saved = request.app.state.session.settings.get_key(CARD_PAGES).get(_kind_of(request, service), {}).get(sheet)
    try:
        return PageSetup(**saved) if saved else None
    except Exception:  # an old or damaged entry: the defaults
        return None


def _save_page(request: Request, service: EntryService, sheet: str, page: PageSetup) -> None:
    settings = request.app.state.session.settings
    kind = _kind_of(request, service)
    pages = settings.get_key(CARD_PAGES).get(kind, {})
    pages[sheet] = page.model_dump()
    settings.set_key(CARD_PAGES, **{kind: pages})


def _state(request: Request) -> _State:
    if not hasattr(request.app.state, "timecards"):
        request.app.state.timecards = _State()
    return request.app.state.timecards


@router.get("", response_model=list[TimeCardSheet])
async def sheets(request: Request) -> list[TimeCardSheet]:
    return await run_service(request, lambda s: s.timecard_sheets())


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
                                         "printed": list(prev.printed),
                                         "no_epf": list(prev.no_epf)})  # fmt: skip
    _launch(request, st, parts)
    return st.job


def _launch(request: Request, st: _State, parts: list[_Part]) -> None:
    worker = request.app.state.worker
    threading.Thread(target=_run, args=(st, worker, parts, st.printer), daemon=True).start()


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
        if body.printer:
            printers, _ = await run_service(request, lambda s: s.workbook.printers())
            if body.printer not in printers:
                raise HTTPException(422, f"{body.printer} is not a printer on this PC.")
        st.stop.clear()
        st.pause.clear()
        parts = [_Part(None, service, body.sheet, body.cell, body.names, body.copies, body.tool_copy, body.epf,
                       _saved_page(request, service, body.sheet))]  # fmt: skip
        st.printer = body.printer
        st.job = Job(running=True, practice=service.mode == "demo", sheet=body.sheet,
                     total=len(body.names), user=body.user, tool_copy=body.tool_copy)  # fmt: skip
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
            known = await asyncio.wait_for(
                request.app.state.get_worker().run(lambda s: {w.calling_name for w in s.master().workers}, service),
                EXCEL_WAIT,
            )
            missing = [n for n in part.names if n not in known]
            if missing:
                raise HTTPException(422, f"Not in Labour Detail of {part.workbook}: {', '.join(missing[:10])}")
            parts.append(_Part(part.workbook, service, part.sheet, part.cell, part.names, body.copies,
                               body.tool_copy, body.epf, _saved_page(request, service, part.sheet)))  # fmt: skip
        if body.printer:
            printers, _ = await asyncio.wait_for(
                request.app.state.get_worker().run(lambda s: s.workbook.printers(), parts[0].service), EXCEL_WAIT)
            if body.printer not in printers:
                raise HTTPException(422, f"{body.printer} is not a printer on this PC.")
        st.stop.clear()
        st.pause.clear()
        st.printer = body.printer
        st.job = Job(running=True, practice=all(p.service.mode == "demo" for p in parts),
                     sheet=parts[0].sheet, workbook=parts[0].workbook, workbooks=len(parts),
                     total=sum(len(p.names) for p in parts), user=body.user, tool_copy=body.tool_copy)  # fmt: skip
    _launch(request, st, parts)
    return st.job


def _run(st: _State, worker, parts: list[_Part], printer: str | None = None) -> None:
    """Card after card, part after part; each part's calling name cell gets its value back once its
    cards are done (or the run stops). What is not printed is kept for "continue". ``printer``:
    the cards go to it, and Excel's own printer is put back at the end."""
    job = st.job
    st.left = []
    before = None
    if printer:
        try:
            before = worker.call(parts[0].service.use_printer, printer)
        except Exception as exc:
            job.error = f"Could not print to {printer}: {exc}"
            st.left = parts
            job.left = [n for p in parts for n in p.names]
            job.running = False
            return
    for n, part in enumerate(parts):
        job.workbook, job.sheet = part.workbook, part.sheet
        try:
            if part.copy:  # the tool's page setup for this card (A4, fitted, black and white by default)
                worker.call(part.service.card_page, part.sheet, part.page)
            original = worker.call(part.service.timecard_cell, part.sheet, part.cell)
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
                found = worker.call(part.service.print_timecard, part.sheet, part.cell, name,
                                    part.copies, part.copy, part.epf)  # fmt: skip
                if found is False:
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
            if part.copy:
                try:
                    worker.call(part.service.close_card_copies, part.sheet)
                except Exception:
                    pass
            try:
                worker.call(part.service.restore_timecard_cell, part.sheet, part.cell, original)
            except Exception as exc:
                job.error = (job.error + " " if job.error else "") + f"Could not put back {part.cell}: {exc}"
        if job.stopped or job.error:
            rest = part.rest(part.names[i:])
            st.left = ([rest] if rest.names else []) + parts[n + 1:]
            break
    if before:
        try:
            worker.call(parts[0].service.restore_printer, before)
        except Exception:  # Excel keeps the one chosen
            pass
    job.left = [name for p in st.left for name in p.names]
    job.paused = False
    st.pause.clear()
    job.current = None
    job.running = False



# --- the time card sheets of every open workbook (Print for every open workbook) -------------------


class BookCards(BaseModel):
    workbook: str
    practice: bool = False
    sheets: list[TimeCardSheet] = Field(default_factory=list)
    note: str | None = None  # why its cards could not be listed


async def _on_book(request: Request, book, fn, *args):
    """One short job for one workbook on the Excel thread (never one long one for them all)."""
    worker = request.app.state.get_worker()
    if (stuck := worker.busy_for()) > STUCK:
        raise HTTPException(503, busy_text(stuck))
    try:
        return await asyncio.wait_for(worker.run(fn, book.service, *args), EXCEL_WAIT)
    except TimeoutError as exc:
        raise HTTPException(504, busy_text(EXCEL_WAIT)) from exc


@router.get("/all", response_model=list[BookCards])
async def all_books(request: Request) -> list[BookCards]:
    """Every workbook open in the tool and its time card sheets (with the calling name cell)."""
    out = []
    for name, book in request.app.state.session.books.items():
        if book.service is None:
            out.append(BookCards(workbook=name, note="Not connected yet: open it in the tool first."))
            continue
        if book.service.mode == "demo":  # practice: printed as practice (nothing prints)
            cards = await _on_book(request, book, lambda s: s.timecard_sheets())
            out.append(BookCards(workbook=name, practice=True, sheets=cards))
            continue
        try:
            cards = await _on_book(request, book, lambda s: s.timecard_sheets())
            out.append(BookCards(workbook=name, sheets=cards,
                                 note=None if cards else "No time card sheet."))  # fmt: skip
        except (WorkbookError, KeyError, ValueError) as exc:
            out.append(BookCards(workbook=name, note=f"Could not be read: {exc}"))
    return out



# --- the printer, the card's page setup and the preview (app/printsetup.py) ----------------------


@router.get("/setup", response_model=PrintSetupView)
async def print_setup(request: Request, sheet: str = Query(...), tool_copy: bool = False) -> PrintSetupView:
    """The printers and a page setup: the tool's copy's (``tool_copy``), else Excel's card's."""
    if not tool_copy:
        return await run_service(request, lambda s: s.print_setup(sheet))
    service = request.app.state.get_service()
    saved = _saved_page(request, service, sheet)
    if _state(request).job.running:  # shown, not applied: the run has its own
        return await run_service(request, lambda s: s.print_setup(sheet, saved))
    return await run_service(request, lambda s: s.print_setup(sheet, s.card_page(sheet, saved)))


class SetupRequest(BaseModel):
    sheet: str
    page: PageSetup
    tool_copy: bool = False  # the tool's copy's page setup (kept in the tool), else Excel's card's


@router.post("/setup", response_model=PrintSetupView)
async def set_print_setup(body: SetupRequest, request: Request) -> PrintSetupView:
    """The tool's copy's page setup, kept in the tool; or Excel's card's, saved in the workbook."""
    if _state(request).job.running:
        raise HTTPException(409, "Cards are printing: wait until they are done.")
    if not body.tool_copy:
        return await run_service(request, lambda s: s.set_print_setup(body.sheet, body.page))
    service = request.app.state.get_service()
    view = await run_service(request, lambda s: s.print_setup(body.sheet, s.card_page(body.sheet, body.page)))
    _save_page(request, service, body.sheet, body.page)
    return view


class PreviewRequest(BaseModel):
    sheet: str
    cell: str
    name: str
    tool_copy: bool = True  # the tool's copy (app/cardcopy.py), else Excel's card
    epf: bool | None = None  # the EPF number on the copy (None: on External cards only)


@router.post("/preview")
async def preview(body: PreviewRequest, request: Request) -> Response:
    """The card as it will print for this worker: Excel's print as a PDF."""
    if _state(request).job.running:
        raise HTTPException(409, "Cards are printing: the preview comes back when they are done.")
    saved = _saved_page(request, request.app.state.get_service(), body.sheet) if body.tool_copy else None

    def make(s):
        if body.tool_copy:
            s.card_page(body.sheet, saved)
        return s.timecard_preview(body.sheet, body.cell, body.name, body.tool_copy, body.epf), s.last_epf

    data, epf = await run_service(request, make)
    headers = {"Cache-Control": "no-store"}
    if epf and epf["wanted"]:  # what the copy got as its EPF No. (shown beside the preview)
        from urllib.parse import quote

        headers["X-Epf-Cell"] = epf["cell"] or ""
        headers["X-Epf"] = quote(epf["value"] or "")
    if epf and epf.get("ink"):  # where the tool's card is on the page, measured
        headers["X-Card-Place"] = epf["ink"]
    return Response(data, media_type="application/pdf", headers=headers)


class CopyInfo(BaseModel):
    epf_cell: str | None = None  # where the EPF number goes ("EPF No." label not found: None)
    epf_default: bool = False  # ticked by itself: the External card


@router.get("/copy", response_model=CopyInfo)
async def copy_info(request: Request, sheet: str = Query(...)) -> CopyInfo:
    """Makes the tool's copy of this card (if not made yet) and says where its EPF number goes."""
    if _state(request).job.running:
        raise HTTPException(409, "Cards are printing: wait until they are done.")
    return CopyInfo(**await run_service(request, lambda s: s.card_copy_info(sheet)))


@router.post("/copy/close")
async def close_copies(request: Request) -> dict:
    """The preview closed: the tool's copies are closed without saving (a run makes its own)."""
    if not _state(request).job.running:
        await run_service(request, lambda s: s.close_card_copies())
    return {"closed": True}
