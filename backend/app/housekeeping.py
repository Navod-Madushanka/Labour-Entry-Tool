"""Housekeeping: what the tool keeps on disk, and the old part of it cleaned up by itself.

Everything the tool writes lives in its data folder (``Labour Entry Tool`` in the user's folder),
except the daily site report (a folder the user chose) and temporary copies (Windows' temp
folder, swept at start). Much of it is named after the workbook, and the workbook's name changes
every month ("… November 2026 …", "… December 2026 …", an "(AutoRecovered)" copy), so a limit
"per workbook" never touched last month's files: they piled up. The rules here are by age:

- backups (a whole copy before the first push of a session): the newest KEEP_BACKUPS of each
  workbook; older than BACKUP_DAYS gone, but the newest of each workbook is kept to LAST_DAYS;
- snapshots (whole copies every few minutes, app/snapshots.py): a workbook not changed for
  SNAP_QUIET_DAYS keeps only its newest copy; its folder goes after SNAP_GONE_DAYS;
- the change log (audit.sqlite): the cell-by-cell part of pushes older than LOG_CELL_DAYS is
  removed (the push itself, supervisors, checks and lost time stay); then the file is compacted;
- suggestion logs older than LOG_MONTHS months; dated site reports older than REPORT_DAYS
  (only files named like the tool's, in the report folder).

Run when the tool starts (in the background, after a short wait) and once a day while it runs,
and from "Clean up now". Nothing here touches a workbook the user works in.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import logging
import re
import shutil
import sqlite3
import time
from pathlib import Path

from pydantic import BaseModel, Field

from app.config import data_dir

log = logging.getLogger("labour.housekeeping")

KEY = "housekeeping"  # in the settings file: {"last": iso time, "vacuum": iso time, "freed_mb": n}
KEEP_BACKUPS = 5  # newest backups of each workbook, whatever their age
BACKUP_DAYS = 60  # older backups go (but the newest of each workbook stays to LAST_DAYS)
LAST_DAYS = 180
SNAP_QUIET_DAYS = 7  # a workbook not changed for this long keeps only its newest snapshot
SNAP_GONE_DAYS = 60  # and its snapshot folder goes after this
LOG_CELL_DAYS = 180  # the cell-by-cell change log of older pushes is removed
VACUUM_DAYS = 30  # the change log file is compacted at most this often
LOG_MONTHS = 6  # suggestion logs (one file a month)
REPORT_DAYS = 90  # dated daily site reports
EVERY = 24 * 3600.0  # seconds between runs while the tool runs
REPORT_NAME = re.compile(r"^Labour report .* \d{4}-\d{2}-\d{2}\.html$")


class Part(BaseModel):
    key: str
    label: str
    mb: float = 0.0
    files: int = 0


class Usage(BaseModel):
    folder: str
    parts: list[Part] = Field(default_factory=list)
    total_mb: float = 0.0
    free_gb: float | None = None
    last: str | None = None  # last clean-up
    last_freed_mb: float | None = None
    rules: list[str] = Field(default_factory=list)


class Cleaned(BaseModel):
    removed: int = 0  # files and folders
    freed_mb: float = 0.0
    log_cells: int = 0  # cell-by-cell change lines removed
    notes: list[str] = Field(default_factory=list)


RULES = [
    f"Backups: the newest {KEEP_BACKUPS} of each workbook; older than {BACKUP_DAYS} days removed "
    f"(the newest of each workbook kept {LAST_DAYS} days).",
    f"Whole copies (snapshots): a workbook not changed for {SNAP_QUIET_DAYS} days keeps only its "
    f"newest copy; removed after {SNAP_GONE_DAYS} days.",
    f"Change log: the cell-by-cell part of pushes older than {LOG_CELL_DAYS} days is removed (they "
    "can no longer be undone); pushes, supervisors, checks and lost time are kept.",
    f"Suggestion logs older than {LOG_MONTHS} months; dated site reports older than "
    f"{REPORT_DAYS} days.",
]


def _size(p: Path) -> tuple[int, int]:
    """(bytes, files) of a file or a folder."""
    if p.is_file():
        return p.stat().st_size, 1
    total = files = 0
    for f in p.rglob("*"):
        with contextlib.suppress(OSError):
            if f.is_file():
                total += f.stat().st_size
                files += 1
    return total, files


def _remove(p: Path, out: Cleaned) -> None:
    try:
        size, _ = _size(p)
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()
    except OSError as exc:  # in use (open in Excel), or read-only: left for next time
        out.notes.append(f"Kept {p.name}: {exc.strerror or exc}")
        return
    out.removed += 1
    out.freed_mb += size / 2**20


def _age_days(p: Path, now: float) -> float:
    return (now - p.stat().st_mtime) / 86400


def _workbook_of(name: str) -> str:
    """'Labour … Supply_20261130-072052.xlsb' -> 'Labour … Supply.xlsb' (a backup's workbook)."""
    return re.sub(r"_\d{8}-\d{6}(-\d+)?(?=\.[^.]+$)", "", name)


def clean_backups(folder: Path, out: Cleaned, now: float) -> None:
    if not folder.is_dir():
        return
    by_book: dict[str, list[Path]] = {}
    for p in folder.iterdir():
        if p.is_file():
            by_book.setdefault(_workbook_of(p.name), []).append(p)
    for files in by_book.values():
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for n, p in enumerate(files):
            age = _age_days(p, now)
            if n < KEEP_BACKUPS and age <= BACKUP_DAYS:
                continue
            if n == 0 and age <= LAST_DAYS:  # the newest of an old month's workbook, a while
                continue
            if n >= KEEP_BACKUPS or age > BACKUP_DAYS:
                _remove(p, out)


def clean_snapshots(folder: Path, out: Cleaned, now: float) -> None:
    if not folder.is_dir():
        return
    for book in folder.iterdir():
        if not book.is_dir():
            continue
        files = sorted(
            (p for p in book.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not files:
            _remove(book, out)
            continue
        quiet = _age_days(files[0], now)
        if quiet > SNAP_GONE_DAYS:
            _remove(book, out)
        elif quiet > SNAP_QUIET_DAYS:
            for p in files[1:]:
                _remove(p, out)


def clean_log(db_path: Path, out: Cleaned, settings=None, now: float | None = None) -> None:
    """The cell-by-cell lines of old pushes, then (at most monthly) the file compacted."""
    if not db_path.is_file():
        return
    now = now or time.time()
    before = sum(
        _size(p)[0] for p in (db_path, db_path.with_name(db_path.name + "-wal")) if p.exists()
    )
    cutoff = (
        dt.datetime.fromtimestamp(now - LOG_CELL_DAYS * 86400)
        .astimezone()
        .isoformat(timespec="seconds")
    )
    try:
        db = sqlite3.connect(db_path, timeout=5)
        try:
            cur = db.execute(
                "DELETE FROM changes WHERE batch_id IN"
                " (SELECT id FROM batches WHERE created_at < ?)",
                (cutoff,),
            )
            out.log_cells += max(cur.rowcount, 0)
            db.execute("DELETE FROM saves WHERE created_at < ?", (cutoff,))
            db.commit()
            last = (settings.get_key(KEY).get("vacuum") if settings else None) or ""
            due = (
                not last
                or (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(last)).days
                >= VACUUM_DAYS
            )
            if out.log_cells or due:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                db.execute("VACUUM")
                if settings:
                    settings.set_key(
                        KEY, vacuum=dt.datetime.now().astimezone().isoformat(timespec="seconds")
                    )
        finally:
            db.close()
    except sqlite3.Error as exc:  # busy (a push writing): next time
        out.notes.append(f"Change log not compacted now ({exc}).")
        return
    after = sum(
        _size(p)[0] for p in (db_path, db_path.with_name(db_path.name + "-wal")) if p.exists()
    )
    out.freed_mb += max(before - after, 0) / 2**20


def clean_logs(folder: Path, out: Cleaned, today: dt.date) -> None:
    if not folder.is_dir():
        return
    first = (today.replace(day=1) - dt.timedelta(days=31 * LOG_MONTHS)).replace(day=1)
    for p in folder.glob("suggestions-*.jsonl"):
        m = re.match(r"suggestions-(\d{4})-(\d{2})\.jsonl$", p.name)
        if m and dt.date(int(m.group(1)), int(m.group(2)), 1) < first:
            _remove(p, out)


def clean_reports(folder: Path | None, out: Cleaned, now: float) -> None:
    if not folder or not folder.is_dir():
        return
    for p in folder.iterdir():
        if p.is_file() and REPORT_NAME.match(p.name) and _age_days(p, now) > REPORT_DAYS:
            _remove(p, out)


def _paths(app) -> dict[str, Path | None]:
    cfg = app.state.config
    data = data_dir()
    report = None
    with contextlib.suppress(Exception):
        folder = (app.state.session.settings.get_key("report") or {}).get("folder") or ""
        report = Path(folder.strip()) if folder.strip() else None
    return {
        "backups": Path(cfg.backups.dir),
        "snapshots": data / "snapshots",
        "log": Path(cfg.audit.db),
        "logs": data / "logs",
        "report": report,
    }


def run(app, now: float | None = None) -> Cleaned:
    """One clean-up of everything (on a worker thread: file and database work, no Excel)."""
    now = now or time.time()
    out = Cleaned()
    p = _paths(app)
    settings = getattr(getattr(app.state, "session", None), "settings", None)
    for step, fn in (
        ("backups", lambda: clean_backups(p["backups"], out, now)),
        ("snapshots", lambda: clean_snapshots(p["snapshots"], out, now)),
        ("change log", lambda: clean_log(p["log"], out, settings, now)),
        ("logs", lambda: clean_logs(p["logs"], out, dt.date.fromtimestamp(now))),
        ("site reports", lambda: clean_reports(p["report"], out, now)),
    ):
        try:
            fn()
        except Exception as exc:  # one part failing never stops the others
            log.warning("clean-up of %s: %s", step, exc)
            out.notes.append(f"{step}: {exc}")
    out.freed_mb = round(out.freed_mb, 1)
    if settings:
        settings.set_key(KEY, last=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                         freed_mb=out.freed_mb)  # fmt: skip
    log.info(
        "clean-up: %d removed, %.1f MB freed, %d log lines",
        out.removed,
        out.freed_mb,
        out.log_cells,
    )
    return out


def usage(app) -> Usage:
    p = _paths(app)
    data = data_dir()
    parts = []
    for key, label, path in (
        ("backups", "Backups (before the first push of a session)", p["backups"]),
        ("snapshots", "Whole copies (snapshots)", p["snapshots"]),
        ("log", "Change log", p["log"]),
        ("logs", "Logs", p["logs"]),
    ):
        size = files = 0
        if path is not None and path.exists():
            size, files = _size(path)
            if key == "log":
                for extra in (
                    path.with_name(path.name + "-wal"),
                    path.with_name(path.name + "-shm"),
                ):
                    if extra.exists():
                        size += extra.stat().st_size
        parts.append(Part(key=key, label=label, mb=round(size / 2**20, 1), files=files))
    free = None
    with contextlib.suppress(OSError):
        free = round(shutil.disk_usage(data if data.exists() else Path.home()).free / 2**30, 1)
    settings = getattr(getattr(app.state, "session", None), "settings", None)
    last = settings.get_key(KEY) if settings else {}
    return Usage(folder=str(data), parts=parts, total_mb=round(sum(x.mb for x in parts), 1),
                 free_gb=free, last=last.get("last"), last_freed_mb=last.get("freed_mb"),
                 rules=RULES)  # fmt: skip


async def loop(app, first_wait: float = 120.0) -> None:
    """At start (after a short wait, so the tool opens first) and then once a day."""
    import asyncio

    await asyncio.sleep(first_wait)
    while True:
        try:
            await asyncio.to_thread(run, app)
        except Exception as exc:  # never stop the loop
            log.warning("clean-up: %s", exc)
        await asyncio.sleep(EVERY)
