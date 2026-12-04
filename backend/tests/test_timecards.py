"""Printing time cards: finding the Calling Name cell, and the print job (practice mode)."""

import time

from fastapi.testclient import TestClient

from app.api import setup as setup_api
from app.config import Config
from app.excel.fake_adapter import save_snapshot
from app.main import create_app
from app.timecards import find_epf_cell, find_input_cell, time_card_sheets


def grid(rows: int, cols: int, cells: dict[str, object]) -> list[list[object]]:
    g = [[None] * cols for _ in range(rows)]
    for addr, v in cells.items():
        col, row = ord(addr[0]) - 65, int(addr[1:]) - 1
        g[row][col] = v
    return g


def test_time_card_sheets():
    names = ["Labour Detail", "1", "Time Card (Internal)", "Time Card (External)", "SUMMARY "]
    assert time_card_sheets(names) == ["Time Card (Internal)", "Time Card (External)"]


def test_input_cell_is_the_one_the_card_refers_to():
    # As on "Time Card (Internal)": label in B8 (and its merged copy in C8), the name in E8,
    # "Employee Code" label in G8, the looked-up code in I8.
    values = grid(10, 10, {"B8": "Calling Name", "C8": "Calling Name", "E8": "INS-01",
                           "G8": "Employee Code", "I8": "X49881", "E5": "Anil"})  # fmt: skip
    formulas = grid(10, 10, {"E5": "=VLOOKUP($E$8,'Labour Detail'!A:H,2,0)",
                             "I8": "=VLOOKUP(E8,'Labour Detail'!A:H,7,0)"})  # fmt: skip
    assert find_input_cell(values, formulas) == "E8"


def test_input_cell_without_formulas_or_value():
    values = grid(10, 8, {"B8": "Calling Name:"})
    assert find_input_cell(values, grid(10, 8, {})) == "C8"  # the first cell right of the label
    values = grid(10, 8, {"B8": "Calling Name", "D8": "INB-04"})
    assert find_input_cell(values, grid(10, 8, {})) == "D8"  # the one holding a name
    assert find_input_cell(grid(5, 5, {"A1": "Name"}), grid(5, 5, {})) is None


def practice_app(small_snapshot, tmp_path):
    app = create_app(Config(month="2026-10", backups={"dir": tmp_path / "b"}))
    path = save_snapshot(small_snapshot, tmp_path / "Labour Entry Sheet October 2026.json")
    setup_api.choose(app, path, path.name, practice=True, real_file=False)
    return app


def wait_done(c):
    for _ in range(100):
        job = c.get("/api/timecards/job").json()
        if not job["running"]:
            return job
        time.sleep(0.05)
    raise AssertionError("print job did not finish")


def test_print_job_in_practice_mode(small_snapshot, tmp_path, monkeypatch):
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        sheets = c.get("/api/timecards").json()
        assert sheets[0] == {"sheet": "Time Card (Internal)", "cell": "E8", "current": None,
                             "practice": True, "note": None, "epf": None}  # fmt: skip
        body = {"sheet": "Time Card (Internal)", "cell": "E8", "names": ["INB-01", "INC-02"],
                "user": "Clerk"}  # fmt: skip
        job = c.post("/api/timecards/print", json=body).json()
        assert job["running"] and job["total"] == 2 and job["practice"]
        job = wait_done(c)
        assert job["printed"] == ["INB-01", "INC-02"] and job["error"] is None
        fake = app.state.service.workbook
        assert fake.printed == [
            ("Time Card (Internal)", "INB-01", 1),
            ("Time Card (Internal)", "INC-02", 1),
        ]


def test_print_job_refuses_bad_requests(small_snapshot, tmp_path):
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        base = {"sheet": "Time Card (Internal)", "cell": "E8", "user": "Clerk"}
        res = c.post("/api/timecards/print", json={**base, "names": ["INB-01", "XYZ-99"]})
        assert res.status_code == 422 and "XYZ-99" in res.json()["detail"]
        res = c.post("/api/timecards/print", json={**base, "sheet": "1", "names": ["INB-01"]})
        assert res.status_code == 422 and "not a time card sheet" in res.json()["detail"]
        res = c.post("/api/timecards/print", json={**base, "cell": "E8:F9", "names": ["INB-01"]})
        assert res.status_code == 422


def test_print_job_stops_between_cards(small_snapshot, tmp_path):
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        names = ["INB-01", "INC-02", "INH-03", "INB-01 CH"] * 5
        body = {"sheet": "Time Card (Internal)", "cell": "E8", "names": names, "user": "Clerk"}
        c.post("/api/timecards/print", json=body)
        c.post("/api/timecards/stop")
        job = wait_done(c)
        assert job["stopped"] and job["done"] < len(names)


def test_print_job_pauses_and_continues_where_it_stopped(small_snapshot, tmp_path):
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        names = ["INB-01", "INC-02", "INH-03", "INB-01 CH"] * 3
        body = {"sheet": "Time Card (Internal)", "cell": "E8", "names": names, "user": "Clerk"}
        c.post("/api/timecards/print", json=body)
        assert c.post("/api/timecards/pause").json()["paused"]
        time.sleep(0.6)
        held = c.get("/api/timecards/job").json()
        assert held["running"] and held["paused"] and held["current"] is None
        time.sleep(0.4)
        assert c.get("/api/timecards/job").json()["done"] == held["done"]  # no card while paused
        c.post("/api/timecards/resume")
        time.sleep(0.2)
        c.post("/api/timecards/stop")
        job = wait_done(c)
        assert job["stopped"] and 0 < job["done"] < len(names)
        assert job["left"] == names[job["done"] :]  # the rest, not the whole list
        c.post("/api/timecards/resume")  # continue after the stop
        job = wait_done(c)
        assert not job["stopped"] and job["left"] == [] and job["error"] is None
        assert job["done"] == job["total"] == len(names) and job["printed"] == names
        assert [n for _, n, _ in app.state.service.workbook.printed] == names  # each card once
        assert c.post("/api/timecards/resume").status_code == 409  # nothing left


# --- the list of workers from a file ---------------------------------------------------------


def _xlsx(rows_by_sheet: dict[str, list[list]]) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in rows_by_sheet.items():
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


KNOWN = {"INB-01", "INB-02", "INB-03", "INC-05", "INB-01 CH"}


def test_names_from_one_column():
    from app.timecards import names_from_file

    data = _xlsx({"Sheet1": [["INB-03"], ["INB-01"], [None], ["inb-02 "], ["XYZ-99"]]})
    names, source = names_from_file("Book2.xlsx", data, KNOWN)
    assert names == ["INB-03", "INB-01", "INB-02", "XYZ-99"]  # file order; unknown kept to be shown
    assert source == "Sheet1, column A"


def test_names_from_the_best_column():
    from app.timecards import names_from_file

    data = _xlsx({
        "Notes": [["just a note"]],
        "List": [["Name", "NIC", "Calling Name"], ["Alpha", "200012345678", "INC-05"],
                 ["Bravo", "199912345678", "INB-01 CH"], ["Charlie", "199812345678", "INB-02"]],
    })  # fmt: skip
    names, source = names_from_file("crew.xlsx", data, KNOWN)
    assert names == ["INC-05", "INB-01 CH", "INB-02"]  # the header is skipped, NICs never read
    assert source == "List, column C"


def test_names_from_csv_and_errors():
    import pytest

    from app.timecards import names_from_file

    names, _ = names_from_file("list.csv", b"Calling Name\r\nINB-02\r\nINB-01\r\n", KNOWN)
    assert names == ["INB-02", "INB-01"]
    with pytest.raises(ValueError, match="No calling name"):
        names_from_file("list.csv", b"a\r\nb\r\n", KNOWN)
    with pytest.raises(ValueError, match=r"\.xlsx"):
        names_from_file("list.xls", b"x", KNOWN)


# --- the card's EPF No. (seen: Internal had =E8, the calling name; External had no formula) ------

LOOKUP = "=IFERROR(VLOOKUP($E$8,'Labour Detail'!$A$3:$H$502,8,0),\"\")"


def test_epf_cell_found_and_checked():
    internal = grid(10, 10, {"B1": "EPF No.", "G1": "=E8", "B2": "NIC No.", "D2": "=x",
                             "B8": "Calling Name", "E8": "AAA-01"})  # fmt: skip
    vals = grid(10, 10, {"B1": "EPF No.", "G1": "AAA-01", "B2": "NIC No.", "D2": "N",
                         "B8": "Calling Name", "E8": "AAA-01"})  # fmt: skip
    e = find_epf_cell(vals, internal, "E8", "Labour Detail", "H", (3, 502))
    assert e == {"cell": "G1", "now": "=E8", "ok": False, "fix": LOOKUP}
    # External: nothing beside the label: the column of the NIC No. value
    ext = grid(10, 10, {"B1": "EPF No.", "B2": "NIC No.", "D2": "=x", "B8": "Calling Name"})
    e = find_epf_cell(ext, ext, "D8", "Labour Detail", "H", (3, 502))
    assert e["cell"] == "D1" and e["now"] is None and not e["ok"] and "$D$8" in e["fix"]
    # already looked up (any spacing): fine, nothing to fix
    good = grid(10, 10, {"B1": "EPF No.", "G1": LOOKUP.replace(",", ", "), "B8": "Calling Name"})
    assert find_epf_cell(good, good, "E8", "Labour Detail", "H", (3, 502))["ok"] is True
    # a number typed in by hand does not change with the worker: not fine
    typed = grid(10, 10, {"B1": "EPF No:", "G1": 1234, "B8": "Calling Name"})
    assert find_epf_cell(typed, typed, "E8", "Labour Detail", "H", (3, 502))["ok"] is False
    # no "EPF No." label: nothing to check
    assert find_epf_cell(grid(5, 5, {"B1": "Name"}), grid(5, 5, {}), "E8", "Labour Detail", "H", (3, 502)) is None


def test_epf_fixed_on_that_card_only_and_undone(small_snapshot, tmp_path):
    from app.audit.backups import BackupManager
    from app.audit.store import AuditStore
    from app.excel.fake_adapter import FakeWorkbook
    from app.service import EntryService

    fake = FakeWorkbook(small_snapshot)
    cards = {  # made-up cards as in the workbook seen: (formulas by cell)
        "Time Card (Internal)": {"B1": "EPF No.", "G1": "=E8", "B2": "NIC No.", "D2": "=x",
                                 "B8": "Calling Name", "E8": "AAA-01"},
        "Time Card (External)": {"B1": "EPF No.", "B2": "NIC No.", "D2": "=x", "B8": "Calling Name"},
        "Time Card (Other)": {"B1": "EPF No.", "G1": LOOKUP, "B8": "Calling Name"},
    }  # fmt: skip
    writes = []
    fake.all_sheet_names = lambda: ["Labour Detail", "1", *cards]
    fake.card_block = lambda s: (grid(10, 10, cards[s]), grid(10, 10, cards[s]))
    fake.calling_name_cell = lambda s: (find_input_cell(*fake.card_block(s)) or "D8", None)

    def set_formula(sheet, cell, formula):
        writes.append((sheet, cell, formula))
        if formula:
            cards[sheet][cell] = formula
        else:
            cards[sheet].pop(cell, None)
        return formula or None

    fake.set_formula = set_formula
    cfg = Config(month="2026-10")
    app = create_app(cfg, service_factory=lambda c: EntryService(lambda: fake, c, AuditStore(), BackupManager(tmp_path / "b")))
    with TestClient(app) as c:
        listed = {s["sheet"]: s for s in c.get("/api/timecards").json()}
        assert listed["Time Card (Internal)"]["epf"] == {"cell": "G1", "now": "=E8", "ok": False, "fix": LOOKUP}
        assert listed["Time Card (External)"]["epf"]["cell"] == "D1"
        assert listed["Time Card (Other)"]["epf"]["ok"] is True
        r = c.post("/api/timecards/epf", json={"sheet": "Time Card (Internal)", "cell": "E8"}).json()
        assert r == {"sheet": "Time Card (Internal)", "cell": "G1", "before": "=E8", "now": LOOKUP}
        assert writes == [("Time Card (Internal)", "G1", LOOKUP)]  # one cell of that card, nothing else
        assert c.get("/api/timecards").json()[0]["epf"]["ok"] is True
        # a card that is fine is not written to
        c.post("/api/timecards/epf", json={"sheet": "Time Card (Other)", "cell": "E8"})
        assert len(writes) == 1
        # undo: back as it was
        c.post("/api/timecards/epf", json={"sheet": "Time Card (Internal)", "cell": "E8", "undo": r})
        assert cards["Time Card (Internal)"]["G1"] == "=E8"
        # never a day sheet, never another cell
        assert c.post("/api/timecards/epf", json={"sheet": "1", "cell": "E8"}).status_code == 422
        bad = {**r, "cell": "A1"}
        assert c.post("/api/timecards/epf", json={"sheet": "Time Card (Internal)", "cell": "E8", "undo": bad}).status_code == 422


def _card_book(small_snapshot, cards, writes):
    """A live workbook (stand-in) whose time cards are ``cards`` (formulas by cell)."""
    from app.excel.fake_adapter import FakeWorkbook

    fake = FakeWorkbook(small_snapshot)
    fake.all_sheet_names = lambda: ["Labour Detail", "1", *cards]
    fake.card_block = lambda s: (grid(10, 10, cards[s]), grid(10, 10, cards[s]))
    fake.calling_name_cell = lambda s: (find_input_cell(*fake.card_block(s)) or "D8", None)

    def set_formula(sheet, cell, formula):
        writes.append((id(cards), sheet, cell, formula))
        if formula:
            cards[sheet][cell] = formula
        else:
            cards[sheet].pop(cell, None)
        return formula or None

    fake.set_formula = set_formula
    return fake


def test_epf_checked_and_fixed_in_every_open_workbook(small_snapshot, tmp_path):
    from app.api.setup import Book
    from app.audit.backups import BackupManager
    from app.audit.store import AuditStore
    from app.service import EntryService

    writes = []
    company = {  # like the workbook seen: both cards wrong
        "Time Card (Internal)": {"B1": "EPF No.", "G1": "=E8", "B2": "NIC No.", "D2": "=x",
                                 "B8": "Calling Name", "E8": "AAA-01"},
        "Time Card (External)": {"B1": "EPF No.", "B2": "NIC No.", "D2": "=x", "B8": "Calling Name"},
    }  # fmt: skip
    supply = {"Time Card (Internal)": {"B1": "EPF No.", "G1": LOOKUP, "B8": "Calling Name"}}  # right
    cfg = Config(month="2026-10")

    def service(cards):
        fake = _card_book(small_snapshot, cards, writes)
        return EntryService(lambda: fake, cfg, AuditStore(), BackupManager(tmp_path / "b"))

    app = create_app(cfg)
    with TestClient(app) as c:
        books = app.state.session.books
        books["Company.xlsb"] = Book("Company.xlsb", None, "live", service(company))
        books["Supply.xlsb"] = Book("Supply.xlsb", None, "live", service(supply))
        listed = {b["workbook"]: b for b in c.get("/api/timecards/epf/all").json()}
        comp = {s["sheet"]: s["epf"] for s in listed["Company.xlsb"]["sheets"]}
        assert comp["Time Card (Internal)"]["ok"] is False and comp["Time Card (External)"]["cell"] == "D1"
        assert listed["Supply.xlsb"]["sheets"][0]["epf"]["ok"] is True
        # fix every flagged card, each in its own workbook
        items = [{"workbook": "Company.xlsb", "sheet": "Time Card (Internal)", "cell": "E8"},
                 {"workbook": "Company.xlsb", "sheet": "Time Card (External)", "cell": "D8"},
                 {"workbook": "Gone.xlsb", "sheet": "Time Card (Internal)", "cell": "E8"}]  # fmt: skip
        res = c.post("/api/timecards/epf/all", json={"items": items}).json()
        assert [r["fixed"]["cell"] if r["fixed"] else r["error"] for r in res] == ["G1", "D1", "Not open in the tool."]
        assert company["Time Card (External)"]["D1"] == LOOKUP.replace("$E$8", "$D$8")
        assert [w[1:3] for w in writes] == [("Time Card (Internal)", "G1"), ("Time Card (External)", "D1")]
        assert all(w[0] == id(company) for w in writes)  # Supply's card (right already) untouched
        listed = {b["workbook"]: b for b in c.get("/api/timecards/epf/all").json()}
        assert all(s["epf"]["ok"] for b in listed.values() for s in b["sheets"])
        # undo all: back as they were
        undo = [{**i, "undo": r["fixed"]} for i, r in zip(items[:2], res[:2], strict=True)]
        assert all(r["error"] is None for r in c.post("/api/timecards/epf/all", json={"items": undo}).json())
        assert company["Time Card (Internal)"]["G1"] == "=E8" and "D1" not in company["Time Card (External)"]


# --- one run over every open workbook ---------------------------------------------------------


def two_books_app(small_snapshot, tmp_path):
    app = create_app(Config(month="2026-10", backups={"dir": tmp_path / "b"}))
    for name in ("Labour Entry Sheet October 2026 - A.json", "Labour Entry Sheet October 2026 - B.json"):
        path = save_snapshot(small_snapshot, tmp_path / name)
        setup_api.choose(app, path, path.name, practice=True, real_file=False)
    return app


def test_print_all_workbooks_each_from_its_own_card(small_snapshot, tmp_path):
    app = two_books_app(small_snapshot, tmp_path)
    a, b = "Labour Entry Sheet October 2026 - A.json", "Labour Entry Sheet October 2026 - B.json"
    with TestClient(app) as c:
        books = app.state.session.books
        parts = [{"workbook": a, "sheet": "Time Card (Internal)", "cell": "E8", "names": ["INB-01", "INC-02"]},
                 {"workbook": b, "sheet": "Time Card (External)", "cell": "D8", "names": ["INH-03"]}]  # fmt: skip
        job = c.post("/api/timecards/print-all", json={"parts": parts, "user": "Clerk", "copies": 2}).json()
        assert job["running"] and job["total"] == 3 and job["workbooks"] == 2 and job["practice"]
        job = wait_done(c)
        assert job["printed"] == ["INB-01", "INC-02", "INH-03"] and job["error"] is None
        assert books[a].service.workbook.printed == [("Time Card (Internal)", "INB-01", 2), ("Time Card (Internal)", "INC-02", 2)]
        assert books[b].service.workbook.printed == [("Time Card (External)", "INH-03", 2)]
        # refused before anything prints: a name not in that workbook, a day sheet, a closed workbook
        bad = [{**parts[0], "names": ["XYZ-99"]}]
        r = c.post("/api/timecards/print-all", json={"parts": bad, "user": "Clerk"})
        assert r.status_code == 422 and "XYZ-99" in r.json()["detail"]
        r = c.post("/api/timecards/print-all", json={"parts": [{**parts[0], "sheet": "1"}], "user": "Clerk"})
        assert r.status_code == 422 and "not a time card sheet" in r.json()["detail"]
        r = c.post("/api/timecards/print-all", json={"parts": [{**parts[0], "workbook": "Gone.xlsb"}], "user": "Clerk"})
        assert r.status_code == 409


def test_print_all_stops_and_continues_across_workbooks(small_snapshot, tmp_path):
    app = two_books_app(small_snapshot, tmp_path)
    a, b = "Labour Entry Sheet October 2026 - A.json", "Labour Entry Sheet October 2026 - B.json"
    with TestClient(app) as c:
        books = app.state.session.books
        first = ["INB-01", "INC-02", "INH-03", "INB-01 CH"] * 2
        parts = [{"workbook": a, "sheet": "Time Card (Internal)", "cell": "E8", "names": first},
                 {"workbook": b, "sheet": "Time Card (Internal)", "cell": "E8", "names": ["INB-01", "INC-02"]}]  # fmt: skip
        c.post("/api/timecards/print-all", json={"parts": parts, "user": "Clerk"})
        time.sleep(0.2)
        c.post("/api/timecards/stop")
        job = wait_done(c)
        assert job["stopped"] and 0 < job["done"] < len(first)
        assert job["left"] == first[job["done"]:] + ["INB-01", "INC-02"]  # the rest of A, then B
        c.post("/api/timecards/resume")
        job = wait_done(c)
        assert job["done"] == job["total"] == 10 and job["left"] == [] and job["error"] is None
        assert [n for _, n, _ in books[a].service.workbook.printed] == first  # each card once
        assert [n for _, n, _ in books[b].service.workbook.printed] == ["INB-01", "INC-02"]


# --- the EPF No. typed in by the tool on each card while printing ------------------------------


def test_print_fills_in_each_workers_epf_no(small_snapshot, tmp_path):
    from app.service import epf_text

    assert epf_text(1234.0) == "1234" and epf_text(" E-77 ") == "E-77" and epf_text(None) == ""
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        body = {"sheet": "Time Card (Internal)", "cell": "E8", "epf_cell": "G1",
                "names": ["INC-02", "INB-01"], "user": "Clerk"}  # fmt: skip
        c.post("/api/timecards/print", json=body)
        job = wait_done(c)
        assert job["error"] is None and job["epf_filled"] == 2 and job["no_epf"] == ["INB-01"]
        fake = app.state.service.workbook
        assert fake.card_extras == [("Time Card (Internal)", "INC-02", {"G1": "E-77"}),
                                    ("Time Card (Internal)", "INB-01", {"G1": None})]  # fmt: skip
        # without it: nothing else written
        fake.card_extras.clear()
        c.post("/api/timecards/print", json={**body, "epf_cell": None})
        assert wait_done(c)["epf_filled"] == 0 and fake.card_extras == []
        # never the calling name cell, never a day sheet
        assert c.post("/api/timecards/print", json={**body, "epf_cell": "E8"}).status_code == 422
        assert c.post("/api/timecards/print", json={**body, "epf_cell": "G1:H2"}).status_code == 422


def test_print_epf_only_into_the_cards_epf_cell_and_put_back(small_snapshot, tmp_path):
    """Live workbook (stand-in): only the cell beside "EPF No." may be filled in, and the card's
    own formula there is put back when the run ends."""
    from app.audit.backups import BackupManager
    from app.audit.store import AuditStore
    from app.service import EntryService

    writes = []
    cards = {"Time Card (Internal)": {"B1": "EPF No.", "G1": "=E8", "B2": "NIC No.", "D2": "=x",
                                      "B8": "Calling Name", "E8": "INB-01"}}  # fmt: skip
    fake = _card_book(small_snapshot, cards, writes)
    fake.cell_formula = lambda s, cell: cards[s].get(cell)
    real_read = fake.read_range
    fake.read_range = lambda s, rng: [[cards[s].get(rng.split(":")[0])]] if s in cards else real_read(s, rng)
    cfg = Config(month="2026-10")
    app = create_app(cfg, service_factory=lambda conf: EntryService(lambda: fake, conf, AuditStore(), BackupManager(tmp_path / "b")))
    with TestClient(app) as c:
        body = {"sheet": "Time Card (Internal)", "cell": "E8", "names": ["INC-02"], "user": "Clerk"}
        r = c.post("/api/timecards/print", json={**body, "epf_cell": "D1"})
        assert r.status_code == 422 and "not the EPF No. cell" in r.json()["detail"]
        c.post("/api/timecards/print", json={**body, "epf_cell": "G1"})
        job = wait_done(c)
        assert job["error"] is None and job["epf_filled"] == 1
        assert fake.card_extras == [("Time Card (Internal)", "INC-02", {"G1": "E-77"})]
        assert [w[1:] for w in writes] == [("Time Card (Internal)", "G1", "=E8")]  # put back
