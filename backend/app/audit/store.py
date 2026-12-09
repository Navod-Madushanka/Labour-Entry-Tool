"""SQLite audit log: one row per batch, one row per changed cell with its old and new value.

A batch is recorded as ``pending`` *before* Excel is touched, so the old values survive a crash or
a write that fails half way; undo works from these rows. It stores calling names, cells and
values, never names or ID numbers (PLAN.md §10).

``sheet_owners``: whose manpower sheet (which supervisor's paper) each pushed entry came from, with
the entry as pushed. An entry belongs to the supervisor of its latest push that is not undone, so
undoing a push gives the entry back to the supervisor before it.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.domain.models import CellValue

BatchKind = Literal["write", "undo"]
BatchStatus = Literal["pending", "done", "failed"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    user       TEXT NOT NULL,
    workbook   TEXT NOT NULL,
    kind       TEXT NOT NULL,
    status     TEXT NOT NULL,
    undo_of    INTEGER REFERENCES batches(id),
    undone_by  INTEGER REFERENCES batches(id),
    note       TEXT
);
CREATE TABLE IF NOT EXISTS changes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id     INTEGER NOT NULL REFERENCES batches(id),
    sheet        TEXT NOT NULL,
    cell         TEXT NOT NULL,
    calling_name TEXT,
    old          TEXT,
    new          TEXT
);
CREATE INDEX IF NOT EXISTS changes_batch ON changes(batch_id);
CREATE TABLE IF NOT EXISTS sheet_owners (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id     INTEGER REFERENCES batches(id),  -- NULL: pushed, but Excel had it already
    created_at   TEXT NOT NULL,
    user         TEXT NOT NULL,
    workbook     TEXT NOT NULL,
    sheet        TEXT NOT NULL,
    calling_name TEXT NOT NULL,
    supervisor   TEXT NOT NULL,
    entry        TEXT NOT NULL  -- the entry as pushed (JSON)
);
CREATE INDEX IF NOT EXISTS sheet_owners_book ON sheet_owners(workbook, sheet);
CREATE TABLE IF NOT EXISTS sheet_reviews (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    user        TEXT NOT NULL,
    workbook    TEXT NOT NULL,
    sheet       TEXT NOT NULL,
    supervisor  TEXT NOT NULL,
    status      TEXT NOT NULL,  -- ok: matches the paper; problem: see note; cleared: taken back
    note        TEXT,
    fingerprint TEXT NOT NULL   -- what the sheet looked like when reviewed (changed since?)
);
CREATE INDEX IF NOT EXISTS sheet_reviews_book ON sheet_reviews(workbook);
CREATE TABLE IF NOT EXISTS lost_time (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TEXT NOT NULL,
    user        TEXT NOT NULL,
    workbook    TEXT NOT NULL,
    sheet       TEXT NOT NULL,
    supervisor  TEXT,           -- NULL: a tag for the whole day; else that supervisor's sheet
    causes      TEXT NOT NULL,  -- JSON list of cause ids (app/domain/losttime.py); [] clears
    note        TEXT
);
CREATE INDEX IF NOT EXISTS lost_time_book ON lost_time(workbook);
-- Saves of a workbook to its file, with the last batch in it at that moment: tells, when a file
-- is opened again, which pushes it does not hold (a crash, Excel's recovered copy, a wrong file).
CREATE TABLE IF NOT EXISTS saves (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    workbook   TEXT NOT NULL,
    path       TEXT,           -- the file it was saved to
    last_batch INTEGER         -- the newest batch of the workbook (any copy of it) at that save
);
CREATE INDEX IF NOT EXISTS saves_path ON saves(path, id);
-- The log is kept for every month and workbook, so it only grows: each lookup the tool makes
-- (this workbook's batches, the supervisors list, owners by batch, an undo's batch) has an index.
CREATE INDEX IF NOT EXISTS batches_book ON batches(workbook, id);
CREATE INDEX IF NOT EXISTS batches_undo_of ON batches(undo_of);
CREATE INDEX IF NOT EXISTS sheet_owners_supervisor ON sheet_owners(supervisor, id, created_at);
CREATE INDEX IF NOT EXISTS sheet_owners_batch ON sheet_owners(batch_id);
"""

# WAL: a push writes the log without rewriting a journal file and waiting on the disk twice (slow
# office hard disks); NORMAL sync is safe with WAL (a power cut loses at most the last push's log
# lines, never corrupts the file). A small page cache and temp tables in memory.
PRAGMAS = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA temp_store=MEMORY",
    "PRAGMA cache_size=-8000",  # 8 MB
    "PRAGMA busy_timeout=5000",
)


def tune(db: sqlite3.Connection) -> None:
    """The PRAGMAS above, each skipped where the file system refuses it (WAL on a network drive:
    the default journal works)."""
    for pragma in PRAGMAS:
        try:
            db.execute(pragma)
        except sqlite3.DatabaseError:
            pass


def optimize(db: sqlite3.Connection, first: bool = False) -> None:
    """Fresh query-planner statistics (cheap: only tables that need them)."""
    try:
        db.execute("PRAGMA optimize=0x10002" if first else "PRAGMA optimize")
    except sqlite3.DatabaseError:
        pass


class Change(BaseModel):
    sheet: str
    cell: str
    calling_name: str | None = None
    old: CellValue = None
    new: CellValue = None


def _cleared(entry: dict) -> bool:
    """An entry pushed as a clear (nothing left in the worker's block)."""
    return (
        entry.get("time_in") is None
        and entry.get("time_out") is None
        and entry.get("additional") is None
        and not str(entry.get("remark") or "").strip()
        and all(a.get("code") in (None, "") and a.get("hours") is None for a in entry.get("activities") or [])
    )


class Owned(BaseModel):
    """One worker's entry on a day sheet, and whose manpower sheet it came from."""

    id: int
    sheet: str
    calling_name: str
    supervisor: str
    created_at: dt.datetime
    user: str
    batch_id: int | None = None
    entry: dict  # as pushed (EntryInput)


class Lost(BaseModel):
    """Why a supervisor's sheet has unallocated hours (supervisor set), or what disrupted the
    whole day (supervisor None): the latest answer wins."""

    sheet: str
    supervisor: str | None = None
    causes: list[str]
    note: str | None = None
    user: str
    created_at: dt.datetime


class Review(BaseModel):
    """The latest review of a supervisor's sheet: checked against the paper."""

    id: int
    sheet: str
    supervisor: str
    status: Literal["ok", "problem", "cleared"]
    note: str | None = None
    user: str
    created_at: dt.datetime
    fingerprint: str
    history: int = 1  # reviews of this sheet so far


class Batch(BaseModel):
    id: int
    created_at: dt.datetime
    user: str
    workbook: str
    kind: BatchKind
    status: BatchStatus
    undo_of: int | None = None
    undone_by: int | None = None
    note: str | None = None
    cells: int = 0
    calling_names: list[str] = []
    sheets: list[str] = []


class AuditStore:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = Path(path) if str(path) != ":memory:" else None
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        tune(self._db)
        with self._db:
            self._db.executescript(SCHEMA)
        optimize(self._db, first=True)

    def close(self) -> None:
        optimize(self._db)
        self._db.close()

    def start(
        self,
        kind: BatchKind,
        user: str,
        workbook: str,
        changes: list[Change],
        undo_of: int | None = None,
    ) -> int:
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT INTO batches (created_at, user, workbook, kind, status, undo_of)"
                " VALUES (?, ?, ?, ?, 'pending', ?)",
                (now, user, workbook, kind, undo_of),
            )
            batch_id = cur.lastrowid
            self._db.executemany(
                "INSERT INTO changes (batch_id, sheet, cell, calling_name, old, new)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                [(batch_id, c.sheet, c.cell, c.calling_name, json.dumps(c.old), json.dumps(c.new))
                 for c in changes],
            )  # fmt: skip
        return batch_id

    def finish(self, batch_id: int, status: BatchStatus, note: str | None = None) -> None:
        with self._lock, self._db:
            self._db.execute(
                "UPDATE batches SET status = ?, note = ? WHERE id = ?", (status, note, batch_id)
            )
            if status == "done":
                self._db.execute(
                    "UPDATE batches SET undone_by = ? WHERE id ="
                    " (SELECT undo_of FROM batches WHERE id = ?)",
                    (batch_id, batch_id),
                )

    # --- whose manpower sheet ---

    def own(self, batch_id: int | None, user: str, workbook: str, supervisor: str,
            entries: list[tuple[str, str, dict]]) -> None:  # fmt: skip
        """``entries``: (sheet, calling name, entry as pushed) of one push."""
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.executemany(
                "INSERT INTO sheet_owners (batch_id, created_at, user, workbook, sheet,"
                " calling_name, supervisor, entry) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(batch_id, now, user, workbook, sheet, name, supervisor, json.dumps(entry))
                 for sheet, name, entry in entries],
            )  # fmt: skip

    def owners(self, workbook: str) -> list[Owned]:
        """Each entry of the workbook with its supervisor: the latest push not undone."""
        with self._lock:
            rows = self._db.execute(
                "SELECT o.* FROM sheet_owners o LEFT JOIN batches b ON b.id = o.batch_id"
                " WHERE o.workbook = ? AND (o.batch_id IS NULL OR"
                " (b.status = 'done' AND b.undone_by IS NULL)) ORDER BY o.created_at, o.id",
                (workbook,),
            ).fetchall()
        latest: dict[tuple[str, str], Owned] = {}
        for r in rows:
            latest[(r["sheet"], r["calling_name"])] = Owned(
                id=r["id"], sheet=r["sheet"], calling_name=r["calling_name"],
                supervisor=r["supervisor"], created_at=r["created_at"], user=r["user"],
                batch_id=r["batch_id"], entry=json.loads(r["entry"]),
            )  # fmt: skip
        # a worker cleared from the day (moved to another day, or removed) is off that sheet
        return [o for o in latest.values() if not _cleared(o.entry)]

    def reassign(self, workbook: str, ids: list[int], supervisor: str) -> int:
        """A wrong supervisor chosen at push: give these entries (owner rows) to another one."""
        with self._lock, self._db:
            cur = self._db.executemany(
                "UPDATE sheet_owners SET supervisor = ? WHERE id = ? AND workbook = ?",
                [(supervisor, i, workbook) for i in ids],
            )
        return cur.rowcount

    def rename_supervisor(self, old: str, new: str) -> int:
        with self._lock, self._db:
            cur = self._db.execute(
                "UPDATE sheet_owners SET supervisor = ? WHERE supervisor = ?", (new, old)
            )
            self._db.execute(
                "UPDATE sheet_reviews SET supervisor = ? WHERE supervisor = ?", (new, old)
            )
        return cur.rowcount

    def review(self, user: str, workbook: str, sheet: str, supervisor: str, status: str,
               note: str | None, fingerprint: str) -> None:  # fmt: skip
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO sheet_reviews (created_at, user, workbook, sheet, supervisor, status,"
                " note, fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (now, user, workbook, sheet, supervisor, status, note, fingerprint),
            )

    def reviews(self, workbook: str) -> list[Review]:
        """The latest review of each (sheet, supervisor) of the workbook."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM sheet_reviews WHERE workbook = ? ORDER BY created_at, id", (workbook,)
            ).fetchall()
        latest: dict[tuple[str, str], Review] = {}
        for r in rows:
            key = (r["sheet"], r["supervisor"])
            before = latest[key].history if key in latest else 0
            latest[key] = Review(
                id=r["id"], sheet=r["sheet"], supervisor=r["supervisor"], status=r["status"],
                note=r["note"], user=r["user"], created_at=r["created_at"],
                fingerprint=r["fingerprint"], history=before + 1,
            )  # fmt: skip
        return list(latest.values())

    def set_lost(self, user: str, workbook: str, sheet: str, supervisor: str | None,
                 causes: list[str], note: str | None) -> None:  # fmt: skip
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO lost_time (created_at, user, workbook, sheet, supervisor, causes,"
                " note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (now, user, workbook, sheet, supervisor, json.dumps(causes), note),
            )

    def lost(self, workbook: str) -> list[Lost]:
        """The latest reason of each supervisor sheet and tag of each day (cleared: left out)."""
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM lost_time WHERE workbook = ? ORDER BY created_at, id", (workbook,)
            ).fetchall()
        latest: dict[tuple[str, str | None], Lost] = {}
        for r in rows:
            latest[(r["sheet"], r["supervisor"])] = Lost(
                sheet=r["sheet"], supervisor=r["supervisor"], causes=json.loads(r["causes"]),
                note=r["note"], user=r["user"], created_at=r["created_at"],
            )  # fmt: skip
        return [x for x in latest.values() if x.causes or x.note]

    def supervisors(self) -> list[tuple[str, str]]:
        """(name, last used) of every supervisor in the log, most recent first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT supervisor, MAX(created_at) AS last, MAX(id) AS n FROM sheet_owners"
                " GROUP BY supervisor ORDER BY last DESC, n DESC"
            ).fetchall()
        return [(r["supervisor"], r["last"]) for r in rows]

    # --- saves (recovery) ---

    def record_save(self, workbook: str, path: str | None, last_batch: int | None) -> None:
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO saves (created_at, workbook, path, last_batch) VALUES (?, ?, ?, ?)",
                (now, workbook, path, last_batch),
            )

    def last_save(self, path: str) -> tuple[str, int | None] | None:
        """(when, newest batch in it) of the latest save to this file, None if never saved here."""
        with self._lock:
            r = self._db.execute(
                "SELECT created_at, last_batch FROM saves WHERE path = ?"
                " ORDER BY created_at DESC, id DESC LIMIT 1",
                (path,),
            ).fetchone()
        return (r["created_at"], r["last_batch"]) if r else None

    def batch_time(self, batch_id: int) -> str | None:
        """When a batch was written, as stored (ISO text)."""
        with self._lock:
            r = self._db.execute("SELECT created_at FROM batches WHERE id = ?", (batch_id,)).fetchone()
        return r["created_at"] if r else None

    def done_batches(self) -> list[tuple[int, str, str, str, str]]:
        """(id, created_at, user, workbook, kind) of every batch written to Excel, oldest first."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, created_at, user, workbook, kind FROM batches WHERE status = 'done'"
                " ORDER BY created_at, id"
            ).fetchall()
        return [(r["id"], r["created_at"], r["user"], r["workbook"], r["kind"]) for r in rows]

    def batch(self, batch_id: int) -> Batch | None:
        rows = self._batches("WHERE b.id = ?", "", (batch_id,))
        return rows[0] if rows else None

    def recent(self, limit: int = 20, workbook: str | None = None) -> list[Batch]:
        """The latest batches, of one workbook when given (the log is shared by all of them)."""
        if workbook is None:
            return self._batches("", "ORDER BY b.created_at DESC, b.id DESC LIMIT ?", (limit,))
        where, tail = "WHERE b.workbook = ?", "ORDER BY b.created_at DESC, b.id DESC LIMIT ?"
        return self._batches(where, tail, (workbook, limit))

    def changes(self, batch_id: int) -> list[Change]:
        with self._lock:
            rows = self._db.execute(
                "SELECT sheet, cell, calling_name, old, new FROM changes WHERE batch_id = ?"
                " ORDER BY id",
                (batch_id,),
            ).fetchall()
        return [
            Change(sheet=r["sheet"], cell=r["cell"], calling_name=r["calling_name"],
                   old=json.loads(r["old"]), new=json.loads(r["new"]))
            for r in rows
        ]  # fmt: skip

    def _batches(self, where: str, tail: str, params: tuple) -> list[Batch]:
        with self._lock:
            rows = self._db.execute(
                "SELECT b.*, COUNT(c.id) AS cells,"
                " GROUP_CONCAT(DISTINCT c.calling_name) AS names,"
                " GROUP_CONCAT(DISTINCT c.sheet) AS sheets"
                f" FROM batches b LEFT JOIN changes c ON c.batch_id = b.id {where}"
                f" GROUP BY b.id {tail}",
                params,
            ).fetchall()
        return [
            Batch(
                id=r["id"], created_at=r["created_at"], user=r["user"], workbook=r["workbook"],
                kind=r["kind"], status=r["status"], undo_of=r["undo_of"],
                undone_by=r["undone_by"], note=r["note"], cells=r["cells"],
                calling_names=sorted(filter(None, (r["names"] or "").split(","))),
                sheets=sorted(filter(None, (r["sheets"] or "").split(",")), key=_sheet_key),
            )
            for r in rows
        ]  # fmt: skip


def _sheet_key(sheet: str) -> tuple[int, str]:
    return (int(sheet), "") if sheet.isdigit() else (10**6, sheet)
