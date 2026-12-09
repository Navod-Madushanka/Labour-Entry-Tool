"""Standard costing rates (the rupee lens): per trade and labour source, multipliers, and
Labour Detail's own Daily Rate column when the QS chooses it. Kept on the PC, never in Excel."""

from fastapi.testclient import TestClient

from app.api import setup as setup_api
from app.config import Config
from app.excel.fake_adapter import save_snapshot
from app.main import create_app


def practice(small_snapshot, tmp_path, name="Labour Entry Sheet October 2026 - INDIAN.json"):
    cfg = Config(
        month="2026-10", backups={"dir": tmp_path / "b"}, settings_file=tmp_path / "s.json"
    )
    app = create_app(cfg)
    path = save_snapshot(small_snapshot, tmp_path / name)
    setup_api.choose(app, path, path.name, practice=True, real_file=False)
    return app


def test_rates_per_labour_source(small_snapshot, tmp_path):
    with TestClient(practice(small_snapshot, tmp_path)) as c:
        c.post("/api/setup/check")
        view = c.get("/api/setup/rates").json()
        assert view["source"] == "labour entry sheet indian" and view["trades"] == {}
        assert (view["ot"], view["sunday"], view["holiday"], view["day_hours"]) == (1.5, 1.5, 2, 8)
        assert view["worker_rates"] == 1  # one worker has a Daily Rate in Labour Detail
        assert c.get("/api/master").json()["rates"] == {}  # nothing given: no rupees anywhere

        body = {"trades": {"Barbender": 3200, " Helper ": 2400, "Mason": 0}, "holiday": 2.5}
        view = c.post("/api/setup/rates", json=body).json()
        assert view["trades"] == {"Barbender": 3200, "Helper": 2400} and view["holiday"] == 2.5
        rates = c.get("/api/master").json()["rates"]
        assert rates["trades"] == {"Barbender": 3200, "Helper": 2400}
        assert rates["ot"] == 1.5 and rates["holiday"] == 2.5 and rates["workers"] == {}

        c.post("/api/setup/rates", json={**body, "use_worker_rates": True})
        assert list(c.get("/api/master").json()["rates"]["workers"].values()) == [2500]
        bad = c.post("/api/setup/rates", json={"trades": {"Helper": -5}})
        assert bad.status_code == 422

    # another workbook (sub-contract) has its own rates and multipliers: nothing shared
    other = practice(
        small_snapshot, tmp_path, "Labour Entry Sheet October 2026 - SUB CONTRACT.json"
    )
    with TestClient(other) as c:
        c.post("/api/setup/check")
        view = c.get("/api/setup/rates").json()
        assert view["trades"] == {} and view["other_sources"] == ["labour entry sheet indian"]
        assert view["holiday"] == 2.0  # its own, not INDIAN's 2.5
        c.post("/api/setup/rates", json={"trades": {"Helper": 1800}, "ot": 1.25})

    # back in INDIAN (next month, and Excel's recovered copy): its own rates, untouched
    for name in ("Labour Entry Sheet November 2026 - INDIAN.json",
                 "Labour Entry Sheet October 2026 - INDIAN(AutoRecovered).json"):
        with TestClient(practice(small_snapshot, tmp_path, name)) as c:
            c.post("/api/setup/check")
            view = c.get("/api/setup/rates").json()
            assert view["source"] == "labour entry sheet indian", name
            assert view["trades"] == {"Barbender": 3200, "Helper": 2400} and view["ot"] == 1.5
            assert view["holiday"] == 2.5 and view["other_sources"] == ["labour entry sheet sub contract"]


def test_rates_saved_before_are_kept(tmp_path):
    """Rates saved by the version before (trades per workbook, one set of multipliers for all)
    are each workbook's starting values."""
    from app.api.setup import book_rates, rates_for

    old = {"sources": {"labour entry sheet indian": {"Helper": 2400}}, "use_worker_rates": {},
           "ot": 1.75, "sunday": 1.5, "holiday": 2.0, "day_hours": 8.0}  # fmt: skip
    r = book_rates(old, "Labour Entry Sheet December 2026 - INDIAN.xlsb")
    assert r["trades"] == {"Helper": 2400} and r["ot"] == 1.75
    assert rates_for(old, "Labour Entry Sheet December 2026 - Supply.xlsb") == {}


def test_quantities_units_and_norms(small_snapshot, tmp_path):
    with TestClient(practice(small_snapshot, tmp_path)) as c:
        c.post("/api/setup/check")
        m = c.get("/api/master").json()
        assert (m["quantities"], m["units"], m["norms"]) == ({}, {}, {})
        body = {
            "quantities": {"03-11-00-00-P": {"2026-09-28": 42.5, "2026-10-05": 0}},
            "units": {"03-11-00-00-P": " m2 ", "03-20-00-00-C-8": ""},
            "norms": {"03-11-00-00-P": {"hours": 1.2, "source": "BSR"}},
        }
        c.post("/api/setup/quantities", json=body)
        m = c.get("/api/master").json()
        assert m["quantities"] == {"03-11-00-00-P": {"2026-09-28": 42.5}}
        assert m["units"] == {"03-11-00-00-P": "m2"}
        assert m["norms"] == {"03-11-00-00-P": {"hours": 1.2, "source": "BSR"}}
        bad = {"quantities": {"X": {"week 1": 3}}}
        assert c.post("/api/setup/quantities", json=bad).status_code == 422
        neg = {"quantities": {}, "norms": {"X": {"hours": 0}}}
        assert c.post("/api/setup/quantities", json=neg).status_code == 422


def test_fatigue_limits(small_snapshot, tmp_path):
    with TestClient(practice(small_snapshot, tmp_path)) as c:
        c.post("/api/setup/check")
        limits = c.get("/api/master").json()["limits"]
        assert limits == {"week_hours": 60, "week_ot": 20, "days_in_row": 13, "rest_hours": 8}
        body = {"week_hours": 55, "week_ot": 12, "days_in_row": 6, "rest_hours": 10}
        assert c.post("/api/setup/limits", json=body).status_code == 200
        assert c.get("/api/master").json()["limits"] == body
        assert c.post("/api/setup/limits", json={**body, "week_hours": 0}).status_code == 422
