# ruff: noqa: E501
"""Housekeeping: old backups, snapshots, change-log lines, logs and site reports cleaned up by age
(a workbook's name changes every month, so "per workbook" limits never reached last month's
files). Made-up files only."""

import datetime as dt
import os
import sqlite3
import time
from types import SimpleNamespace

from app import housekeeping as hk
from app.audit.store import AuditStore
from app.books import BookSettings

DAY = 86400
NOW = time.time()


def touch(p, days_ago, size=1000):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * size)
    t = NOW - days_ago * DAY
    os.utime(p, (t, t))
    return p


def app_for(tmp_path, monkeypatch, report=None):
    monkeypatch.setenv("LABOUR_TOOL_DATA", str(tmp_path / "data"))
    settings = BookSettings(tmp_path / "data" / "workbooks.json")
    if report:
        settings.set_key("report", folder=str(report))
    config = SimpleNamespace(backups=SimpleNamespace(dir=tmp_path / "data" / "backups"),
                             audit=SimpleNamespace(db=tmp_path / "data" / "audit.sqlite"))  # fmt: skip
    return SimpleNamespace(
        state=SimpleNamespace(config=config, session=SimpleNamespace(settings=settings))
    )


def test_backups_by_age_across_months(tmp_path, monkeypatch):
    app = app_for(tmp_path, monkeypatch)
    b = tmp_path / "data" / "backups"
    nov = [
        touch(
            b / f"Labour Entry Sheet November 2026 - Supply_202611{d:02d}-080000.xlsb",
            40 - d,
            200_000,
        )
        for d in range(1, 9)
    ]
    old = [
        touch(b / f"Labour Entry Sheet July 2026 - Supply_202607{d:02d}-080000.xlsb", 150 - d)
        for d in range(1, 4)
    ]
    ancient = touch(b / "Labour Entry Sheet March 2026 - Supply_20260301-080000.xlsb", 270)
    out = hk.run(app)
    left = {p.name for p in b.iterdir()}
    assert {p.name for p in nov[-5:]} <= left and not {
        p.name for p in nov[:3]
    } & left  # newest 5 of November
    assert (
        old[-1].name in left and old[0].name not in left
    )  # July: only its newest (under 180 days)
    assert ancient.name not in left
    assert out.removed == 3 + 2 + 1 and out.freed_mb > 0


def test_snapshots_of_a_quiet_workbook(tmp_path, monkeypatch):
    app = app_for(tmp_path, monkeypatch)
    s = tmp_path / "data" / "snapshots"
    for i in range(6):
        touch(s / "Now" / f"Now_{i}.xlsb", i * 0.1)  # in use: left to its own rules
        touch(s / "Quiet" / f"Quiet_{i}.xlsb", 10 + i)  # not changed for 10 days: newest only
        touch(s / "Gone" / f"Gone_{i}.xlsb", 70 + i)  # 70 days: the folder goes
    hk.run(app)
    assert len(list((s / "Now").iterdir())) == 6
    assert [p.name for p in (s / "Quiet").iterdir()] == ["Quiet_0.xlsb"]
    assert not (s / "Gone").exists()


def test_change_log_keeps_pushes_drops_old_cell_lines(tmp_path, monkeypatch):
    app = app_for(tmp_path, monkeypatch)
    db_path = tmp_path / "data" / "audit.sqlite"
    db_path.parent.mkdir(parents=True)
    AuditStore(db_path).close()  # the tables
    db = sqlite3.connect(db_path)
    old = (dt.datetime.now().astimezone() - dt.timedelta(days=200)).isoformat()
    new = dt.datetime.now().astimezone().isoformat()
    for bid, at in ((1, old), (2, new)):
        db.execute(
            "INSERT INTO batches (id, created_at, user, workbook, kind, status) VALUES (?, ?, 'u', 'W.xlsb', 'write', 'done')",
            (bid, at),
        )
        db.executemany("INSERT INTO changes (batch_id, sheet, cell, old, new) VALUES (?, '1', ?, NULL, '7')",
                       [(bid, f"C{n}") for n in range(500)])  # fmt: skip
    db.execute(
        "INSERT INTO sheet_owners (batch_id, created_at, user, workbook, sheet, calling_name, supervisor, entry) VALUES (1, ?, 'u', 'W.xlsb', '1', 'A', 'Kamal', '{}')",
        (old,),
    )
    db.commit()
    db.close()
    out = hk.run(app)
    db = sqlite3.connect(db_path)
    assert out.log_cells == 500
    assert db.execute("SELECT batch_id, COUNT(*) FROM changes GROUP BY batch_id").fetchall() == [
        (2, 500)
    ]
    assert db.execute("SELECT COUNT(*) FROM batches").fetchone()[0] == 2  # pushes kept
    assert db.execute("SELECT supervisor FROM sheet_owners").fetchall() == [
        ("Kamal",)
    ]  # owners kept
    db.close()
    assert app.state.session.settings.get_key("housekeeping")["vacuum"]


def test_old_logs_and_dated_reports_only(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    app = app_for(tmp_path, monkeypatch, report=reports)
    logs = tmp_path / "data" / "logs"
    today = dt.date.fromtimestamp(NOW)
    touch(logs / "suggestions-2020-01.jsonl", 0)
    touch(logs / f"suggestions-{today:%Y-%m}.jsonl", 0)
    touch(logs / "labour-tool.log", 400)  # rotated by itself: not touched
    touch(reports / "Labour report Supply 2026-01-02.html", 120)
    touch(reports / "Labour report Supply 2026-12-01.html", 5)
    touch(reports / "Labour report Supply latest.html", 120)
    touch(reports / "My own notes.html", 400)  # not the tool's: never touched
    hk.run(app)
    assert sorted(p.name for p in logs.iterdir()) == [
        "labour-tool.log",
        f"suggestions-{today:%Y-%m}.jsonl",
    ]
    assert sorted(p.name for p in reports.iterdir()) == [
        "Labour report Supply 2026-12-01.html",
        "Labour report Supply latest.html",
        "My own notes.html",
    ]


def test_usage_and_clean_now_endpoints(small_snapshot, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import Config
    from app.main import create_app

    monkeypatch.setenv("LABOUR_TOOL_DATA", str(tmp_path / "data"))
    cfg = Config(month="2026-10", backups={"dir": tmp_path / "data" / "backups"},
                 audit={"db": tmp_path / "data" / "audit.sqlite"}, settings_file=tmp_path / "w.json")  # fmt: skip
    touch(tmp_path / "data" / "backups" / "W_20260101-080000.xlsb", 300, size=2 * 2**20)
    with TestClient(create_app(cfg)) as c:
        u = c.get("/api/storage").json()
        assert next(p for p in u["parts"] if p["key"] == "backups")["mb"] == 2.0 and u["rules"]
        r = c.post("/api/storage/clean").json()
        assert r["removed"] == 1 and r["freed_mb"] == 2.0
        u = c.get("/api/storage").json()
        assert u["last"] and u["last_freed_mb"] == 2.0 and u["total_mb"] < 1


def test_undo_of_a_push_cleaned_up_says_so(small_snapshot, tmp_path):
    from fastapi.testclient import TestClient

    from app.audit.backups import BackupManager
    from app.config import Config
    from app.excel.fake_adapter import FakeWorkbook
    from app.main import create_app
    from app.service import EntryService

    fake = FakeWorkbook(small_snapshot)
    audit = AuditStore()
    app = create_app(
        Config(month="2026-10"),
        service_factory=lambda c: EntryService(
            lambda: fake, c, audit, BackupManager(tmp_path / "b")
        ),
    )
    entry = {"sheet": "1", "calling_name": "INC-02", "time_in": 7, "time_out": 17, "overwrite": True,
             "activities": [{"code": "03-11-00-00", "hours": 9}]}  # fmt: skip
    with TestClient(app) as c:
        bid = c.post("/api/entries", json={"user": "Clerk", "entries": [entry]}).json()["batch_id"]
        audit._db.execute("DELETE FROM changes WHERE batch_id = ?", (bid,))
        r = c.post(f"/api/batches/{bid}/undo", json={"user": "Clerk"}).json()
        assert r["status"] == "rejected" and "too old to undo" in r["error"]
