# ruff: noqa: E501
"""The profile: everything the tool knows outside the workbook, taken to another PC and merged
there (seen: pushes from a second PC had no supervisors). Two made-up "PCs", each its own folder."""

import time

import pytest
from fastapi.testclient import TestClient

from app.audit.backups import BackupManager
from app.audit.store import AuditStore
from app.config import Config
from app.excel.fake_adapter import FakeWorkbook
from app.main import create_app
from app.service import EntryService

A = {"sheet": "1", "calling_name": "INB-01 CH", "time_in": 7, "time_out": 19,
     "activities": [{"code": "03-11-00-00", "hours": 11}], "acknowledged": ["W03"], "overwrite": True}  # fmt: skip
B = {**A, "calling_name": "INC-02", "acknowledged": []}


@pytest.fixture
def pcs(small_snapshot, tmp_path, monkeypatch):
    """Two PCs on the same workbook (one stand-in, as when both open the same file in turn)."""
    fake = FakeWorkbook(small_snapshot)

    def pc(name):
        d = tmp_path / name
        cfg = Config(month="2026-10", settings_file=d / "workbooks.json", history_db=d / "history.db",
                     audit={"db": d / "audit.sqlite"}, backups={"dir": d / "backups"})  # fmt: skip

        def factory(config):
            return EntryService(lambda: fake, config, AuditStore(d / "audit.sqlite"), BackupManager(d / "backups"))

        return TestClient(create_app(cfg, service_factory=factory))

    with pc("office") as office, pc("site") as site:
        yield office, site


def owners(c):
    return {(o["sheet"], o["calling_name"]): o["supervisor"] for o in c.get("/api/supervisor-sheets").json()}


def test_profile_moves_supervisors_checks_and_settings(pcs):
    office, site = pcs
    # the office PC: pushes from Kamal's sheet, a name added by hand, a check, lost time
    assert office.post("/api/entries", json={"user": "Clerk", "entries": [A, B], "supervisor": "Kamal"}).json()["status"] == "written"
    office.post("/api/supervisors", json={"name": "Nimal"})
    fp = "x"
    office.post("/api/supervisor-reviews", json={"sheet": "1", "supervisor": "Kamal", "status": "ok", "note": None, "fingerprint": fp, "user": "Clerk"})
    office.app.state.session.settings.set_key("limits", max_hours=16)
    r = office.post("/api/profile/export", json={"browser": {"labour.user": "Clerk", "labour.queue.W": "[1]", "other": "x"}})
    assert r.status_code == 200 and r.headers["content-disposition"].endswith('.ltprofile"')
    data = r.content
    # the site PC knows nothing of it
    assert owners(site) == {} and [s["name"] for s in site.get("/api/supervisors").json()] == []
    res = site.post("/api/profile/import", content=data).json()
    assert res["pushes"] == 1 and res["cells"] > 0 and res["supervisor_rows"] == 2 and res["reviews"] == 1
    assert res["supervisor_names"] == 1 and res["settings"] >= 1
    assert res["browser"] == {"labour.user": "Clerk", "labour.queue.W": "[1]"}  # only the page's own keys
    assert owners(site) == {("1", "INB-01 CH"): "Kamal", ("1", "INC-02"): "Kamal"}
    assert {s["name"] for s in site.get("/api/supervisors").json()} == {"Kamal", "Nimal"}
    assert [r["status"] for r in site.get("/api/supervisor-reviews").json()] == ["ok"]
    assert site.app.state.session.settings.get_key("limits") == {"max_hours": 16}
    # the push can be undone on the site PC too (its cells came along)
    batch = site.get("/api/batches").json()[0]
    assert batch["cells"] > 0
    # taken in twice: nothing added
    again = site.post("/api/profile/import", content=data).json()
    assert again["pushes"] == again["supervisor_rows"] == again["reviews"] == again["supervisor_names"] == 0


def test_newer_work_on_this_pc_is_kept(pcs):
    office, site = pcs
    office.post("/api/entries", json={"user": "Clerk", "entries": [B], "supervisor": "Kamal"})
    data = office.post("/api/profile/export", json={}).content
    time.sleep(1.1)
    # meanwhile on the site PC, INC-02 pushed again from Sunil's sheet (later)
    site.post("/api/entries", json={"user": "Clerk", "entries": [{**B, "time_out": 21}], "supervisor": "Sunil"})
    site.post("/api/profile/import", content=data)
    assert owners(site)[("1", "INC-02")] == "Sunil"  # the newer one stays, though copied in after
    assert [s["name"] for s in site.get("/api/supervisors").json()][:2] == ["Sunil", "Kamal"]  # latest first


def test_not_a_profile(pcs):
    _, site = pcs
    r = site.post("/api/profile/import", content=b"PK not really")
    assert r.status_code == 422 and "not a Labour Entry Tool profile" in r.json()["detail"]
    assert site.post("/api/profile/import", content=b"").status_code == 422


def test_month_history_comes_along(pcs):
    office, site = pcs
    row = {"sheet": "1", "day": 1, "date": "2026-09-01", "day_type": "Normal Day", "calling_name": "INB-01",
           "person": "P1", "trade": "Helper", "bp": "BP", "supervisor": "Kamal", "time_in": 7.0, "time_out": 17.0,
           "worked": 9.0, "ot": 1.0, "zidle": 0.0, "lines": "[]"}
    office.app.state.get_history().save("Supply", "2026-09", "Supply September.xlsb", [row],
                                        quantities={"03-11-00-00": {"W1": 12.0}})
    data = office.post("/api/profile/export", json={}).content
    res = site.post("/api/profile/import", content=data).json()
    assert res["months"] == 1
    [m] = site.app.state.get_history().months()
    assert (m.kind, m.month, m.entries) == ("Supply", "2026-09", 1)
    assert site.post("/api/profile/import", content=data).json()["months"] == 0  # already there


def test_rates_of_a_workbook_this_pc_lacks_come_along(pcs):
    office, site = pcs
    office.app.state.session.settings.set_key("rates", books={"supply": {"trades": {"Helper": 2400}, "ot": 1.5}})
    site.app.state.session.settings.set_key("rates", books={"indian": {"trades": {"Mason": 3000}, "ot": 1.25}})
    data = office.post("/api/profile/export", json={}).content
    site.post("/api/profile/import", content=data)
    books = site.app.state.session.settings.get_key("rates")["books"]
    assert books == {"indian": {"trades": {"Mason": 3000}, "ot": 1.25}, "supply": {"trades": {"Helper": 2400}, "ot": 1.5}}
