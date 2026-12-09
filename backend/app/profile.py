# ruff: noqa: E501  (SQL column lists read best on one line)
"""The tool's profile: everything it knows that is not in the workbook, in one file to take to
another PC (or to keep both PCs in step). Seen: a colleague pushed from another PC into the same
workbook, and that PC had no supervisors, no sheets per supervisor, no paper checks.

A profile (``Labour Entry Tool profile YYYY-MM-DD.ltprofile``, a zip) holds:

- the change log (``audit.sqlite``): pushes and their cells, each worker-day's supervisor, the
  paper checks, lost time, saves;
- the settings (supervisor names added or hidden, place names, descriptions, rates, trade letters,
  limits, months, BP-bill layouts, …), without what belongs to one PC (clean-up times, the report
  folder);
- the month history used by Analysis (``history.db``);
- what the page keeps in the browser: the user's name and the entries still waiting to be pushed.

Taking a profile in **merges** it, never overwrites: pushes, supervisors, checks and lost time this
PC does not have are added (ones it has are recognised and skipped, so importing twice adds
nothing), settings fill in what this PC lacks (supervisor names: both lists together), months of
history this PC lacks are added (or a newer save of a month replaces an older one), waiting
entries are given back to the page for workbooks that have none waiting here. Not in a profile:
the workbooks themselves, backups and whole copies (big, and on this PC only).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from pydantic import BaseModel, Field

from app import __version__

FORMAT = "labour-entry-tool-profile"
VERSION = 1
MAX_BYTES = 300 * 2**20
SKIP_KEYS = {"housekeeping"}  # this PC's clean-up record
PC_ONLY = {"report": {"folder", "last_at", "last_file", "last_error", "last_day"}}


class ImportResult(BaseModel):
    pushes: int = 0  # batches added
    cells: int = 0
    supervisor_rows: int = 0  # worker-days with their supervisor
    reviews: int = 0
    lost_time: int = 0
    saves: int = 0
    settings: int = 0  # settings filled in
    supervisor_names: int = 0
    months: int = 0  # months of history added or replaced
    browser: dict = Field(default_factory=dict)  # for the page: localStorage keys to restore
    created: str | None = None  # when the profile was made
    notes: list[str] = Field(default_factory=list)


def _copy_db(src: Path, dst: Path) -> bool:
    """A consistent copy of a SQLite file (also while the tool writes to it)."""
    if not src.is_file():
        return False
    a = sqlite3.connect(src, timeout=10)
    b = sqlite3.connect(dst)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    return True


def _settings_for_profile(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if key in SKIP_KEYS:
            continue
        if key in PC_ONLY and isinstance(value, dict):
            value = {k: v for k, v in value.items() if k not in PC_ONLY[key]}
        out[key] = value
    return out


def export(audit_db: Path, history_db: Path | None, settings, browser: dict) -> bytes:
    """The profile as zip bytes."""
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        has_log = _copy_db(Path(audit_db), Path(tmp) / "audit.sqlite")
        has_hist = bool(history_db) and _copy_db(Path(history_db), Path(tmp) / "history.db")
        if has_log:
            z.write(Path(tmp) / "audit.sqlite", "audit.sqlite")
        if has_hist:
            z.write(Path(tmp) / "history.db", "history.db")
        z.writestr("settings.json", json.dumps(_settings_for_profile(settings._data), indent=1))
        z.writestr("browser.json", json.dumps(browser or {}))
        manifest = {
            "format": FORMAT,
            "version": VERSION,
            "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "tool": __version__,
            "contains": [n for n, ok in (("change log", has_log), ("history", has_hist)) if ok]
            + ["settings", "browser"],
        }
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
    return buf.getvalue()


# --- taking a profile in ---------------------------------------------------------------------


def _rows(db: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    with contextlib.suppress(sqlite3.Error):
        return db.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    return []


def merge_log(local: Path, other: Path, out: ImportResult) -> None:
    """Rows of ``other``'s change log that ``local`` does not have, added with new numbers (a
    push's cells and owners follow it). The same row from both PCs is recognised by its content."""
    from app.audit.store import AuditStore

    AuditStore(local).close()  # the tables, on a PC that never pushed
    src = sqlite3.connect(other)
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(local, timeout=30)
    dst.row_factory = sqlite3.Row
    try:
        with dst:
            ids: dict[int, int] = {}  # batch id there -> here
            new: set[int] = set()
            for b in _rows(src, "batches"):
                key = (b["created_at"], b["user"], b["workbook"], b["kind"])
                hit = dst.execute(
                    "SELECT id FROM batches WHERE created_at = ? AND user = ? AND workbook = ? AND kind = ?",
                    key,
                ).fetchone()
                if hit:
                    ids[b["id"]] = hit["id"]
                    continue
                cur = dst.execute(
                    "INSERT INTO batches (created_at, user, workbook, kind, status, note)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (*key, b["status"], b["note"]),
                )
                ids[b["id"]] = cur.lastrowid
                new.add(b["id"])
                out.pushes += 1
            for b in _rows(src, "batches"):  # undo links, once every batch has its number here
                for col in ("undo_of", "undone_by"):
                    if b[col] is not None and b[col] in ids:
                        dst.execute(
                            f"UPDATE batches SET {col} = ? WHERE id = ? AND {col} IS NULL",
                            (ids[b[col]], ids[b["id"]]),
                        )
            for c in _rows(src, "changes"):
                if c["batch_id"] in new:
                    dst.execute(
                        "INSERT INTO changes (batch_id, sheet, cell, calling_name, old, new)"
                        " VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            ids[c["batch_id"]],
                            c["sheet"],
                            c["cell"],
                            c["calling_name"],
                            c["old"],
                            c["new"],
                        ),
                    )
                    out.cells += 1

            def add(table: str, cols: tuple[str, ...], key: tuple[str, ...], counter: str) -> None:
                for r in _rows(src, table):
                    values = {c: r[c] for c in cols}
                    if "batch_id" in values and values["batch_id"] is not None:
                        values["batch_id"] = ids.get(values["batch_id"])
                    if "last_batch" in values and values["last_batch"] is not None:
                        values["last_batch"] = ids.get(values["last_batch"])
                    where = " AND ".join(f"{k} IS ?" for k in key)
                    if dst.execute(
                        f"SELECT 1 FROM {table} WHERE {where}", tuple(r[k] for k in key)
                    ).fetchone():
                        continue
                    dst.execute(
                        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                        tuple(values.values()),
                    )
                    setattr(out, counter, getattr(out, counter) + 1)

            add("sheet_owners", ("batch_id", "created_at", "user", "workbook", "sheet", "calling_name", "supervisor", "entry"),
                ("created_at", "user", "workbook", "sheet", "calling_name", "supervisor"), "supervisor_rows")  # fmt: skip
            add("sheet_reviews", ("created_at", "user", "workbook", "sheet", "supervisor", "status", "note", "fingerprint"),
                ("created_at", "user", "workbook", "sheet", "supervisor", "status"), "reviews")  # fmt: skip
            add("lost_time", ("created_at", "user", "workbook", "sheet", "supervisor", "causes", "note"),
                ("created_at", "user", "workbook", "sheet", "supervisor"), "lost_time")  # fmt: skip
            add(
                "saves",
                ("created_at", "workbook", "path", "last_batch"),
                ("created_at", "workbook", "path"),
                "saves",
            )
    finally:
        src.close()
        dst.close()


def merge_settings(settings, other: dict, out: ImportResult) -> None:
    """Fill in what this PC lacks; supervisor names: both lists together."""
    for key, value in other.items():
        if key in SKIP_KEYS or not isinstance(value, dict):
            continue
        mine = settings.get_key(key)
        if key == "supervisors":
            names = list(mine.get("names", []))
            for n in value.get("names", []):
                if isinstance(n, str) and all(n.casefold() != m.casefold() for m in names):
                    names.append(n)
                    out.supervisor_names += 1
            hidden = list(mine.get("hidden", []))
            hidden += [h for h in value.get("hidden", []) if isinstance(h, str) and h not in hidden]
            settings.set_key(key, names=names, hidden=hidden)
            continue
        fill = {
            k: v
            for k, v in value.items()
            if k not in mine and not (key in PC_ONLY and k in PC_ONLY[key])
        }
        # one level deeper: a workbook's own entry this PC lacks (e.g. its standard rates under
        # "rates" > "books"), while this PC's own entries stay as they are
        for k, v in value.items():
            if k in mine and isinstance(v, dict) and isinstance(mine[k], dict):
                extra = {kk: vv for kk, vv in v.items() if kk not in mine[k]}
                if extra:
                    fill[k] = {**mine[k], **extra}
        if fill:
            settings.set_key(key, **fill)
            out.settings += len(fill)


def merge_history(local: Path, other: Path, out: ImportResult) -> None:
    """Months this PC lacks, or a newer save of a month it has."""
    from app.history import History

    History(local)  # the tables, on a PC that never saved a month
    src = sqlite3.connect(other)
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(local, timeout=30)
    dst.row_factory = sqlite3.Row
    try:
        with dst:
            dst.execute("PRAGMA foreign_keys = ON")
            row_cols = [r[1] for r in src.execute("PRAGMA table_info(rows)")]
            qty_cols = [r[1] for r in src.execute("PRAGMA table_info(quantities)")]
            for m in _rows(src, "months"):
                here = dst.execute("SELECT id, saved_at FROM months WHERE kind = ? AND month = ?",
                                   (m["kind"], m["month"])).fetchone()  # fmt: skip
                if here and here["saved_at"] >= m["saved_at"]:
                    continue
                if here:
                    dst.execute("DELETE FROM rows WHERE month_id = ?", (here["id"],))
                    dst.execute("DELETE FROM quantities WHERE month_id = ?", (here["id"],))
                    dst.execute("DELETE FROM months WHERE id = ?", (here["id"],))
                mid = dst.execute(
                    "INSERT INTO months (kind, month, source, saved_at) VALUES (?, ?, ?, ?)",
                    (m["kind"], m["month"], m["source"], m["saved_at"]),
                ).lastrowid
                for table, cols in (("rows", row_cols), ("quantities", qty_cols)):
                    keep = [c for c in cols if c != "month_id"]
                    for r in src.execute(f"SELECT * FROM {table} WHERE month_id = ?", (m["id"],)):
                        dst.execute(
                            f"INSERT INTO {table} (month_id, {', '.join(keep)}) VALUES (?, {', '.join('?' * len(keep))})",
                            (mid, *(r[c] for c in keep)),
                        )
                out.months += 1
    finally:
        src.close()
        dst.close()


def take_in(data: bytes, audit_db: Path, history_db: Path | None, settings) -> ImportResult:
    out = ImportResult()
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        manifest = json.loads(z.read("manifest.json"))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ValueError("That is not a Labour Entry Tool profile file (.ltprofile).") from exc
    if manifest.get("format") != FORMAT:
        raise ValueError("That is not a Labour Entry Tool profile file (.ltprofile).")
    if int(manifest.get("version", 0)) > VERSION:
        raise ValueError(
            "This profile was made by a newer version of the tool: update the tool here first."
        )
    out.created = manifest.get("created")
    names = set(z.namelist())
    with tempfile.TemporaryDirectory() as tmp:
        if "audit.sqlite" in names:
            p = Path(tmp) / "audit.sqlite"
            p.write_bytes(z.read("audit.sqlite"))
            merge_log(Path(audit_db), p, out)
        if "history.db" in names and history_db:
            p = Path(tmp) / "history.db"
            p.write_bytes(z.read("history.db"))
            merge_history(Path(history_db), p, out)
    if "settings.json" in names:
        merge_settings(settings, json.loads(z.read("settings.json")), out)
    if "browser.json" in names:
        browser = json.loads(z.read("browser.json"))
        out.browser = browser if isinstance(browser, dict) else {}
    return out
