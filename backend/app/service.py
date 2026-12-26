"""Entry service: preview, commit, read-back, undo and save against a live workbook (PLAN.md §8).

Every method here touches the workbook, so the API runs them on the ``ExcelWorker`` thread, one at
a time. A commit re-reads each day sheet it writes to (E07/E08 on fresh data), plans every entry,
and writes only when all of them are ``ok``: backup first, then the audit rows, then one batched
write, then a read-back that compares Excel's results with the preview.
"""

from __future__ import annotations

import datetime as dt
import logging
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.audit.backups import BackupManager
from app.audit.store import AuditStore, Batch, Change
from app.carryover import previous_days, previous_workbook
from app.config import Config
from app.domain.codes import (
    TRADE_NAMES,
    EmployeeCodeStatus,
    cell_text,
    employee_code_status,
    name_text,
    is_excel_error,
    person_key,
    trade_from_name,
)
from app.domain.crosscheck import add_cross_entry_issues
from app.domain.descriptions import descriptions
from app.domain.medical import (
    DEFAULT_ACTIVITY,
    DEFAULT_DAYS,
    DEFAULT_IN,
    DEFAULT_OUT,
    MAX_DAYS,
    medical_dates,
    medical_name,
)
from app.domain.models import (
    CellValue,
    Computed,
    DayHeader,
    DaySheet,
    Entry,
    Issue,
    MasterData,
    SnapshotMeta,
    WorkbookSnapshot,
    Worker,
    as_number,
    is_blank,
)
from app.domain.rules import compute_entry, effective_hours, same_hours
from app.domain.validators import (
    calendar_day_type,
    check_entry,
    check_header,
    fmt_hours,
    intended_date,
    make_issue,
)
from app.domain.writes import (
    ActivityInput,
    EntryInput,
    EntryPlan,
    RangeWrite,
    activity_list_cell,
    block_writes,
    header_fix_cells,
    plan_entry,
    same_value,
    unwritable_cells,
)
from app.excel.adapter import LiveWorkbook, WorkbookError
from app.excel.grid import date_to_excel_serial
from app.excel.refs import col_to_index, index_to_col, parse_cell, parse_range
from app.timecards import time_card_sheets

log = logging.getLogger("labour")


class ReadBack(BaseModel):
    sheet: str
    calling_name: str
    row: int
    ok: bool
    effective: CellValue = None  # what Excel shows after recalculation
    zidle: CellValue = None
    ot: CellValue = None
    mismatches: list[str] = Field(default_factory=list)


class CommitResult(BaseModel):
    status: Literal["rejected", "dry_run", "unchanged", "written", "failed"]
    plans: list[EntryPlan]
    batch_id: int | None = None
    backup: str | None = None
    readback: list[ReadBack] = Field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0


class UndoResult(BaseModel):
    status: Literal["undone", "conflict", "rejected", "failed"]
    batch_id: int
    undo_batch_id: int | None = None
    conflicts: list[str] = Field(default_factory=list)
    error: str | None = None
    note: str | None = None
    # the entries the undone push had put in Excel, as typed: the screen puts them back on the
    # manpower sheet to edit and push again, or to discard
    entries: list[EntryInput] = Field(default_factory=list)


class HeaderFixResult(BaseModel):
    status: Literal["written", "unchanged", "rejected", "failed"]
    batch_id: int | None = None
    changes: dict[str, tuple[CellValue, CellValue]] = Field(default_factory=dict)
    error: str | None = None


class CodeWrite(BaseModel):
    row: int  # Labour Detail row
    calling_name: str  # must still be on that row
    code: str


class ActivityAddResult(BaseModel):
    status: Literal["written", "rejected", "failed"]
    batch_id: int | None = None
    added: dict[str, str] = Field(default_factory=dict)  # cell -> code
    problems: list[str] = Field(default_factory=list)
    mismatches: list[str] = Field(default_factory=list)  # read-back
    error: str | None = None


ACTIVITY_CHARS = re.compile(r"[A-Z0-9][A-Z0-9-]*")


class CodeWriteResult(BaseModel):
    status: Literal["written", "rejected", "failed"]
    batch_id: int | None = None
    written: dict[str, tuple[CellValue, CellValue]] = Field(
        default_factory=dict
    )  # cell -> old, new
    problems: list[str] = Field(default_factory=list)
    mismatches: list[str] = Field(default_factory=list)  # read-back
    error: str | None = None


class MedicalRequest(BaseModel):
    base: str  # the worker's calling name, e.g. INC-08 (the medical line is INC-08 M)
    start: str  # first day sheet
    days: int = Field(DEFAULT_DAYS, ge=1, le=MAX_DAYS)  # working days, as the medical report says
    time_in: float = DEFAULT_IN
    time_out: float = DEFAULT_OUT
    activity: str = DEFAULT_ACTIVITY
    remark: str | None = None
    skip_holidays: bool = False  # Sundays are always skipped
    acknowledged: dict[str, list[str]] = Field(default_factory=dict)  # sheet -> rules


class MedicalPlan(BaseModel):
    base: str
    name: str | None = None
    row: int | None = None  # Labour Detail row of the medical line
    new_row: bool = False
    new_row_cells: list[str] = Field(default_factory=list)  # cells copied from the base row
    entries: list[EntryInput] = Field(default_factory=list)
    plans: list[EntryPlan] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    later: list[dt.date] = Field(default_factory=list)  # dates past this month
    notes: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)  # stop everything


class MedicalResult(BaseModel):
    status: Literal["written", "rejected", "failed"]
    plan: MedicalPlan
    row: CodeWriteResult | None = None  # the Labour Detail row batch, when one was added
    entries: CommitResult | None = None
    error: str | None = None


class TimeCardSheet(BaseModel):
    sheet: str
    cell: str | None  # where the calling name is typed (found next to the "Calling Name" label)
    current: CellValue = None
    practice: bool = False
    note: str | None = None  # why the cell could not be found, for the page


class Status(BaseModel):
    connected: bool
    mode: Literal["live", "demo"] = "live"
    workbook: str | None = None
    error: str | None = None
    unsaved_changes: bool = False
    backup: str | None = None
    excel_busy: float | None = None  # seconds Excel has been busy with a job (not answering yet)
    autosave: bool = True  # the tool saves the workbook by itself (switch beside "Save Excel file")
    saved_at: dt.datetime | None = None  # the latest save from the tool
    save_note: str | None = None  # why the latest automatic save did not happen (Excel busy…)
    file_path: str | None = None  # where the workbook is saved (None: never saved to a file)
    recovered_copy: bool = False  # Excel's recovered copy ("… (AutoRecovered).xlsb"), not the file
    missing_pushes: dict | None = None  # pushes this file has not got: {count, first, last, saved_at}


class WorkerView(BaseModel):
    row: int
    block: int
    calling_name: str
    person: str  # base code: a calling name and its role-suffix codes share it
    name: CellValue = None
    trade_group: CellValue = None  # from the calling name's letter, else Labour Detail's column
    trade_column: CellValue = None  # what Labour Detail's trade column says
    trade_source: Literal["name", "column"] = "column"
    employee_code: CellValue = None
    code_status: EmployeeCodeStatus
    bp: CellValue = None  # Labour Detail's Business Partner (the labour supplier billed)


class MasterView(BaseModel):
    workbook: str
    month: str
    holidays: list
    sheets: list[str]
    workers: list[WorkerView]
    activities: list[str]  # trimmed, unique, in list order
    day_types: list[str]
    check_activities: bool = True  # off: this workbook is kept without activity codes
    places: dict[str, str] = {}  # activity-code suffix -> place name (named on the start page)
    # activity code -> what it is in words (the office's own, else the MasterFormat title)
    descriptions: dict[str, str] = {}
    place_order: list[str] = []  # place suffixes bottom to top (the PM's order, for the flowline)
    plan: dict[str, dict[str, float]] = {}  # trade -> week (Monday) -> planned people a day
    # standard costing rates: {"trades": {trade: daily rate}, "workers": {calling name: daily
    # rate} (Labour Detail's column, when used), "ot", "sunday", "holiday": multipliers,
    # "day_hours": hours in a standard day}; empty when the QS has not given any
    rates: dict = {}
    quantities: dict[str, dict[str, float]] = {}  # code -> week (Monday) -> quantity done
    units: dict[str, str] = {}  # code -> unit of its quantity (m3, t, m2…)
    norms: dict[str, dict] = {}  # code -> {"hours": norm hours per unit, "source": "BOQ"}
    limits: dict = {}  # fatigue and OT limits: week_hours, week_ot, days_in_row, rest_hours


class EntryView(BaseModel):
    entry: Entry
    computed: Computed | None = None
    issues: list[Issue] = Field(default_factory=list)


class DayView(BaseModel):
    header: DayHeader
    expected_date: str | None = None
    expected_day_type: str | None = None
    header_issues: list[Issue] = Field(default_factory=list)
    entries: list[EntryView] = Field(default_factory=list)


class PreviousMonth(BaseModel):
    """The previous month's last days (sheets 0, -1, …) and the file they come from."""

    source: str | None = None
    days: dict[str, DayView] = Field(default_factory=dict)


class EntryService:
    def __init__(
        self,
        connect: Callable[[], LiveWorkbook],
        config: Config,
        audit: AuditStore,
        backups: BackupManager,
        mode: Literal["live", "demo"] = "live",
    ):
        self._connect = connect
        self.mode = mode
        self.config = config
        self.template = config.template
        self.progress: dict | None = None  # {"done", "total", "step"} while snapshot() reads
        self.source_path: Path | None = None  # the workbook's file, when known (carry-over)
        self._previous: tuple[Path | None, list[DaySheet]] | None = None
        self.audit = audit
        self.backups = backups
        self._workbook: LiveWorkbook | None = None
        self._master: MasterData | None = None
        self._days: dict[str, DaySheet] = {}
        self._unsaved = False
        self.last_write = 0.0  # time.monotonic() of the latest write by the tool (automatic save)
        self.saved_at: dt.datetime | None = None  # the latest save of the workbook from the tool
        self.save_note: str | None = None  # why the latest automatic save did not happen
        self.snapshot_at: dt.datetime | None = None  # the latest whole copy (app/snapshots.py)
        self.snapshot_note: str | None = None  # why the latest copy did not happen
        # when this session started: pushes before it and newer than the file's latest save are
        # missing from the file (save tracking, app/recovery.py)
        self.started_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        self._last_reread = float("-inf")
        self._card_copies: dict = {}  # sheet -> the tool's copy of that card (app/cardcopy.py)
        self.last_epf: dict | None = None  # what the latest card copy got as its EPF No.
        self._card_pages: dict = {}  # sheet -> the tool's page setup for its copy of that card

    @property
    def unsaved(self) -> bool:
        """The tool has written to Excel since the workbook was last saved."""
        return self._unsaved

    @unsaved.setter
    def unsaved(self, value: bool) -> None:
        if value:
            self.last_write = time.monotonic()
        self._unsaved = value

    # --- connection ---

    @property
    def workbook(self) -> LiveWorkbook:
        if self._workbook is None:
            self._workbook = self._connect()
        return self._workbook

    def disconnect(self) -> None:
        self._card_copies.clear()  # they went with Excel
        self._workbook = None
        self._master = None
        self._days.clear()

    @property
    def trade_letters(self) -> dict[str, str]:
        """Calling-name trade letters: the ones set on the Codes page, else the known ones."""
        return self.config.trade_letters if self.config.trade_letters is not None else TRADE_NAMES

    def set_config(self, config: Config) -> None:
        """New month / holidays / registration files from the start page (same layout)."""
        self.config = config
        self.template = config.template

    def snapshot(self) -> WorkbookSnapshot:
        """Every sheet read fresh (the health check); the caches are refreshed with it. Live, sheet
        by sheet with ``progress`` set, so the start page can show how far reading through Excel
        has got (it can take a while on a slow PC)."""
        wb = self.workbook
        if self.mode == "demo":
            snap = wb.snapshot()  # a copy in memory: instant
        else:
            started = time.perf_counter()
            names = wb.day_sheet_names()
            self.progress = {"done": 0, "total": len(names) + 1, "step": "Labour Detail"}
            try:
                master = wb.read_master()  # first: it tells how many rows the day sheets need
                days = []
                for i, sheet in enumerate(names, start=1):
                    self.progress = {"done": i, "total": len(names) + 1, "step": f"sheet {sheet}"}
                    days.append(wb.read_day(sheet))
                meta = SnapshotMeta(source_name=wb.name, read_at=dt.datetime.now().astimezone())
                snap = WorkbookSnapshot(meta=meta, master=master, days=days)
            finally:
                self.progress = None
            log.info("read %s from Excel: %d sheets in %.1f s", snap.meta.source_name,
                     len(names) + 1, time.perf_counter() - started)  # fmt: skip
        self._master = snap.master
        self._days = {d.header.sheet: d for d in snap.days}
        return snap

    # --- cached reads (previews); writes always re-read ---

    def master(self, fresh: bool = False) -> MasterData:
        if fresh or self._master is None:
            self._master = self.workbook.read_master()
        return self._master

    def day(self, sheet: str, fresh: bool = False) -> DaySheet:
        if sheet not in self.workbook.day_sheet_names():
            raise KeyError(f"no day sheet {sheet!r}")
        if fresh or sheet not in self._days:
            self._days[sheet] = self.workbook.read_day(sheet)
        return self._days[sheet]

    def _forget(self, sheets) -> None:
        for sheet in sheets:
            self._days.pop(sheet, None)

    def master_view(self, fresh: bool = False) -> MasterView:
        m, t = self.master(fresh), self.template
        return MasterView(
            workbook=self.workbook.name,
            month=self.config.month,
            holidays=self.config.holidays,
            sheets=self.workbook.day_sheet_names(),
            workers=[
                WorkerView(row=w.row, block=t.block_for_master_row(w.row),
                           calling_name=w.calling_name, person=person_key(w.calling_name),
                           name=w.name, trade_group=trade or w.trade_group,
                           trade_column=w.trade_group, trade_source="name" if trade else "column",
                           employee_code=w.employee_code, bp=w.bp,
                           code_status=employee_code_status(w.employee_code))
                for w in m.workers
                for trade in [trade_from_name(w.calling_name, self.trade_letters)]
            ],
            activities=list(dict.fromkeys(a.code for a in m.activities)),
            day_types=m.day_types,
            check_activities=self.config.check_activities,
            places=self.config.places,
            descriptions=descriptions(list(dict.fromkeys(a.code for a in m.activities)),
                                      self.config.descriptions),
            place_order=self.config.place_order,
            plan=self.config.plan,
            rates=self._rates(m),
            quantities=self.config.quantities,
            units=self.config.units,
            norms=self.config.norms,
            limits=self.config.limits,
        )  # fmt: skip

    def _rates(self, m: MasterData) -> dict:
        r = self.config.rates
        if not r or not (r.get("trades") or r.get("use_worker_rates")):
            return {}
        workers = {}
        if r.get("use_worker_rates"):
            for w in m.workers:
                v = as_number(w.daily_rate)
                if isinstance(w.calling_name, str) and v and v > 0:
                    workers[w.calling_name] = v
        return {**{k: v for k, v in r.items() if k != "use_worker_rates"}, "workers": workers}

    def day_view(self, sheet: str, fresh: bool = False) -> DayView:
        day, t = self.day(sheet, fresh), self.template
        codes = {a.code for a in self.master().activities}
        month, holidays = self.config.month_start, self.config.holidays
        expected = intended_date(sheet, month)
        return DayView(
            header=day.header,
            expected_date=expected.isoformat() if expected else None,
            expected_day_type=calendar_day_type(expected, holidays) if expected else None,
            header_issues=check_header(day.header, month, holidays, t),
            entries=[
                EntryView(entry=e, computed=compute_entry(e, day.header.day_type),
                          issues=check_entry(e, day.header.day_type, codes, t,
                                             self.config.check_activities))
                for e in day.entries
            ],
        )  # fmt: skip

    def status(self) -> Status:
        try:
            wb = self.workbook
        except WorkbookError as exc:
            return Status(connected=False, mode=self.mode, error=str(exc))
        name = wb.status_name() if hasattr(wb, "status_name") else wb.name
        backup = self.backups.session_backup(name)
        # where it is saved: asked again only when the name changes (Save As)
        if getattr(self, "_path_of", (None, None))[0] != name:
            try:
                path = getattr(wb, "full_path", None)
            except WorkbookError:
                path = None
            self._path_of = (name, str(path) if path else None)
            from app.recovery import missing_pushes

            try:
                gap = missing_pushes(self, self._path_of[1], self.started_at)
            except Exception:
                gap = None
            self._missing = gap.model_dump() if gap else None
        return Status(connected=True, mode=self.mode, workbook=name, saved_at=self.saved_at,
                      save_note=self.save_note, file_path=self._path_of[1],
                      missing_pushes=getattr(self, "_missing", None),
                      recovered_copy=is_recovered_copy(name),
                      unsaved_changes=self.unsaved,
                      backup=str(backup) if backup else None)  # fmt: skip

    # --- preview / commit ---

    def preview(self, entries: list[EntryInput], fresh: bool = False) -> list[EntryPlan]:
        """Plans against the cached sheets (fast enough to run while typing). An activity code or
        a worker the cache doesn't know may have been added in Excel since: then Labour Detail and
        the sheets are read again (at most every few seconds) before the entry is called wrong."""
        plans = self._plan(entries, self.master(fresh), fresh)
        if not fresh and self._maybe_stale(plans):
            plans = self._plan(entries, self.master(fresh=True), fresh=True)
        return plans

    STALE_RULES = frozenset({"E04", "E07"})  # unknown activity code, worker not on the sheet
    REREAD_AFTER = 3.0  # seconds between such re-reads (a code typed letter by letter)

    def _maybe_stale(self, plans: list[EntryPlan]) -> bool:
        if not any(i.rule in self.STALE_RULES for p in plans for i in p.issues):
            return False
        now = time.monotonic()
        if now - self._last_reread < self.REREAD_AFTER:
            return False
        self._last_reread = now
        return True

    def commit(self, entries: list[EntryInput], user: str, dry_run: bool = False,
               supervisor: str | None = None,
               owners: dict[str, str] | None = None) -> CommitResult:  # fmt: skip
        """``supervisor``: whose manpower sheet these entries are from (kept with the push).
        ``owners``: entries ("sheet|calling name") that keep a supervisor of their own, e.g. a
        correction to a sheet pushed earlier; the rest go to ``supervisor``."""
        started = time.perf_counter()
        if not user.strip():
            raise ValueError("a user name is required for writes")
        known = {n.casefold(): n for n, _ in self.audit.supervisors()}

        def spelt(name: str | None) -> str | None:  # "kamal" when "Kamal" is known
            name = clean_name(name or "")[:80] or None
            return known.get(name.casefold(), name) if name else None

        supervisor = spelt(supervisor)
        kept = {k: v for k, v in ((k, spelt(v)) for k, v in (owners or {}).items()) if v}
        wb = self.workbook
        plans = self._plan(entries, self.master(fresh=True), fresh=True)

        def result(status, **kw) -> CommitResult:
            return CommitResult(status=status, plans=plans,
                                seconds=round(time.perf_counter() - started, 3), **kw)  # fmt: skip

        if not plans or not all(p.ok for p in plans):
            return result("rejected")
        if dry_run:
            return result("dry_run")

        def own(batch_id: int | None) -> None:
            by: dict[str, list[tuple[str, str, dict]]] = {}
            for p in plans:
                name = kept.get(f"{p.input.sheet}|{p.input.calling_name}") or supervisor
                if name:
                    by.setdefault(name, []).append(
                        (p.input.sheet, p.input.calling_name, p.input.model_dump(mode="json"))
                    )
            for name, rows in by.items():
                self.audit.own(batch_id, user, wb.name, name, rows)

        changed = [p for p in plans if p.changes]
        if not changed:
            own(None)
            return result("unchanged")
        writes = [w for p in changed for w in p.writes if _range_changes(w, p.old)]
        if bad := unwritable_cells(writes, self.template):  # last line of defence (E09)
            raise RuntimeError(f"refusing to write outside the input cells: {bad}")

        try:
            backup = self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return result("failed", error=f"Backup failed, nothing written: {exc}")
        changes = [
            Change(sheet=p.input.sheet, cell=cell, calling_name=p.input.calling_name,
                   old=old, new=new)
            for p in changed for cell, (old, new) in p.changes.items()
        ]  # fmt: skip
        batch_id = self.audit.start("write", user, wb.name, changes)
        self._forget({w.sheet for w in writes})  # cached copies are stale from here on
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True  # part of the batch may be in; undo restores it from the audit
            self.audit.finish(batch_id, "failed", str(exc))
            return result("failed", batch_id=batch_id, backup=str(backup), error=str(exc))
        self.unsaved = True
        try:
            readback = [self._read_back(p) for p in changed]
        except WorkbookError as exc:  # written, but Excel could not be read back just now
            self.audit.finish(batch_id, "done", f"read-back failed: {exc}")
            own(batch_id)
            return result("written", batch_id=batch_id, backup=str(backup),
                          error=f"Written, but the check read-back failed: {exc}")  # fmt: skip
        bad_reads = sum(not r.ok for r in readback)
        self.audit.finish(
            batch_id, "done", f"{bad_reads} read-back mismatches" if bad_reads else None
        )
        own(batch_id)
        return result("written", batch_id=batch_id, backup=str(backup), readback=readback)

    def _plan(
        self, entries: list[EntryInput], master: MasterData, fresh: bool = False
    ) -> list[EntryPlan]:
        days = {sheet: self.day(sheet, fresh) for sheet in {e.sheet for e in entries}}
        return self._plan_on(entries, master, days)

    def _plan_on(
        self, entries: list[EntryInput], master: MasterData, days: dict[str, DaySheet]
    ) -> list[EntryPlan]:
        """Plan entries against the given sheets (fresh, cached, or simulated)."""
        codes = {a.code for a in master.activities}
        plans, seen = [], set()
        for e in entries:
            plan = plan_entry(e, days[e.sheet], codes, self.config.month_start,
                              self.config.holidays, self.template,
                              check_activities=self.config.check_activities)  # fmt: skip
            key = (e.sheet, e.calling_name)
            if key in seen:
                plan.issues.append(make_issue("E07", f"{e.calling_name} is entered twice in this "
                                              f"batch for sheet {e.sheet}.", sheet=e.sheet,
                                              calling_name=e.calling_name))  # fmt: skip
            seen.add(key)
            plans.append(plan)
        names = set(self.workbook.day_sheet_names())
        around = {str(int(s) + d) for s in days if s.isdigit() for d in (-1, 1)} & names
        context = {**{s: self.day(s) for s in around - set(days)}, **days}
        add_cross_entry_issues(plans, context, master, self.template)
        return plans

    def _read_back(self, plan: EntryPlan) -> ReadBack:
        """Excel's recalculated E, ZIDLE and OT plus the written inputs, against the plan."""
        t, r = self.template, plan.row
        last_col = max(col_to_index(v) for v in t.cols.model_dump().values())
        values = self.workbook.read_range(
            plan.input.sheet, f"A{r}:{index_to_col(last_col)}{r + t.block_size - 1}"
        )

        def at(cell: str) -> CellValue:
            row, col = parse_cell(cell)
            return values[row - r][col - 1]

        c = t.cols
        effective = at(f"{c.effective}{r}")
        zidle = at(f"{c.upload_hours}{r + t.zidle_row - 1}")
        ot = at(f"{c.upload_ot}{r + t.ot_row - 1}")
        mismatches = [
            f"{cell} reads {at(cell)!r}, wrote {value!r}"
            for w in plan.writes for cell, value in w.cells() if not same_value(at(cell), value)
        ]  # fmt: skip
        p = plan.preview
        if p is not None:
            for label, excel, mine in (("effective", effective, p.effective),
                                       ("ZIDLE", zidle, p.zidle), ("OT", ot, p.ot)):  # fmt: skip
                if not same_hours(as_number(excel), mine):
                    mismatches.append(f"Excel {label} {excel!r}, preview {mine!r}")
        elif not all(v is None for v in (effective, zidle, ot)):  # cleared block
            mismatches.append(f"cleared, but Excel still shows E={effective!r}")
        return ReadBack(sheet=plan.input.sheet, calling_name=plan.input.calling_name, row=r,
                        ok=not mismatches, effective=effective, zidle=zidle, ot=ot,
                        mismatches=mismatches)  # fmt: skip

    # --- undo ---

    def undo(self, batch_id: int, user: str) -> UndoResult:
        if not user.strip():
            raise ValueError("a user name is required for undo")

        def reject(error: str) -> UndoResult:
            return UndoResult(status="rejected", batch_id=batch_id, error=error)

        batch = self.audit.batch(batch_id)
        if batch is None or batch.kind != "write":
            return reject("No such write batch.")
        if batch.undone_by is not None:
            return reject(f"Already undone by batch {batch.undone_by}.")
        wb = self.workbook
        if batch.workbook != wb.name:
            return reject(f"Batch was written to {batch.workbook}, not {wb.name}.")

        if not self.audit.changes(batch_id):  # its cell-by-cell log cleaned up (app/housekeeping)
            return reject(
                f"Push #{batch_id} is too old to undo: the cell-by-cell record of pushes older than "
                "six months is cleaned up. Change those entries on the sheet instead."
            )
        t = self.template
        header_cells = set(header_fix_cells(t).values())
        by_block: dict[tuple[str, int], list[Change]] = {}
        header_changes: list[Change] = []
        code_changes: list[Change] = []
        for ch in self.audit.changes(batch_id):
            if ch.sheet == t.master_sheet:
                code_changes.append(ch)
                continue
            if ch.cell in header_cells:
                header_changes.append(ch)
                continue
            row = parse_cell(ch.cell)[0]
            first = row - (row - t.first_block_row) % t.block_size
            by_block.setdefault((ch.sheet, first), []).append(ch)

        writes: list[RangeWrite] = []
        undo_changes: list[Change] = []
        conflicts: list[str] = []
        for ch in header_changes:  # header fixes: cell by cell
            [[now]] = self.workbook.read_range(ch.sheet, ch.cell)
            if same_value(now, ch.old):
                continue
            if not same_value(now, ch.new):
                conflicts.append(
                    f"{ch.sheet}!{ch.cell} changed since: now {now!r}, wrote {ch.new!r}"
                )
                continue
            writes.append(RangeWrite(sheet=ch.sheet, address=ch.cell, values=[[ch.old]]))
            undo_changes.append(Change(sheet=ch.sheet, cell=ch.cell, old=now, new=ch.old))
        lost_formulas = 0
        name_col = col_to_index(t.master_cols.calling_name)
        added_rows = {parse_cell(ch.cell)[0] for ch in code_changes
                      if parse_cell(ch.cell)[1] == name_col and is_blank(ch.old)}  # fmt: skip
        for row in sorted(added_rows):  # a worker the tool added: only while their block is empty
            if used := self._sheets_with_input(t.block_for_master_row(row)):
                conflicts.append(f"The worker added in Labour Detail row {row} still has entries "
                                 f"on sheet(s) {', '.join(used)}; undo those first.")  # fmt: skip
        for ch in code_changes:  # Labour Detail codes: cell by cell, row must not have moved
            row = parse_cell(ch.cell)[0]
            name_cell = f"{t.master_cols.calling_name}{row}"
            listed = activity_list_cell(t, ch.cell)  # an added activity code: no worker on its row
            name = (
                ch.calling_name if listed else self.workbook.read_range(ch.sheet, name_cell)[0][0]
            )
            [[now]] = self.workbook.read_range(ch.sheet, ch.cell)
            if name != ch.calling_name:
                conflicts.append(f"{ch.sheet}!{name_cell} is now {name!r}, was {ch.calling_name!r}")
                continue
            if not same_value(now, ch.new):
                if not same_value(now, ch.old):
                    conflicts.append(f"{ch.sheet}!{ch.cell} changed since: now {now!r}, "
                                     f"wrote {ch.new!r}")  # fmt: skip
                continue
            old = ch.old
            if is_excel_error(old):  # was a lookup formula; the tool never writes formulas
                old, lost_formulas = None, lost_formulas + 1
            writes.append(RangeWrite(sheet=ch.sheet, address=ch.cell, values=[[old]]))
            undo_changes.append(Change(sheet=ch.sheet, cell=ch.cell, calling_name=ch.calling_name,
                                       old=now, new=old))  # fmt: skip
        for (sheet, r), changes in by_block.items():
            current = self._read_inputs(sheet, r)
            name = changes[0].calling_name
            if current["name"] != name:  # E07: the block now belongs to someone else
                conflicts.append(f"{sheet}!A{r} is now {current['name']!r}, was {name!r}")
                continue
            target = dict(current["cells"])
            for ch in changes:
                now = current["cells"][ch.cell]
                if same_value(now, ch.old):
                    continue  # never written (failed batch) or already back
                if not same_value(now, ch.new):
                    conflicts.append(f"{sheet}!{ch.cell} changed since: now {now!r}, "
                                     f"wrote {ch.new!r}")  # fmt: skip
                    continue
                target[ch.cell] = ch.old
                undo_changes.append(Change(sheet=sheet, cell=ch.cell, calling_name=name,
                                           old=now, new=ch.old))  # fmt: skip
            writes += self._block_ranges(sheet, r, name, target)
        if conflicts:
            return UndoResult(status="conflict", batch_id=batch_id, conflicts=conflicts)
        if not undo_changes:
            return reject("Nothing to undo: the cells already hold the old values.")
        back = self._undone_entries(by_block)
        allow = {
            "allow_header": bool(header_changes),
            "allow_codes": bool(code_changes),
            "allow_worker_rows": {parse_cell(ch.cell)[0] for ch in code_changes},
            "allow_activity_list": any(activity_list_cell(t, ch.cell) for ch in code_changes),
        }
        if bad := unwritable_cells(writes, t, **allow):
            raise RuntimeError(f"refusing to write outside the input cells: {bad}")
        try:
            self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return UndoResult(status="failed", batch_id=batch_id, error=f"Backup failed: {exc}")
        undo_id = self.audit.start("undo", user, wb.name, undo_changes, undo_of=batch_id)
        self._forget({w.sheet for w in writes})
        if code_changes:
            self._master = None
            self._days.clear()
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True
            self.audit.finish(undo_id, "failed", str(exc))
            return UndoResult(status="failed", batch_id=batch_id, undo_batch_id=undo_id,
                              error=str(exc))  # fmt: skip
        self.unsaved = True
        self.audit.finish(undo_id, "done")
        note = (f"{lost_formulas} cell(s) held a broken lookup formula (#N/A); they are blank now. "
                "The backup copy still has the formulas.") if lost_formulas else None  # fmt: skip
        return UndoResult(status="undone", batch_id=batch_id, undo_batch_id=undo_id, note=note,
                          entries=back)  # fmt: skip

    def _undone_entries(self, by_block: dict[tuple[str, int], list[Change]]) -> list[EntryInput]:
        """The day-sheet entries an undo takes out of Excel, as they are there now (what the push
        wrote): back on the manpower sheet they can be corrected and pushed again. ``overwrite`` is
        set where the undo brings back an earlier entry (a correction undone): pushing again
        replaces it, as the push did. A cleared block (nothing to bring back) is left out."""
        out: list[EntryInput] = []
        for sheet in dict.fromkeys(s for s, _ in by_block):
            entries = {e.row: e for e in self.workbook.read_day(sheet).entries}
            for (s, r), changes in by_block.items():
                e = entries.get(r)
                if s != sheet or e is None or not e.has_input or not e.calling_name:
                    continue
                try:
                    out.append(entry_as_input(e, overwrite=any(not is_blank(ch.old)
                                                               for ch in changes)))  # fmt: skip
                except ValueError:  # a cell the form can't hold (junk typed in Excel): left out
                    continue
        return out

    def _read_inputs(self, sheet: str, r: int) -> dict:
        """Column A and every input cell of the block starting at row r, in one read."""
        t, c = self.template, self.template.cols
        n = t.activity_rows[1] - t.activity_rows[0] + 1
        last_col = max(col_to_index(x) for x in (c.time_in, c.time_out, c.activity, c.hours,
                                                 c.additional, c.remarks))  # fmt: skip
        values = self.workbook.read_range(sheet, f"A{r}:{index_to_col(last_col)}{r + n - 1}")

        def at(col: str, row: int) -> CellValue:
            return values[row - r][col_to_index(col) - 1]

        cells = {
            f"{col}{r}": at(col, r) for col in (c.time_in, c.time_out, c.additional, c.remarks)
        }
        for i in range(n):
            cells[f"{c.activity}{r + i}"] = at(c.activity, r + i)
            cells[f"{c.hours}{r + i}"] = at(c.hours, r + i)
        name = at(c.calling_name, r)
        return {"name": name_text(name), "cells": cells}  # a number-only name as its text

    def _block_ranges(
        self, sheet: str, r: int, name: str | None, cells: dict[str, CellValue]
    ) -> list[RangeWrite]:
        """The four block ranges holding ``cells`` (the whole block's inputs)."""
        c, n = (
            self.template.cols,
            self.template.activity_rows[1] - self.template.activity_rows[0] + 1,
        )
        entry = EntryInput.model_construct(
            sheet=sheet, calling_name=name or "", time_in=cells[f"{c.time_in}{r}"],
            time_out=cells[f"{c.time_out}{r}"], additional=cells[f"{c.additional}{r}"],
            remark=cells[f"{c.remarks}{r}"],
            activities=[ActivityInput.model_construct(code=cells[f"{c.activity}{r + i}"],
                                                      hours=cells[f"{c.hours}{r + i}"])
                        for i in range(n)],
        )  # fmt: skip
        writes = block_writes(entry, sheet, r, self.template)
        # block_writes trims codes; undo must restore exactly what was there.
        for i in range(n):
            writes[1].values[i][0] = cells[f"{c.activity}{r + i}"]
        return writes

    # --- header fix (H01-H03; needs the user's explicit approval, PLAN.md §2 rule 2) ---

    def fix_header(self, sheet: str, fields: list[str], user: str) -> HeaderFixResult:
        """Write the expected date (F3), day type (H3) and/or sheet number (F4) of a day sheet."""
        if not user.strip():
            raise ValueError("a user name is required for writes")
        cells = header_fix_cells(self.template)
        if unknown := set(fields) - set(cells):
            raise ValueError(f"unknown header fields: {sorted(unknown)}")
        expected = intended_date(sheet, self.config.month_start)
        if expected is None:
            return HeaderFixResult(status="rejected", error=f"Sheet {sheet} is not a day of "
                                   f"{self.config.month}.")  # fmt: skip
        wb = self.workbook
        h = self.day(sheet, fresh=True).header
        current = {"date": h.date_raw, "day_type": h.day_type, "sheet_no": h.sheet_no}
        wanted = {
            "date": date_to_excel_serial(expected),
            "day_type": calendar_day_type(expected, self.config.holidays),
            "sheet_no": float(sheet),
        }
        changes = [
            Change(sheet=sheet, cell=cells[f], old=current[f], new=wanted[f])
            for f in fields if not same_value(current[f], wanted[f])
        ]  # fmt: skip
        if not changes:
            return HeaderFixResult(status="unchanged")
        writes = [RangeWrite(sheet=sheet, address=c.cell, values=[[c.new]]) for c in changes]
        if bad := unwritable_cells(writes, self.template, allow_header=True):
            raise RuntimeError(f"refusing to write outside the header cells: {bad}")
        try:
            self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return HeaderFixResult(status="failed", error=f"Backup failed, nothing written: {exc}")
        batch_id = self.audit.start("write", user, wb.name, changes)
        self._forget({sheet})
        result = {c.cell: (c.old, c.new) for c in changes}
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True
            self.audit.finish(batch_id, "failed", str(exc))
            return HeaderFixResult(status="failed", batch_id=batch_id, changes=result,
                                   error=str(exc))  # fmt: skip
        self.unsaved = True
        self.audit.finish(batch_id, "done", "header fix")
        return HeaderFixResult(status="written", batch_id=batch_id, changes=result)

    # --- employee codes in Labour Detail (Phase 4; approved by the user, PLAN.md §2 rule 2) ---

    def write_codes(self, items: list[CodeWrite], user: str) -> CodeWriteResult:
        """Write approved employee codes into Labour Detail G (replacing blanks, 0 and the broken
        #N/A lookups with values). Every row is re-checked on a fresh read first."""
        if not user.strip():
            raise ValueError("a user name is required for writes")
        t, wb = self.template, self.workbook
        master = self.master(fresh=True)
        by_row = {w.row: w for w in master.workers}
        holders: dict[str, list[str]] = {}
        for w in master.workers:
            if employee_code_status(w.employee_code) == EmployeeCodeStatus.VALID:
                holders.setdefault(w.employee_code, []).append(w.calling_name)
        problems, changes = [], []
        col = t.master_cols.employee_code
        for item in items:
            w = by_row.get(item.row)
            code = item.code.strip().upper()
            if w is None or w.calling_name != item.calling_name:
                now = w.calling_name if w else "nobody"
                problems.append(f"Row {item.row} is {now} now, not {item.calling_name}.")
            elif employee_code_status(w.employee_code) == EmployeeCodeStatus.VALID:
                problems.append(f"{w.calling_name} already has {w.employee_code}.")
            elif employee_code_status(code) != EmployeeCodeStatus.VALID:
                problems.append(f"{code!r} for {w.calling_name} is not X##### or XIN###.")
            elif others := [n for n in holders.get(code, [])
                            if person_key(n) != person_key(w.calling_name)]:  # fmt: skip
                problems.append(f"{code} is already used by {', '.join(others)}.")
            else:
                cell = f"{col}{w.row}"
                change = Change(sheet=t.master_sheet, cell=cell, calling_name=w.calling_name,
                                old=w.employee_code, new=code)  # fmt: skip
                changes.append(change)
        if problems or not changes:
            return CodeWriteResult(status="rejected", problems=problems or ["Nothing to write."])
        writes = [RangeWrite(sheet=c.sheet, address=c.cell, values=[[c.new]]) for c in changes]
        if bad := unwritable_cells(writes, t, allow_codes=True):
            raise RuntimeError(f"refusing to write outside Labour Detail G: {bad}")
        try:
            self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return CodeWriteResult(status="failed", error=f"Backup failed, nothing written: {exc}")
        batch_id = self.audit.start("write", user, wb.name, changes)
        self._master = None
        self._days.clear()  # upload lines on every sheet look the codes up
        written = {c.cell: (c.old, c.new) for c in changes}
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True
            self.audit.finish(batch_id, "failed", str(exc))
            return CodeWriteResult(status="failed", batch_id=batch_id, written=written,
                                   error=str(exc))  # fmt: skip
        self.unsaved = True
        mismatches = []
        try:
            for c in changes:
                [[now]] = wb.read_range(c.sheet, c.cell)
                if not same_value(now, c.new):
                    mismatches.append(f"{c.cell} reads {now!r}, wrote {c.new!r}")
        except WorkbookError as exc:  # written; only the check failed
            mismatches.append(f"Written, but the check read-back failed: {exc}")
        self.audit.finish(batch_id, "done", "employee codes")
        return CodeWriteResult(status="written", batch_id=batch_id, written=written,
                               mismatches=mismatches)  # fmt: skip

    # --- new activity codes in the Labour Detail activity list (approved by the user) ---

    def add_activities(self, codes: list[str], user: str) -> ActivityAddResult:
        """Add codes to the activity list: each in the next empty (or space-only) cell of column
        L, checked against a fresh read. Written trimmed and in capitals, as the list holds them."""
        if not user.strip():
            raise ValueError("a user name is required for writes")
        t, wb = self.template, self.workbook
        master = self.master(fresh=True)
        have = {a.code.upper(): a.row for a in master.activities}
        problems, new = [], []
        for raw in codes:
            code = raw.strip().upper()
            if not code:
                continue
            if not ACTIVITY_CHARS.fullmatch(code) or len(code) > 40:
                problems.append(f"{raw.strip()!r} is not an activity code: letters, digits and "
                                "dashes only, e.g. 03-11-00-00-P.")  # fmt: skip
            elif code in have:
                problems.append(f"{code} is already in the list (Labour Detail L{have[code]}).")
            elif code not in new:
                new.append(code)
        if problems or not new:
            return ActivityAddResult(status="rejected", problems=problems or ["Nothing to add."])
        first_row, _ = t.activity_start
        last_row = max(t.master_rows[1], parse_range(t.activity_list)[1][0])
        used = {a.row for a in master.activities}
        free = [r for r in range(first_row, last_row + 1) if r not in used]
        if len(free) < len(new):
            return ActivityAddResult(status="rejected", problems=[
                f"The activity list has room for {len(free)} more code(s) (up to row {last_row})."
            ])  # fmt: skip
        col = parse_range(t.activity_list)[0][1]
        letter = index_to_col(col)
        changes = []
        for code, row in zip(new, free, strict=False):
            [[old]] = wb.read_range(t.master_sheet, f"{letter}{row}")  # a space-padded cell
            changes.append(Change(sheet=t.master_sheet, cell=f"{letter}{row}", old=old, new=code))
        writes = [RangeWrite(sheet=c.sheet, address=c.cell, values=[[c.new]]) for c in changes]
        if bad := unwritable_cells(writes, t, allow_activity_list=True):
            raise RuntimeError(f"refusing to write outside the activity list: {bad}")
        try:
            self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return ActivityAddResult(
                status="failed", error=f"Backup failed, nothing written: {exc}"
            )
        batch_id = self.audit.start("write", user, wb.name, changes)
        self._master = None
        added = {c.cell: c.new for c in changes}
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True
            self.audit.finish(batch_id, "failed", str(exc))
            return ActivityAddResult(
                status="failed", batch_id=batch_id, added=added, error=str(exc)
            )
        self.unsaved = True
        mismatches = []
        try:
            for c in changes:
                [[now]] = wb.read_range(c.sheet, c.cell)
                if not same_value(now, c.new):
                    mismatches.append(f"{c.cell} reads {now!r}, wrote {c.new!r}")
        except WorkbookError as exc:
            mismatches.append(f"Written, but the check read-back failed: {exc}")
        self.audit.finish(batch_id, "done", "activity codes")
        return ActivityAddResult(status="written", batch_id=batch_id, added=added,
                                 mismatches=mismatches)  # fmt: skip

    # --- the previous month's last days (suggestions and the day builder on the 1st) ---

    def workbook_path(self) -> Path | None:
        """The workbook's file (asks Excel for the path when it is not known: Excel thread)."""
        try:
            return self.source_path or getattr(self.workbook, "full_path", None)
        except WorkbookError:
            return None

    def previous_source(self) -> Path | None:
        """The previous month's workbook next to this one (asks Excel for the path: Excel thread)."""  # noqa: E501
        return previous_workbook(self.workbook_path())

    def load_previous(self, prev: Path | None) -> list[DaySheet]:
        """Read ``prev``'s last days (a file read: no need for the Excel thread); cached."""
        if self._previous is not None and self._previous[0] == prev:
            return self._previous[1]
        days: list[DaySheet] = []
        if prev is not None:
            try:
                days = previous_days(prev, self.template)
            except Exception as exc:  # damaged, open elsewhere, other layout: go without
                log.warning("previous month %s not read: %s", prev.name, exc)
        self._previous = (prev, days)
        return days

    def previous_month_days(self) -> list[DaySheet]:
        """The previous month's workbook's last day sheets with entries, as sheets 0, -1, …;
        empty when there is no such file next to this one or it cannot be read."""
        return self.load_previous(self.previous_source())

    def previous_month_view(self) -> PreviousMonth:
        days = self.previous_month_days()
        source = self._previous[0].name if self._previous and self._previous[0] else None
        return PreviousMonth(
            source=source,
            days={d.header.sheet: DayView(
                header=d.header, expected_date=None, expected_day_type=None, header_issues=[],
                entries=[EntryView(entry=e, computed=compute_entry(e, d.header.day_type), issues=[])
                         for e in d.entries],
            ) for d in days},
        )  # fmt: skip

    # --- medical leave (office practice): a "<base> M" line with N days, Sundays skipped ---

    def _sheets_with_input(self, block: int) -> list[str]:
        """Day sheets where this block has any input (read straight from the workbook)."""
        t = self.template
        r = t.block_row(block)
        cols = t.cols
        used = []
        for sheet in self.workbook.day_sheet_names():
            values = self.workbook.read_range(sheet, f"{cols.time_in}{r}:{cols.remarks}{r + 4}")
            if any(not is_blank(v) for row in values for v in row):
                used.append(sheet)
        return used

    def _medical_setup(self, req: MedicalRequest, master: MasterData):
        """Base worker, medical name, its Labour Detail row (existing or the first empty slot),
        the cells to write for a new row, and problems that stop everything."""
        t = self.template
        problems: list[str] = []
        base = next((w for w in master.workers if w.calling_name == req.base), None)
        name = medical_name(req.base)
        if base is None:
            problems.append(f"{req.base} is not in Labour Detail.")
        if name is None:
            problems.append(f"{req.base} is not a base calling name (no role suffix allowed).")
        existing = next((w for w in master.workers if w.calling_name == name), None)
        cells: dict[str, CellValue] = {}
        if existing is not None:
            row = existing.row
        else:
            used = {w.row for w in master.workers}
            free = [r for r in range(t.master_rows[0], t.master_rows[1] + 1) if r not in used]
            row = free[0] if free else None
            if row is None:
                problems.append("Labour Detail has no empty worker row left.")
            elif base is not None and name is not None:
                c = t.master_cols
                values = {c.calling_name: name, c.name: base.name, c.trade_group: base.trade_group,
                          c.id: base.id_no, c.daily_rate: base.daily_rate, c.bp: base.bp,
                          c.employee_code: base.employee_code, c.epf: base.epf}  # fmt: skip
                cells = {f"{col}{row}": v for col, v in values.items()
                         if v is not None and not is_excel_error(v)}  # fmt: skip
        return base, name, existing, row, cells, problems

    def medical_preview(self, req: MedicalRequest, fresh: bool = False) -> MedicalPlan:
        t = self.template
        master = self.master(fresh)
        base, name, existing, row, cells, problems = self._medical_setup(req, master)
        plan = MedicalPlan(base=req.base, name=name, row=row, new_row=existing is None,
                           new_row_cells=sorted(cells), problems=problems)  # fmt: skip
        if req.start not in self.workbook.day_sheet_names():
            plan.problems.append(f"No day sheet {req.start!r}.")
        if plan.problems or row is None or name is None:
            return plan
        start = intended_date(req.start, self.config.month_start)
        if start is None:  # e.g. sheet 31 in a 30-day month
            plan.problems.append(f"Sheet {req.start} is not a day of {self.config.month}.")
            return plan
        dates = medical_dates(start, req.days, self.config.month_start, self.config.holidays,
                              req.skip_holidays)  # fmt: skip
        plan.later = dates.later
        plan.skipped = [f"{d:%a %d %b}: {why}" for d, why in dates.skipped]
        if existing is None:
            plan.notes.append(f"{name} will be added to Labour Detail row {row} (copied from "
                              f"{req.base}: {', '.join(sorted(cells))}).")  # fmt: skip
        elif employee_code_status(existing.employee_code) != EmployeeCodeStatus.VALID:
            plan.notes.append(f"{name} has no valid employee code (Labour Detail row {row}); "
                              "fix it on the Codes & registration page.")  # fmt: skip
        if (
            base is not None
            and employee_code_status(base.employee_code) != EmployeeCodeStatus.VALID
        ):
            plan.notes.append(f"{req.base} has no valid employee code either.")
        if dates.later:
            later = ", ".join(f"{d:%d %b}" for d in dates.later)
            plan.notes.append(f"{len(dates.later)} day(s) fall in the next month: enter them in "
                              f"next month's workbook ({later}).")  # fmt: skip
        plan.entries = [self._medical_entry(req, d.sheet, name) for d in dates.days]
        if not plan.entries:
            return plan
        # Plan against the sheets as they will be: with the new row, the block shows the name.
        master_after = master.model_copy(deep=True)
        if existing is None:
            master_after.workers.append(Worker(row=row, calling_name=name, name=base.name,
                                               trade_group=base.trade_group, id_no=base.id_no,
                                               employee_code=base.employee_code))  # fmt: skip
            master_after.workers.sort(key=lambda w: w.row)
        block = t.block_for_master_row(row)
        days = {}
        for sheet in {e.sheet for e in plan.entries}:
            day = self.day(sheet, fresh).model_copy(deep=True)
            if existing is None:
                while len(day.block_names) <= block:
                    day.block_names.append(None)
                day.block_names[block] = name
            days[sheet] = day
        plan.plans = self._plan_on(plan.entries, master_after, days)
        for p in plan.plans:
            if p.preview is not None and p.preview.ot is not None:
                day_type = cell_text(days[p.input.sheet].header.day_type)
                p.issues.append(make_issue("W09", f"Excel books {fmt_hours(p.preview.ot)} h OT on "
                                           f"this medical day ({day_type}).",
                                           sheet=p.input.sheet, calling_name=name))  # fmt: skip
        return plan

    def _medical_entry(self, req: MedicalRequest, sheet: str, name: str) -> EntryInput:
        effective = effective_hours(req.time_in, req.time_out)
        return EntryInput(sheet=sheet, calling_name=name, time_in=req.time_in,
                          time_out=req.time_out, remark=req.remark,
                          activities=[ActivityInput(code=req.activity, hours=effective)],
                          acknowledged=req.acknowledged.get(sheet, []))  # fmt: skip

    def medical_leave(self, req: MedicalRequest, user: str) -> MedicalResult:
        """Add the medical line to Labour Detail if needed, then write the days as one batch."""
        if not user.strip():
            raise ValueError("a user name is required for writes")
        plan = self.medical_preview(req, fresh=True)
        if plan.problems or not plan.plans or not all(p.ok for p in plan.plans):
            return MedicalResult(status="rejected", plan=plan)
        row_batch = None
        if plan.new_row:
            row_batch = self._add_worker(req, user)
            if row_batch.status != "written":
                error = row_batch.error or "; ".join(row_batch.problems)
                return MedicalResult(status="failed", plan=plan, row=row_batch, error=error)
        result = self.commit(plan.entries, user)
        status = "written" if result.status == "written" else "failed"
        return MedicalResult(status=status, plan=plan, row=row_batch, entries=result,
                             error=result.error)  # fmt: skip

    def _add_worker(self, req: MedicalRequest, user: str) -> CodeWriteResult:
        """Write the medical line into the first empty Labour Detail row (one audited batch)."""
        t, wb = self.template, self.workbook
        _, name, existing, row, cells, problems = self._medical_setup(req, self.master(fresh=True))
        if problems or existing is not None or row is None:
            return CodeWriteResult(status="rejected", problems=problems or ["Row exists already."])
        current = wb.read_range(t.master_sheet, f"A{row}:{t.master_cols.epf}{row}")[0]
        if any(not is_blank(v) for v in current):
            return CodeWriteResult(status="rejected",
                                   problems=[f"Labour Detail row {row} is not empty."])  # fmt: skip
        changes = [Change(sheet=t.master_sheet, cell=cell, calling_name=name, old=None, new=value)
                   for cell, value in cells.items()]  # fmt: skip
        writes = [RangeWrite(sheet=c.sheet, address=c.cell, values=[[c.new]]) for c in changes]
        if bad := unwritable_cells(writes, t, allow_worker_rows={row}):
            raise RuntimeError(f"refusing to write outside Labour Detail row {row}: {bad}")
        try:
            self.backups.ensure(wb.name, wb.save_copy)
        except (OSError, WorkbookError) as exc:
            return CodeWriteResult(status="failed", error=f"Backup failed, nothing written: {exc}")
        batch_id = self.audit.start("write", user, wb.name, changes)
        self._master = None
        self._days.clear()  # every day sheet shows the new block
        written = {c.cell: (c.old, c.new) for c in changes}
        try:
            wb.write_ranges(writes)
        except WorkbookError as exc:
            self.unsaved = True
            self.audit.finish(batch_id, "failed", str(exc))
            return CodeWriteResult(status="failed", batch_id=batch_id, written=written,
                                   error=str(exc))  # fmt: skip
        self.unsaved = True
        self.audit.finish(batch_id, "done", "new worker")
        return CodeWriteResult(status="written", batch_id=batch_id, written=written)

    # --- time cards: print one card per calling name (app/timecards.py) ---

    def timecard_sheets(self) -> list[TimeCardSheet]:
        """The workbook's time card sheets and the cell their calling name goes in."""
        if self.mode == "demo":  # practice: nothing is printed, the run is only shown
            return [TimeCardSheet(sheet=n, cell="E8", practice=True)
                    for n in ("Time Card (Internal)", "Time Card (External)")]  # fmt: skip
        wb = self.workbook
        out = []
        for name in time_card_sheets(wb.all_sheet_names()):
            try:
                cell, current = wb.calling_name_cell(name)
            except WorkbookError as exc:  # one sheet Excel won't read must not hide the others
                out.append(
                    TimeCardSheet(
                        sheet=name,
                        cell=None,
                        note=f"Could not look at this sheet: {exc} Type the cell yourself.",
                    )
                )
                continue
            note = None if cell else 'No "Calling Name" label found: type the cell yourself.'
            out.append(TimeCardSheet(sheet=name, cell=cell, current=current, note=note))
        return out

    def _check_card_target(self, sheet: str, cell: str) -> None:
        # Only a time card sheet's single input cell: never a day sheet or Labour Detail.
        if "time card" not in sheet.casefold():
            raise ValueError(f"{sheet!r} is not a time card sheet.")
        if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,4}", cell):
            raise ValueError(f"{cell!r} is not a single cell like E8.")

    def print_timecard(self, sheet: str, cell: str, calling_name: str, copies: int = 1,
                       copy: bool = False, epf: bool | None = None) -> bool:  # fmt: skip
        """One card. ``copy``: the tool's copy is printed (app/cardcopy.py), with the EPF number
        from Labour Detail when ``epf`` (None: on the External card only). Returns False when the
        EPF number was wanted and Labour Detail has none for this worker."""
        self._check_card_target(sheet, cell)
        if calling_name not in {w.calling_name for w in self.master().workers}:
            raise KeyError(f"{calling_name} is not in Labour Detail.")
        if not copy:
            self.workbook.print_card(sheet, cell, calling_name, copies)
            return True
        card, found = self._fill_copy(sheet, cell, calling_name, epf)
        self.workbook.card_copy_print(card, copies)
        return found

    # --- the tool's copy of a card, with the EPF number (app/cardcopy.py) ---

    def epf_of(self, calling_name: str) -> str:
        """The worker's EPF number from Labour Detail as printed ("1234", not 1234.0); "" if none."""
        w = next((x for x in self.master().workers if x.calling_name == calling_name), None)
        v = w.epf if w else None
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return "" if v is None else str(v).strip()

    def _fill_copy(self, sheet: str, cell: str, calling_name: str, epf: bool | None):
        from app.timecards import wants_epf

        want = wants_epf(sheet) if epf is None else epf
        card = self._card_copies.get(sheet)
        if card is not None and card.epf_on != want:  # the EPF row printed or not: made again
            self.close_card_copies(sheet)
            card = None
        if card is None:
            card = self._card_copies[sheet] = self.workbook.card_copy_open(sheet, self._card_pages.get(sheet), want)
        value = self.epf_of(calling_name) if want and card.epf_cell else None
        self.workbook.card_copy_fill(card, cell, calling_name, value)
        if not card.measured:  # once a card: measured on paper and put in the middle of the page
            card.measured = True
            page = self._card_pages.get(sheet)
            card.ink = self.workbook.card_copy_centre(card, getattr(page, "shift_up_mm", 0.0) if page else 0.0)
            if card.ink is not None:
                log.info("time card %s: in the middle of the page (%s)", sheet, card.ink.mm())
        self.last_epf = {"wanted": want, "cell": card.epf_cell, "value": value,
                         "ink": card.ink.mm() if card.ink is not None else None}  # fmt: skip
        return card, not want or bool(value)

    def card_page(self, sheet: str, saved=None):
        """The tool's page setup for its copy of this card: the one saved in the tool (``saved``),
        else Excel's card's with the tool's defaults: A4, the card fitted on one page, black and
        white. Used for the copies made from now on (an open copy of the card is remade)."""
        from app.printsetup import TOOL_DEFAULTS

        self._check_card_target(sheet, "A1")
        page = saved or self.workbook.page_setup(sheet).model_copy(update=TOOL_DEFAULTS)
        if self._card_pages.get(sheet) != page:
            self._card_pages[sheet] = page
            self.close_card_copies(sheet)
        return page

    def card_copy_info(self, sheet: str) -> dict:
        """Where the EPF number goes on the tool's copy of this card (None: no "EPF No." label)."""
        from app.timecards import wants_epf

        card = self._card_copies.get(sheet)
        if card is None:
            card = self._card_copies[sheet] = self.workbook.card_copy_open(sheet, self._card_pages.get(sheet),
                                                                           wants_epf(sheet))  # fmt: skip
        return {"epf_cell": card.epf_cell, "epf_default": wants_epf(sheet)}

    def close_card_copies(self, sheet: str | None = None) -> None:
        """Close the tool's copies (all, or this sheet's) without saving."""
        for name in [s for s in self._card_copies if sheet is None or s == sheet]:
            card = self._card_copies.pop(name)
            if self._workbook is not None:
                try:
                    self._workbook.card_copy_close(card)
                except Exception:  # Excel closed it already
                    pass

    # --- the printer and the card's page setup, and the preview (app/printsetup.py) ---

    def print_setup(self, sheet: str, page=None):
        """The printers and the page setup: Excel's card's, or ``page`` (the tool's copy's)."""
        from app.printsetup import PrintSetupView

        self._check_card_target(sheet, "A1")
        printers, current = self.workbook.printers()
        return PrintSetupView(printers=printers, printer=current, page=page or self.workbook.page_setup(sheet),
                              practice=self.mode == "demo")  # fmt: skip

    def set_print_setup(self, sheet: str, page):
        """The time card sheet's page setup (saved in the workbook, as Excel's Page Layout)."""
        self._check_card_target(sheet, "A1")
        self.workbook.set_page_setup(sheet, page)
        self.close_card_copies(sheet)  # the next copy takes the new setup
        return self.print_setup(sheet)

    def timecard_preview(self, sheet: str, cell: str, calling_name: str, copy: bool = False,
                         epf: bool | None = None) -> bytes:  # fmt: skip
        """The card as it will print for this worker, as a PDF; the calling name cell is put back."""
        import tempfile

        from app.cardcopy import remove_folder

        self._check_card_target(sheet, cell)
        if calling_name not in {w.calling_name for w in self.master().workers}:
            raise KeyError(f"{calling_name} is not in Labour Detail.")
        original = self.timecard_cell(sheet, cell)
        # the PDF lives only until it is read: its folder is removed after (tried again while Excel
        # still holds the file), so no card is kept on the PC
        tmp = Path(tempfile.mkdtemp(prefix="card-"))
        try:
            path = tmp / "card.pdf"
            self.last_epf = None
            if copy:
                card, _ = self._fill_copy(sheet, cell, calling_name, epf)
                self.workbook.card_copy_pdf(card, path)
            else:
                self.workbook.card_pdf(sheet, cell, calling_name, path)
            if not path.exists():
                raise WorkbookError("Excel did not make the preview.")
            return path.read_bytes()
        finally:
            remove_folder(tmp)
            self.restore_timecard_cell(sheet, cell, original)

    def use_printer(self, name: str) -> str | None:
        """Print to this printer (one installed on this PC); returns the one before, to put back."""
        printers, current = self.workbook.printers()
        if name == current:
            return None
        if name not in printers:
            raise ValueError(f"{name} is not a printer on this PC.")
        return self.workbook.use_printer(name)

    def restore_printer(self, before: str | None) -> None:
        if before:
            self.workbook.restore_printer(before)

    def timecard_cell(self, sheet: str, cell: str) -> CellValue:
        self._check_card_target(sheet, cell)
        if self.mode == "demo":
            return None
        return self.workbook.read_range(sheet, f"{cell}:{cell}")[0][0]

    def restore_timecard_cell(self, sheet: str, cell: str, value: CellValue) -> None:
        self._check_card_target(sheet, cell)
        if self.mode != "demo":
            self.workbook.set_cell(sheet, cell, value)

    # --- save / history ---

    def save(self) -> None:
        self.workbook.save()
        self.unsaved = False
        self.saved_at = dt.datetime.now().astimezone()
        self.save_note = None
        # save tracking: the newest push of this workbook (any copy of it) is now in this file
        from app.recovery import family

        try:
            path = getattr(self.workbook, "full_path", None)
            fam = family(self.workbook.name)
            last = max((b[0] for b in self.audit.done_batches() if family(b[3]) == fam), default=None)
            self.audit.record_save(self.workbook.name, str(path) if path else None, last)
        except Exception as exc:  # never fail a save over its bookkeeping
            log.warning("save tracking: %s", exc)

    def excel_has_changes(self) -> bool:
        """Excel itself holds changes not saved yet (typed in Excel, or the tool's): its Saved
        flag. False where that cannot be asked (practice copies)."""
        ask = getattr(self.workbook, "has_unsaved_changes", None)
        return bool(ask()) if ask else False

    def recent_batches(self, limit: int = 20) -> list[Batch]:
        return self.audit.recent(limit, workbook=self.workbook.name)


def entry_as_input(e: Entry, overwrite: bool = False) -> EntryInput:
    """A day-sheet entry as the form would have it (numbers as numbers, codes as text)."""
    text = lambda v: cell_text(v).strip() or None  # noqa: E731
    return EntryInput(
        sheet=e.sheet, calling_name=str(e.calling_name), time_in=as_number(e.time_in),
        time_out=as_number(e.time_out), additional=as_number(e.additional),
        remark=text(e.remark), overwrite=overwrite,
        activities=[ActivityInput(code=text(a.code), hours=as_number(a.hours))
                    for a in e.activities if not (is_blank(a.code) and is_blank(a.hours))],
    )  # fmt: skip


_RECOVERED = re.compile(r"\((auto ?recovered|recovered|autosaved)\)|\[repaired\]|version \d+\.xls", re.I)


def is_recovered_copy(name: str) -> bool:
    """Excel's copy after a crash ("Supply(AutoRecovered).xlsb", "… [Repaired]"), not the file
    people keep working on: saving it does not change their workbook."""
    return bool(_RECOVERED.search(name or ""))


def clean_name(name: str) -> str:
    """A supervisor's name as typed: spaces tidied (the spelling and case are the user's)."""
    return re.sub(r"\s+", " ", name).strip()[:80]


def _range_changes(write: RangeWrite, old: dict[str, CellValue]) -> bool:
    return any(not same_value(old.get(cell), value) for cell, value in write.cells())
