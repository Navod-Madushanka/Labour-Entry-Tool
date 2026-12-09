"""The start page (``/api/setup``): choose the workbook, check it, fix it, get ready.

1. The user drops the .xlsb on the page, browses to it (a file dialog on this PC), or picks a
   workbook already open in Excel.
2. ``check`` reads every sheet and runs the health check; header fixes and employee codes go
   through the normal routes (``/api/days/{sheet}/header-fix``, ``/api/codes/write``).
3. ``readiness`` runs the checks the automation depends on; ``ready`` opens the entry screen.

Live mode writes into the workbook open in Excel (Windows). Practice mode keeps a copy of the
file in memory: nothing reaches Excel or the file.

Several workbooks can be open at once (say INDIAN and SUB CONTRACT): each chosen workbook stays
in the session with its own connection, month and settings, and ``switch`` makes another one the
one the entry screen works on. Whether activity codes are checked is set per kind of workbook
(``options``) and remembered across months (app/books.py).
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.entries import run_service
from app.audit.backups import BackupManager
from app.audit.store import AuditStore
from app.books import BookSettings, project_key, workbook_kind
from app.config import Config
from app.domain.health import HealthReport, run_health
from app.domain.models import SnapshotMeta, WorkbookSnapshot
from app.domain.places import NO_ENDING, Place, find_places
from app.excel.adapter import WorkbookError
from app.service import EntryService
from app.setup import (
    Readiness,
    guess_month,
    month_from_name,
    readiness,
    uses_activity_codes,
)

router = APIRouter(prefix="/api/setup")

MAX_UPLOAD = 100 * 1024 * 1024
OPEN_BOOKS_WAIT = 5.0  # seconds
CHECK_WAIT = 15 * 60.0  # seconds: reading every sheet through Excel takes minutes on a slow PC
EXCEL_NOT_ANSWERING = (
    "Excel isn't answering. Check Excel for an open message box or dialog (or a cell being "
    "edited), close it, then press Check again."
)
WORKBOOK_TYPES = (".xlsb",)
REGISTRATION_TYPES = (".xlsx", ".xlsm")


class BookInfo(BaseModel):
    """One workbook open in this session, for the switcher."""

    name: str
    mode: Literal["live", "demo"]
    month: str | None = None
    ready: bool = False
    check_activities: bool = True
    active: bool = False


class SetupState(BaseModel):
    # The active workbook (the one the entry screen works on):
    workbook: str | None = None  # the chosen workbook's file name
    path: str | None = None  # where the tool read it from (a dropped file is a copy)
    mode: Literal["live", "demo"] | None = None
    month: str | None = None
    month_note: str | None = None
    month_confirmed: bool = False  # False: the start page asks which month the workbook is for
    month_source: str | None = None  # where the suggested month came from (file name, sheet dates)
    check_activities: bool = True  # activity codes and their hours are checked
    ready: bool = False  # the user finished the start page for it
    books: list[BookInfo] = Field(default_factory=list)  # every workbook open in this session
    # The same for every workbook:
    holidays: list[dt.date] = Field(default_factory=list)
    registration_files: list[str] = Field(default_factory=list)
    live_available: bool = False  # Excel can be driven from here (Windows with xlwings)
    browse_available: bool = False  # a file dialog can be shown on this PC
    open_workbooks: list[str] = Field(default_factory=list)  # .xlsb files open in Excel now
    excel_note: str | None = None  # Excel did not answer (a dialog open in it?)


class Book:
    """A workbook chosen in this session, with its own connection and settings."""

    def __init__(self, name: str, path: Path | None, mode: str, service: EntryService):
        self.name, self.path, self.mode, self.service = name, path, mode, service
        self.month: str | None = None
        self.month_note: str | None = None
        self.month_confirmed = False  # the user said which month it is (asked once per file)
        self.month_source: str | None = None  # where the suggested month came from
        self.ready = False
        self.check_activities: bool | None = None  # None: not decided yet (see decide)
        self.places_key: str | None = None  # where its place names are kept (see decide)

    def confirm_month(self, month: str) -> None:
        """The month the user gave (or gave before for this file)."""
        self.month, self.month_note = month, None
        self.month_confirmed, self.month_source = True, "you"


class Session:
    """The workbooks chosen so far (one session per server: the tool is for one PC)."""

    def __init__(self, base: Config):
        self.base = base
        self.state = SetupState(
            holidays=list(base.holidays),
            registration_files=[str(p) for p in base.registration_files],
            live_available=live_available(),
            browse_available=sys.platform == "win32",
        )
        self.books: dict[str, Book] = {}
        self.active: str | None = None
        self.settings = BookSettings(base.settings_file)
        sweep_old_temp_folders()
        self.work = Path(tempfile.mkdtemp(prefix="labour_tool_"))
        self.lock = threading.Lock()
        self._uploads = 0

    @property
    def book(self) -> Book | None:
        return self.books.get(self.active) if self.active else None

    def discard_upload(self, path: str | Path | None) -> None:
        """Delete a dropped file's copy (its numbered folder) once nothing uses it: a replaced or
        closed workbook, a replaced registration file. Files outside the session folder (the real
        workbook chosen with Browse) are never touched."""
        if path is None:
            return
        folder = Path(path).parent
        if folder.parent == self.work and folder.name.isdigit():
            shutil.rmtree(folder, ignore_errors=True)

    def dispose(self, book: Book) -> None:
        """A workbook leaves the session (replaced or closed): close its change log and delete its
        dropped copy and practice folder. Live change logs are in the data folder: kept."""
        with contextlib.suppress(Exception):
            book.service.audit.close()
        self.discard_upload(book.path)
        log_file = getattr(book.service.audit, "path", None)
        if book.mode == "demo" and log_file and log_file.parent.parent == self.work:
            shutil.rmtree(log_file.parent, ignore_errors=True)

    def cleanup(self) -> None:
        """The session folder (dropped copies, practice files) when the tool stops. Open files
        are closed first: Windows does not delete a file that is still open (a practice copy's
        change log)."""
        for book in self.books.values():
            with contextlib.suppress(Exception):  # already closed, or never opened
                book.service.audit.close()
        shutil.rmtree(self.work, ignore_errors=True)

    def save_upload(self, filename: str, data: bytes) -> Path:
        with self.lock:
            self._uploads += 1
            folder = self.work / str(self._uploads)
        folder.mkdir(parents=True)
        path = folder / (Path(filename).name or "workbook.xlsb")
        path.write_bytes(data)
        return path

    def config(self, book: Book | None = None) -> Config:
        s, book = self.state, book or self.book
        update: dict = {
            "holidays": s.holidays,
            "registration_files": [Path(p) for p in s.registration_files],
        }
        if book is not None:
            if book.month:
                update["month"] = book.month
            if book.path:
                update["workbook_file"] = book.path
            update["check_activities"] = book.check_activities is not False
            if book.places_key:
                saved = self.settings.get_key(book.places_key)
                update["places"] = saved.get("places", {})
                update["descriptions"] = saved.get("descriptions", {})
                update["place_order"] = saved.get("place_order", [])
            update["plan"] = self.settings.get_key(plan_key(book.name)).get("plan", {})
            update["rates"] = rates_for(self.settings.get_key(RATES_KEY), book.name)
            update["quantities"] = self.settings.get_key(qty_key(book.name)).get("quantities", {})
            update["limits"] = {**DEFAULT_LIMITS, **self.settings.get_key(LIMITS_KEY)}
            if book.places_key:
                saved = self.settings.get_key(book.places_key)
                update["units"] = saved.get("units", {})
                update["norms"] = saved.get("norms", {})
        saved = self.settings.get_key(TRADE_KEY).get("letters")
        if isinstance(saved, dict):
            update["trade_letters"] = {str(k): str(v) for k, v in saved.items()}
        return self.base.model_copy(update=update)

    def decide(self, book: Book, snapshot: WorkbookSnapshot | None) -> None:
        """Activity checks: as set before for this kind of workbook, else from what is in it.
        Place names: those of the project on the sheets."""
        if book.places_key is None and snapshot is not None:
            project = next((d.header.project for d in snapshot.days if d.header.project), None)
            book.places_key = project_key(project, book.name)
        if book.check_activities is not None:
            return
        saved = self.settings.get(book.name).get("check_activities")
        if isinstance(saved, bool):
            book.check_activities = saved
        elif snapshot is not None:
            book.check_activities = uses_activity_codes(snapshot)

    def sync(self) -> SetupState:
        """Show the active workbook in ``state``."""
        s, b = self.state, self.book
        s.workbook = b.name if b else None
        s.path = str(b.path) if b and b.path else None
        s.mode = b.mode if b else None  # type: ignore[assignment]
        s.month = b.month if b else None
        s.month_note = b.month_note if b else None
        s.month_confirmed = bool(b and b.month_confirmed)
        s.month_source = b.month_source if b else None
        s.check_activities = b is None or b.check_activities is not False
        s.ready = bool(b and b.ready)
        s.books = [
            BookInfo(name=x.name, mode=x.mode, month=x.month, ready=x.ready,  # type: ignore[arg-type]
                     check_activities=x.check_activities is not False, active=x.name == self.active)
            for x in self.books.values()
        ]  # fmt: skip
        return s


STALE_TEMP = 24 * 3600  # seconds: session folders older than this are leftovers of earlier runs


def sweep_old_temp_folders() -> int:
    """Delete the tool's temporary folders left by earlier runs (a closed window does not clean
    up): dropped workbook copies are ~100 MB each and would pile up in Windows' temp folder."""
    removed = 0
    now = time.time()
    for prefix in ("labour_tool_", "labour_demo_", "labour_two_books_"):
        for folder in Path(tempfile.gettempdir()).glob(f"{prefix}*"):
            try:
                if folder.is_dir() and now - folder.stat().st_mtime > STALE_TEMP:
                    shutil.rmtree(folder, ignore_errors=True)
                    removed += 1
            except OSError:
                continue
    return removed


def live_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import xlwings  # noqa: F401
    except ImportError:
        return False
    return True


def live_named_service(config: Config, name: str, path: Path | None) -> EntryService:
    from app.excel import xlwings_adapter

    return EntryService(
        lambda: xlwings_adapter.connect_named(name, path, config),
        config,
        AuditStore(config.audit.db),
        BackupManager(config.backups.dir, config.backups.keep),
    )


def practice_service(config: Config, snapshot: WorkbookSnapshot, work: Path) -> EntryService:
    from app.excel.fake_adapter import FakeWorkbook

    fake = FakeWorkbook(snapshot, config.template)
    folder = Path(tempfile.mkdtemp(prefix="practice_", dir=work))
    return EntryService(
        lambda: fake,
        config,
        AuditStore(folder / "audit.sqlite"),
        BackupManager(folder / "backups", config.backups.keep),
        mode="demo",
    )


def _session(request: Request) -> Session:
    return request.app.state.session


def _read(path: Path, config: Config) -> WorkbookSnapshot:
    from app.health import read_snapshot

    try:
        return read_snapshot(path, config.template)
    except Exception as exc:  # not a workbook, wrong layout, damaged
        raise HTTPException(
            422,
            f"Could not read {path.name} as a labour entry workbook ({exc}). "
            "Choose the monthly .xlsb file.",
        ) from exc


def choose(app, path: Path | None, name: str, practice: bool, real_file: bool) -> SetupState:
    """Open ``name`` in this session (replacing an earlier copy of it) and make it the active
    workbook; the others stay open. ``path``: a file to read (a dropped copy or the real file);
    ``real_file``: Excel may open ``path`` itself when the workbook is not open."""
    session: Session = app.state.session
    live = session.state.live_available and not practice
    snapshot = _read(path, session.base) if path is not None else None
    if snapshot is None and not live:
        raise HTTPException(422, "Practice mode needs the file: drop it here or browse to it.")
    guess = guess_month(name, snapshot) if snapshot else None
    book = Book(name, path, "live" if live else "demo", None)  # type: ignore[arg-type]
    book.month = guess.month if guess else month_from_name(name)
    book.month_note = guess.note if guess else None
    book.month_source = guess.source if guess else ("file name" if book.month else None)
    saved = session.settings.get_key(month_key(name)).get("month")
    if isinstance(saved, str) and re.fullmatch(r"\d{4}-\d{2}", saved):
        book.confirm_month(saved)
    session.decide(book, snapshot)
    config = session.config(book)
    if live:
        book.service = live_named_service(config, name, path if real_file else None)
    else:
        book.service = practice_service(config, snapshot, session.work)
    if path is not None:
        book.service.source_path = path  # its folder may hold the previous month (carry-over)
    old = session.books.get(name)
    session.books[name] = book
    if old is not None:
        if old.path == book.path:
            old.path = None  # the new copy is the same file: keep it
        session.dispose(old)  # the workbook it replaces
    _activate(app, session, name)
    return session.state


def _activate(app, session: Session, name: str) -> None:
    session.active = name
    book = session.books[name]
    app.state.set_service(book.service, session.config(book))
    session.sync()


async def _open_books(request: Request) -> list[str]:
    from app.excel import xlwings_adapter

    s = _session(request).state
    try:
        # Excel answers no program while a dialog or message box is open in it: never let that
        # hold up the start page.
        names = await asyncio.wait_for(
            request.app.state.get_worker().run(xlwings_adapter.open_workbook_names), OPEN_BOOKS_WAIT
        )
    except TimeoutError:
        s.excel_note = EXCEL_NOT_ANSWERING
        return []
    except WorkbookError:
        return []
    s.excel_note = None
    return [n for n in names if n.lower().endswith(WORKBOOK_TYPES)]


@router.get("", response_model=SetupState)
async def get_setup(request: Request) -> SetupState:
    session = _session(request)
    s = session.sync()
    if s.live_available:
        s.open_workbooks = await _open_books(request)
    return s


def _check_name(filename: str, types: tuple[str, ...]) -> str:
    name = Path(filename).name
    if not name.lower().endswith(types):
        raise HTTPException(422, f"{name or 'That file'} is not a {' or '.join(types)} file.")
    return name


async def _body(request: Request) -> bytes:
    data = await request.body()
    if not data:
        raise HTTPException(422, "The file is empty.")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The file is too large.")
    return data


@router.post("/upload", response_model=SetupState)
async def upload(request: Request, filename: str = Query(...), practice: bool = False):
    """The file dropped on the page (sent as the raw request body). In live mode it is only
    read for the check; entries go into the workbook of that name open in Excel."""
    name = _check_name(filename, WORKBOOK_TYPES)
    path = _session(request).save_upload(name, await _body(request))
    return choose(request.app, path, name, practice, real_file=False)


class BrowseRequest(BaseModel):
    practice: bool = False


_dialog = threading.Lock()


def ask_for_file(title: str, types: list[tuple[str, str]]) -> Path | None:
    """A file dialog on this PC, in front of the browser."""
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        picked = filedialog.askopenfilename(parent=root, title=title, filetypes=types)
    finally:
        root.destroy()
    return Path(picked) if picked else None


@router.post("/browse")
def browse(body: BrowseRequest, request: Request) -> dict:
    """Browse for the workbook; Excel opens it if it is not open yet (live mode)."""
    if not _session(request).state.browse_available:
        raise HTTPException(501, "Browsing is not available here: drag the file onto the page.")
    if not _dialog.acquire(blocking=False):
        raise HTTPException(409, "A file dialog is already open (it may be behind this window).")
    try:
        path = ask_for_file(
            "Choose the labour entry workbook",
            [("Excel binary workbook", "*.xlsb"), ("All files", "*.*")],
        )
    except Exception as exc:
        msg = f"Could not show a file dialog ({exc}). Drag the file onto the page."
        raise HTTPException(501, msg) from exc
    finally:
        _dialog.release()
    if path is None:
        return {"cancelled": True}
    name = _check_name(path.name, WORKBOOK_TYPES)
    state = choose(request.app, path, name, body.practice, real_file=True)
    return {"cancelled": False, "state": state.model_dump(mode="json")}


class NameRequest(BaseModel):
    name: str = Field(min_length=1)


@router.post("/open", response_model=SetupState)
def use_open(body: NameRequest, request: Request) -> SetupState:
    """Use a workbook that is already open in Excel (live mode only)."""
    if not _session(request).state.live_available:
        raise HTTPException(501, "Live Excel is not available on this computer.")
    return choose(request.app, None, _check_name(body.name, WORKBOOK_TYPES), False, False)


def _require(request: Request) -> Session:
    session = _session(request)
    if session.book is None:
        raise HTTPException(409, "Choose the workbook first.")
    return session


@router.post("/switch", response_model=SetupState)
def switch(body: NameRequest, request: Request) -> SetupState:
    """Make another open workbook the one the entry screen works on. Entries waiting in the
    browser's queue belong to the workbook they were made for: the page sends them first."""
    session = _session(request)
    if body.name not in session.books:
        raise HTTPException(404, f"{body.name} is not open here. Choose it on the start page.")
    _activate(request.app, session, body.name)
    return session.state


@router.post("/close", response_model=SetupState)
async def close(body: NameRequest, request: Request) -> SetupState:
    """Take a workbook off this session's list (the file and Excel are not touched)."""
    session = _session(request)
    closed = session.books.pop(body.name, None)
    if closed is None:
        raise HTTPException(404, f"{body.name} is not open here.")
    if session.active == body.name:
        rest = list(session.books)
        if rest:
            _activate(request.app, session, rest[-1])
        else:
            session.active = None
            request.app.state.set_service(None, session.config())
    # after anything it still had running on the Excel thread
    await request.app.state.get_worker().run(session.dispose, closed)
    return session.sync()


class OptionsRequest(BaseModel):
    check_activities: bool


@router.post("/options", response_model=SetupState)
def set_options(body: OptionsRequest, request: Request) -> SetupState:
    """Settings of the active workbook, kept for its kind (next month's file gets them too)."""
    session = _require(request)
    book = session.book
    book.check_activities = body.check_activities
    session.settings.set(book.name, check_activities=body.check_activities)
    _apply(request, session)
    return session.sync()


_checking = threading.Lock()


@router.get("/progress")
def check_progress(request: Request) -> dict:
    """How far the check's read has got: {"done", "total", "step"} or {} (not reading). Answered
    without Excel, while the Excel thread is busy reading."""
    service = request.app.state.service
    return dict(service.progress or {}) if service is not None else {}


@router.post("/check", response_model=HealthReport)
async def check(request: Request, anyway: bool = False) -> HealthReport:
    """Read every sheet of the chosen workbook (fresh) and run the health check. One at a time:
    a second check while one reads would only queue another full read behind it. ``anyway``: the
    user chose "Open it anyway" after the low-memory warning (Excel opening the file)."""
    session = _require(request)
    if anyway and session.book is not None:
        from app.excel import xlwings_adapter

        xlwings_adapter.allow_low_memory(session.book.name)
    if not _checking.acquire(blocking=False):
        raise HTTPException(409, "The workbook is still being read. Wait for it to finish.")
    try:
        return await _check(request, session)
    finally:
        _checking.release()


async def _check(request: Request, session: Session) -> HealthReport:

    def run(service: EntryService) -> HealthReport:
        snap = service.snapshot()
        b = session.book
        if b.path is None and not b.month_confirmed:  # from Excel: the sheets tell the month
            guess = guess_month(b.name, snap)
            if guess.month and guess.month != b.month:
                b.month, b.month_note = guess.month, guess.note
                _apply(request, session)
        if b.check_activities is None or b.places_key is None:
            session.decide(b, snap)
            _apply(request, session)
        session.sync()
        if b.month is None:
            raise ValueError(
                "Could not tell which month this workbook is for: put the month in the file "
                "name (e.g. 'October 2026') or the date in F3 of sheet 1."
            )
        config = request.app.state.config
        return run_health(
            snap,
            config.month_start,
            config.holidays,
            config.template,
            check_activities=config.check_activities,
        )

    return await run_service(request, run, CHECK_WAIT)


def _apply(request: Request, session: Session) -> None:
    config = session.config()
    request.app.state.config = config
    if (service := request.app.state.service) is not None:
        service.set_config(config)


def month_key(name: str) -> str:
    """Where the month the user gave for one workbook file is kept (per file, not per kind)."""
    return f"file:{Path(name).name.casefold()}"


class MonthRequest(BaseModel):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")


@router.post("/month", response_model=SetupState)
def set_month(body: MonthRequest, request: Request) -> SetupState:
    """Which month the active workbook is for: asked once for a new workbook, changeable any
    time. Kept for this file; the sheets are checked against it (dates, Saturdays, Sundays,
    holidays), and the start page offers to fix them."""
    session = _require(request)
    book = session.book
    book.confirm_month(body.month)
    session.settings.set_key(month_key(book.name), month=body.month)
    _apply(request, session)
    return session.sync()


class HolidaysRequest(BaseModel):
    holidays: list[dt.date]


@router.post("/holidays", response_model=SetupState)
def set_holidays(body: HolidaysRequest, request: Request) -> SetupState:
    """Holidays for this session (the office confirms them month by month)."""
    session = _session(request)
    session.state.holidays = sorted(set(body.holidays))
    _apply(request, session)
    return session.sync()


@router.post("/registration", response_model=SetupState)
async def add_registration(request: Request, filename: str = Query(...)) -> SetupState:
    """A registration workbook dropped on the page, for the employee-code proposals."""
    session = _session(request)
    name = _check_name(filename, REGISTRATION_TYPES)
    path = session.save_upload(name, await _body(request))
    for old in [p for p in session.state.registration_files if Path(p).name == name]:
        session.discard_upload(old)
    files = [p for p in session.state.registration_files if Path(p).name != name]
    session.state.registration_files = [*files, str(path)]
    _apply(request, session)
    return session.sync()


@router.get("/readiness", response_model=Readiness)
async def get_readiness(request: Request) -> Readiness:
    """The checks the automation depends on, on the sheets as read by the last check (and any
    fix since)."""

    def run(service: EntryService) -> Readiness:
        snap = WorkbookSnapshot(
            meta=_meta(service),
            master=service.master(),
            days=[service.day(s) for s in service.workbook.day_sheet_names()],
        )
        config = service.config
        out = readiness(
            snap,
            config.month_start,
            config.holidays,
            config.template,
            service.mode,
            service.backups.directory,
            check_activities=config.check_activities,
        )
        if not session.book.month_confirmed:
            for c in out.checks:
                if c.id == "month":
                    c.status = "fail"
                    c.detail = "Say which month this workbook is for (the previous step asks)."
            out.ready = False
        return out

    session = _require(request)
    return await run_service(request, run)


def _meta(service: EntryService) -> SnapshotMeta:
    return SnapshotMeta(source_name=service.workbook.name, read_at=dt.datetime.now().astimezone())


class ReadyRequest(BaseModel):
    ready: bool = True


@router.post("/ready", response_model=SetupState)
def set_ready(body: ReadyRequest, request: Request) -> SetupState:
    session = _require(request) if body.ready else _session(request)
    if session.book is not None:
        session.book.ready = body.ready
    return session.sync()


class PlacesView(BaseModel):
    project: str | None = None  # whose names these are (the sheets' Project / Activity Centre)
    places: list[Place]
    new: list[str]  # suffixes never asked about: the start page asks for these once


@router.get("/places", response_model=PlacesView)
async def get_places(request: Request) -> PlacesView:
    """The place suffixes in the activity list, with the names given so far (after a check)."""
    session = _require(request)
    book = session.book

    def run(service: EntryService) -> PlacesView:
        days = [service.day(s) for s in service.workbook.day_sheet_names()]
        saved = session.settings.get_key(book.places_key) if book.places_key else {}
        names, asked = saved.get("places", {}), set(saved.get("asked", []))
        places = find_places(service.master_view().activities, days, names)
        project = book.places_key.removeprefix("project:") if book.places_key else None
        return PlacesView(project=project, places=places,
                          new=[p.suffix for p in places if p.suffix not in asked])  # fmt: skip

    return await run_service(request, run)


class PlacesRequest(BaseModel):
    # suffix -> name ("_": codes with no ending); "" leaves one unnamed (and it is not asked again)
    names: dict[str, str]


@router.post("/places", response_model=SetupState)
def set_places(body: PlacesRequest, request: Request) -> SetupState:
    """Save the place names for this project: every workbook of it uses them from now on."""
    session = _require(request)
    book = session.book
    if book.places_key is None:
        raise HTTPException(409, "Check the workbook first.")
    saved = session.settings.get_key(book.places_key)
    names = {**saved.get("places", {})}
    for suffix in body.names:
        if suffix != NO_ENDING and not re.fullmatch(r"[A-Za-z0-9]+(-[A-Za-z0-9]+)*", suffix):
            msg = f"-{suffix} is not a code ending (letters and numbers, like P or C-8)."
            raise HTTPException(422, msg)
    for suffix, name in body.names.items():
        if name.strip():
            names[suffix] = name.strip()[:60]
        else:
            names.pop(suffix, None)
    asked = sorted({*saved.get("asked", []), *body.names})
    session.settings.set_key(book.places_key, places=names, asked=asked)
    _apply(request, session)
    return session.sync()


# --- activity descriptions ("03-11-00-00-P" is Concrete Forming) ---------------------------------


class DescriptionRow(BaseModel):
    code: str
    standard: str | None  # the MasterFormat title (seed)
    custom: str | None  # the office's own, if any
    lines: int  # activity lines with this code this month


class DescriptionsView(BaseModel):
    project: str | None = None
    codes: list[DescriptionRow]


class DescriptionsRequest(BaseModel):
    descriptions: dict[str, str]  # code -> text; "" goes back to the standard title


@router.get("/descriptions", response_model=DescriptionsView)
async def get_descriptions(request: Request) -> DescriptionsView:
    """Every code in the activity list with its standard title and the office's description."""
    from app.domain.descriptions import standard_description

    session = _require(request)
    book = session.book

    def run(service: EntryService) -> DescriptionsView:
        used: dict[str, int] = {}
        for s in service.workbook.day_sheet_names():
            for e in service.day(s).entries:
                for a in e.activities:
                    if isinstance(a.code, str) and a.code.strip():
                        used[a.code.strip()] = used.get(a.code.strip(), 0) + 1
        saved = session.settings.get_key(book.places_key) if book.places_key else {}
        custom = saved.get("descriptions", {})
        rows = [DescriptionRow(code=c, standard=standard_description(c), custom=custom.get(c),
                               lines=used.get(c, 0))
                for c in service.master_view().activities]  # fmt: skip
        project = book.places_key.removeprefix("project:") if book.places_key else None
        return DescriptionsView(project=project, codes=rows)

    return await run_service(request, run)


@router.post("/descriptions", response_model=SetupState)
def set_descriptions(body: DescriptionsRequest, request: Request) -> SetupState:
    """Save the office's descriptions for this project (every workbook of it uses them)."""
    session = _require(request)
    book = session.book
    if book.places_key is None:
        raise HTTPException(409, "Check the workbook first.")
    saved = session.settings.get_key(book.places_key)
    custom = {**saved.get("descriptions", {})}
    for code, text in body.descriptions.items():
        text = re.sub(r"\s+", " ", text).strip()[:80]
        if text:
            custom[code.strip()] = text
        else:
            custom.pop(code.strip(), None)
    session.settings.set_key(book.places_key, descriptions=custom)
    _apply(request, session)
    return session.sync()


# --- the as-built programme: the PM's place order and planned manpower -------------------------


def plan_key(name: str) -> str:
    """Planned manpower belongs to one workbook file (one month of one labour source)."""
    return f"plan:{Path(name).name.casefold()}"


class PlaceOrderRequest(BaseModel):
    order: list[str] = Field(max_length=200)  # place suffixes, bottom (first) to top


@router.post("/place-order", response_model=SetupState)
def set_place_order(body: PlaceOrderRequest, request: Request) -> SetupState:
    """The order of the places for the flowline (bottom to top), kept for the project."""
    session = _require(request)
    book = session.book
    if book.places_key is None:
        raise HTTPException(409, "Check the workbook first.")
    order = list(dict.fromkeys(s.strip() for s in body.order if s.strip()))
    if bad := [s for s in order if not re.fullmatch(r"[A-Za-z0-9]+(-[A-Za-z0-9]+)*", s)]:
        raise HTTPException(422, f"Not a code ending: {bad[0]}")
    session.settings.set_key(book.places_key, place_order=order)
    _apply(request, session)
    return session.sync()


class PlanRequest(BaseModel):
    plan: dict[str, dict[str, float]]  # trade -> week (Monday, YYYY-MM-DD) -> people a day


@router.post("/plan", response_model=SetupState)
def set_plan(body: PlanRequest, request: Request) -> SetupState:
    """Planned people per trade per week from the PM's look-ahead (this workbook's month)."""
    session = _require(request)
    plan: dict[str, dict[str, float]] = {}
    for trade, weeks in body.plan.items():
        name = re.sub(r"\s+", " ", trade).strip()[:40]
        clean = {}
        for week, n in weeks.items():
            try:
                dt.date.fromisoformat(week)
            except ValueError as exc:
                raise HTTPException(422, f"{week!r} is not a date (YYYY-MM-DD)") from exc
            if not 0 <= n <= 10_000:
                raise HTTPException(422, f"{n} people is out of range")
            if n:
                clean[week] = round(float(n), 2)
        if name and clean:
            plan[name] = clean
    session.settings.set_key(plan_key(session.book.name), plan=plan)
    _apply(request, session)
    return session.sync()


# --- standard costing rates (the rupee lens) ------------------------------------------------

RATES_KEY = "rates"  # in the settings file: {"books": {kind: {trades, use_worker_rates, ot, …}}}
DEFAULT_MULTIPLIERS = {"ot": 1.5, "sunday": 1.5, "holiday": 2.0, "day_hours": 8.0}


def book_rates(saved: dict, workbook: str) -> dict:
    """One workbook's own rates (its kind: the name without month and year, so every month of it
    and its recovered copy share them): trade rates, the Daily Rate choice and the multipliers.
    Saved before per workbook only for the trades, with one set of multipliers for all: those are
    the starting values of a workbook that has none of its own yet."""
    kind = workbook_kind(workbook)
    own = (saved.get("books") or {}).get(kind) or {}
    trades = own.get("trades", (saved.get("sources") or {}).get(kind, {}))
    use = own.get("use_worker_rates", (saved.get("use_worker_rates") or {}).get(kind, False))
    mult = {k: float(own.get(k, saved.get(k, v))) for k, v in DEFAULT_MULTIPLIERS.items()}
    return {"trades": dict(trades or {}), "use_worker_rates": bool(use), **mult}


def rates_for(saved: dict, workbook: str) -> dict:
    """The rates the analysis uses for this workbook ({} when it has none)."""
    r = book_rates(saved, workbook)
    return r if r["trades"] or r["use_worker_rates"] else {}


def books_with_rates(saved: dict) -> list[str]:
    kinds = set((saved.get("books") or {})) | set(saved.get("sources") or {})
    return sorted(k for k in kinds if book_rates(saved, k)["trades"])


class RatesView(BaseModel):
    source: str  # the workbook these rates are for: its name without month and year
    workbook: str = ""  # the open workbook's file name
    trades: dict[str, float]  # trade -> standard daily rate (Rs)
    known: list[str]  # trades of this workbook's workers, most workers first
    use_worker_rates: bool  # Labour Detail's Daily Rate column wins where filled
    worker_rates: int  # workers with a Daily Rate in Labour Detail
    ot: float
    sunday: float
    holiday: float
    day_hours: float
    other_sources: list[str]  # other workbooks with rates of their own


class RatesRequest(BaseModel):
    trades: dict[str, float]
    use_worker_rates: bool = False
    ot: float = Field(1.5, ge=1, le=5)
    sunday: float = Field(1.5, ge=1, le=5)
    holiday: float = Field(2.0, ge=1, le=5)
    day_hours: float = Field(8.0, ge=1, le=24)


@router.get("/rates", response_model=RatesView)
async def get_rates(request: Request) -> RatesView:
    """The QS's standard daily rates for this workbook's labour source, and the multipliers."""
    from app.domain.models import as_number

    session = _require(request)
    kind = workbook_kind(session.book.name)
    saved = session.settings.get_key(RATES_KEY)
    mine = book_rates(saved, session.book.name)
    master = await run_service(request, lambda s: s.master_view())
    raw = await run_service(request, lambda s: s.master().workers)
    counts: dict[str, int] = {}
    for w in master.workers:
        t = str(w.trade_group or "").strip()
        if t:
            counts[t] = counts.get(t, 0) + 1
    worker_rates = sum(1 for w in raw if (v := as_number(w.daily_rate)) and v > 0)
    return RatesView(
        source=kind,
        workbook=session.book.name,
        trades=mine["trades"],
        known=sorted(counts, key=lambda t: (-counts[t], t)),
        use_worker_rates=mine["use_worker_rates"],
        worker_rates=worker_rates,
        other_sources=[k for k in books_with_rates(saved) if k != kind],
        **{k: mine[k] for k in DEFAULT_MULTIPLIERS},
    )


@router.post("/rates", response_model=RatesView)
async def set_rates(body: RatesRequest, request: Request) -> RatesView:
    """Save the standard rates: costing rates, not pay. Kept on this PC, never in Excel."""
    session = _require(request)
    kind = workbook_kind(session.book.name)
    saved = session.settings.get_key(RATES_KEY)
    trades = {}
    for t, v in body.trades.items():
        name = re.sub(r"\s+", " ", t).strip()[:40]
        if not name or not v:
            continue
        if not 0 < v <= 1_000_000:
            raise HTTPException(422, f"{v} is not a daily rate")
        trades[name] = round(float(v), 2)
    # this workbook only: the other workbooks keep their own rates and multipliers
    books = dict(saved.get("books") or {})
    books[kind] = {"trades": trades, "use_worker_rates": body.use_worker_rates, "ot": body.ot,
                   "sunday": body.sunday, "holiday": body.holiday, "day_hours": body.day_hours}  # fmt: skip
    session.settings.set_key(RATES_KEY, books=books)
    _apply(request, session)
    return await get_rates(request)


# --- productivity: quantities done, units and norms (roadmap #6) ----------------------------------


def qty_key(name: str) -> str:
    """Quantities done belong to one workbook file (its month)."""
    return f"qty:{Path(name).name.casefold()}"


class Norm(BaseModel):
    hours: float = Field(gt=0, le=100_000)  # norm labour hours per unit
    source: str = Field("BOQ", max_length=40)  # BOQ, BSR, other


class QuantitiesRequest(BaseModel):
    quantities: dict[str, dict[str, float]]  # code -> week (Monday, YYYY-MM-DD) -> quantity
    units: dict[str, str] = {}  # code -> unit
    norms: dict[str, Norm] = {}  # code -> norm


@router.post("/quantities", response_model=SetupState)
def set_quantities(body: QuantitiesRequest, request: Request) -> SetupState:
    """Weekly quantities done per activity code (this workbook), with each code's unit and norm
    (kept for the project). Excel is not changed."""
    session = _require(request)
    book = session.book
    if book.places_key is None:
        raise HTTPException(409, "Check the workbook first.")
    quantities: dict[str, dict[str, float]] = {}
    for code, weeks in body.quantities.items():
        clean = {}
        for week, n in weeks.items():
            try:
                dt.date.fromisoformat(week)
            except ValueError as exc:
                raise HTTPException(422, f"{week!r} is not a date (YYYY-MM-DD)") from exc
            if not 0 <= n <= 10_000_000:
                raise HTTPException(422, f"{n} is out of range")
            if n:
                clean[week] = round(float(n), 3)
        if code.strip():
            quantities[code.strip()] = clean
    units = {c.strip(): u.strip()[:12] for c, u in body.units.items() if c.strip() and u.strip()}
    norms = {c.strip(): n.model_dump() for c, n in body.norms.items() if c.strip()}
    session.settings.set_key(qty_key(book.name), quantities=quantities)
    session.settings.set_key(book.places_key, units=units, norms=norms)
    _apply(request, session)
    return session.sync()


# --- fatigue and OT limits (roadmap #7) -----------------------------------------------------------

LIMITS_KEY = "limits"  # in the settings file, for every workbook
# Defaults until HR confirms them (the building trade's Wages Board decision or company policy).
DEFAULT_LIMITS = {
    "week_hours": 60.0,  # worked hours in any 7 days
    "week_ot": 20.0,  # overtime hours in any 7 days
    "days_in_row": 13,  # days in a row without a day off (more is flagged)
    "rest_hours": 8.0,  # rest between one day's Out and the next day's In (W02)
}


class Limits(BaseModel):
    week_hours: float = Field(60, gt=0, le=168)
    week_ot: float = Field(20, ge=0, le=168)
    days_in_row: int = Field(13, ge=1, le=60)
    rest_hours: float = Field(8, ge=0, le=24)


@router.post("/limits", response_model=Limits)
def set_limits(body: Limits, request: Request) -> Limits:
    """Save the fatigue and OT limits (settings, to be confirmed with HR)."""
    session = _session(request)
    session.settings.set_key(LIMITS_KEY, **body.model_dump())
    _apply(request, session)
    return body


# --- trades by calling-name letter ("INR-01" is a Rigger) ----------------------------------------

TRADE_KEY = (
    "trade_letters"  # in the settings file: {"letters": {"R": "Rigger", …}} for every workbook
)


class TradeLetters(BaseModel):
    letters: dict[str, str]  # letter (or two, like "PL") -> trade
    known: dict[str, str]  # the tool's own list, for "back to the defaults"
    unmatched: dict[str, int]  # letters in Labour Detail with no trade yet -> workers


class TradeLettersRequest(BaseModel):
    letters: dict[str, str]


def _letters_view(session: Session) -> TradeLetters:
    from app.domain.codes import TRADE_NAMES

    saved = session.settings.get_key(TRADE_KEY).get("letters")
    letters = dict(saved) if isinstance(saved, dict) else dict(TRADE_NAMES)
    return TradeLetters(letters=letters, known=dict(TRADE_NAMES), unmatched={})


@router.get("/trade-letters", response_model=TradeLetters)
async def get_trade_letters(request: Request) -> TradeLetters:
    """The calling-name letters and their trades, and Labour Detail's letters with none yet."""
    from app.domain.codes import parse_calling_name, trade_from_name

    session = _session(request)
    view = _letters_view(session)
    if request.app.state.has_service():
        workers = await run_service(request, lambda s: s.master().workers)
        for w in workers:
            if (
                isinstance(w.calling_name, str)
                and trade_from_name(w.calling_name, view.letters) is None
            ):
                parsed = parse_calling_name(re.sub(r"\s+", " ", w.calling_name.strip().upper()))
                if parsed:
                    view.unmatched[parsed.trade[-1]] = view.unmatched.get(parsed.trade[-1], 0) + 1
    return view


@router.post("/trade-letters", response_model=TradeLetters)
async def set_trade_letters(body: TradeLettersRequest, request: Request) -> TradeLetters:
    """Save the letters (every workbook uses them): a worker's trade comes from their calling
    name's letter, else from Labour Detail's trade column."""
    letters: dict[str, str] = {}
    for k, v in body.letters.items():
        key, trade = k.strip().upper(), re.sub(r"\s+", " ", v).strip()
        if not key or not trade:
            continue
        if not re.fullmatch(r"[A-Z]{1,2}", key):
            raise HTTPException(
                422, f"{k!r} is not a trade letter: one or two letters, like R or PL."
            )
        letters[key] = trade[:40]
    session = _session(request)
    session.settings.set_key(TRADE_KEY, letters=letters)
    _apply(request, session)
    return await get_trade_letters(request)
