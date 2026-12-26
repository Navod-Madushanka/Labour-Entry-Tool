"""Printing time cards: finding the Calling Name cell, and the print job (practice mode)."""

import time

from fastapi.testclient import TestClient

from app.api import setup as setup_api
from app.config import Config
from app.excel.fake_adapter import save_snapshot
from app.main import create_app
from app.timecards import find_input_cell, time_card_sheets


from app.printsetup import PageSetup  # noqa: E402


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
                             "practice": True, "note": None}  # fmt: skip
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
        listed = {x["workbook"]: x for x in c.get("/api/timecards/all").json()}
        assert set(listed) == {a, b} and all(x["practice"] for x in listed.values())
        assert [s["sheet"] for s in listed[a]["sheets"]] == ["Time Card (Internal)", "Time Card (External)"]
        assert "epf" not in listed[a]["sheets"][0]  # no EPF check any more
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


# --- the printer, the card's page setup and the preview -----------------------------------------


def test_print_setup_preview_and_printer(small_snapshot, tmp_path):
    app = practice_app(small_snapshot, tmp_path)
    sheet = "Time Card (Internal)"
    with TestClient(app) as c:
        v = c.get("/api/timecards/setup", params={"sheet": sheet}).json()
        assert v["practice"] and v["printer"] == "Practice printer (nothing prints)"
        assert "Microsoft Print to PDF" in v["printers"]
        assert v["page"] == {"orientation": "portrait", "paper": "A4", "fit": "page", "zoom": 100,
                             "margins": "normal", "center_h": True, "center_v": False, "black_white": False,
                                 "shift_up_mm": 0.0}  # fmt: skip
        # the preview: a PDF of the card, A4 portrait
        r = c.post("/api/timecards/preview", json={"sheet": sheet, "cell": "E8", "name": "INC-02"})
        assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
        assert r.content.startswith(b"%PDF") and b"[0 0 595 842]" in r.content and b"INC-02" in r.content
        # landscape A5, black and white: saved, and the preview follows
        page = {**v["page"], "orientation": "landscape", "paper": "A5", "black_white": True}
        v = c.post("/api/timecards/setup", json={"sheet": sheet, "page": page}).json()
        assert v["page"]["orientation"] == "landscape" and v["page"]["paper"] == "A5"
        r = c.post("/api/timecards/preview", json={"sheet": sheet, "cell": "E8", "name": "INC-02", "tool_copy": False})
        assert b"[0 0 595 420]" in r.content and b"Black and white" in r.content
        # never a day sheet; never a name not in Labour Detail
        assert c.post("/api/timecards/setup", json={"sheet": "1", "page": page}).status_code == 422
        assert c.post("/api/timecards/preview", json={"sheet": sheet, "cell": "E8", "name": "XYZ-99"}).status_code == 422
        # printing to a chosen printer; Excel's own printer put back after
        body = {"sheet": sheet, "cell": "E8", "names": ["INB-01", "INC-02"], "user": "Clerk", "printer": "Microsoft Print to PDF"}
        c.post("/api/timecards/print", json=body)
        job = wait_done(c)
        fake = app.state.service.workbook
        assert job["error"] is None and fake.printed_on == ["Microsoft Print to PDF"] * 2
        assert fake.printer == "Practice printer (nothing prints)"
        assert c.post("/api/timecards/print", json={**body, "printer": "Nope"}).status_code == 422


def test_tool_copy_with_epf_on_external_card_only(small_snapshot, tmp_path):
    """The tool's copy is printed (not Excel's card); the EPF number from Labour Detail goes on the
    External card only, and the copies are closed when the run ends."""
    app = practice_app(small_snapshot, tmp_path)
    ext, inn = "Time Card (External)", "Time Card (Internal)"
    with TestClient(app) as c:
        fake = app.state.service.workbook
        assert c.get("/api/timecards/copy", params={"sheet": ext}).json() == {"epf_cell": "D1", "epf_default": True}
        assert c.get("/api/timecards/copy", params={"sheet": inn}).json()["epf_default"] is False
        # preview: the copy, with the EPF number on External only
        r = c.post("/api/timecards/preview", json={"sheet": ext, "cell": "E8", "name": "INC-02"})
        assert b"EPF No.: E-77" in r.content and b"tool's copy" in r.content
        assert r.headers["x-epf-cell"] == "D1" and r.headers["x-epf"] == "E-77"  # shown beside the preview
        r = c.post("/api/timecards/preview", json={"sheet": inn, "cell": "E8", "name": "INC-02"})
        assert b"EPF No." not in r.content and b"tool's copy" in r.content
        r = c.post("/api/timecards/preview", json={"sheet": inn, "cell": "E8", "name": "INC-02", "epf": True})
        assert b"EPF No.: E-77" in r.content
        r = c.post("/api/timecards/preview", json={"sheet": ext, "cell": "E8", "name": "INC-02", "tool_copy": False})
        assert b"Excel's print" in r.content
        assert sorted(fake.copies_open) == [ext, inn]
        assert c.post("/api/timecards/copy/close").status_code == 200 and fake.copies_open == []
        # a run: the copy is printed; a worker without an EPF number is reported
        body = {"sheet": ext, "cell": "E8", "names": ["INB-01", "INC-02"], "user": "Clerk"}
        c.post("/api/timecards/print", json=body)
        job = wait_done(c)
        assert job["error"] is None and job["tool_copy"] and job["no_epf"] == ["INB-01"]
        assert fake.copy_prints == [(ext, "INB-01", ""), (ext, "INC-02", "E-77")]
        assert fake.copies_open == []
        # Excel's card, as before
        c.post("/api/timecards/print", json={**body, "tool_copy": False})
        job = wait_done(c)
        assert job["no_epf"] == [] and len(fake.copy_prints) == 2 and len(fake.printed) == 4


def test_epf_value_cell():
    from app.timecards import epf_value_cell, wants_epf

    # the empty box in front of the label, in the NIC No. value's column; G1 (the calling name) never
    vals = [[None, "EPF No.", None, None, None, None, "INR-02"], [None, "NIC No.", None, "991234567V"]]
    assert epf_value_cell(vals, vals) == "D1"
    # no NIC No. line: the cell right after the label
    assert epf_value_cell([["EPF No.", None, "x"]], [[]]) == "B1"
    assert epf_value_cell([["Name", "x"]], [["Name", "x"]]) is None
    assert wants_epf("Time Card (External)") and not wants_epf("Time Card (Internal)")


class _Cell:
    def __init__(self, sheet, r, c):
        self.sheet, self.r, self.c = sheet, r, c

    @property
    def MergeArea(self):  # noqa: N802 (Excel's names)
        for (r, c, n) in self.sheet.merged:
            if r == self.r and c <= self.c < c + n:
                return type("M", (), {"Column": c, "Columns": type("C", (), {"Count": n})()})()
        return type("M", (), {"Column": self.c, "Columns": type("C", (), {"Count": 1})()})()

    @property
    def HasFormula(self):  # noqa: N802
        return (self.r, self.c) in self.sheet.formulas

    @property
    def Value2(self):  # noqa: N802
        return self.sheet.values.get((self.r, self.c))


class _Sheet:  # Excel's cells, as COM gives them (rows and columns from 1)
    def __init__(self, values, formulas=(), merged=()):
        self.values, self.formulas, self.merged = values, set(formulas), merged
        self.api = self

    def Cells(self, r, c):  # noqa: N802
        return _Cell(self, r, c)


def test_epf_cell_found_from_the_cells_not_what_they_show():
    """Laid out like the real cards: "EPF No." in B1:C1, the NIC No. lookup in D2 (a hidden formula,
    empty while the card shows no worker): the EPF box is D1 on both cards, also on Internal,
    whose G1 holds the calling name (left as Excel fills it)."""
    from app.excel.xlwings_adapter import XlwingsWorkbook

    block = [[None, "EPF No.", None, None], [None, "NIC No.", None, None]]
    ext = _Sheet({(1, 2): "EPF No.", (2, 2): "NIC No."}, formulas={(2, 4)}, merged=[(1, 2, 2), (2, 2, 2)])
    assert XlwingsWorkbook._epf_cell(ext, block) == ("D1", "D2")  # dressed like the NIC No. value
    inn = _Sheet({(1, 2): "EPF No.", (2, 2): "NIC No."}, formulas={(1, 7), (2, 4)}, merged=[(1, 2, 2), (2, 2, 2)])
    assert XlwingsWorkbook._epf_cell(inn, block) == ("D1", "D2")
    assert XlwingsWorkbook._epf_cell(inn, [["Name"]]) == (None, None)


def test_copy_values_keep_text_as_text():
    from app.excel.xlwings_adapter import _copy_value

    assert _copy_value("197502400844") == "'197502400844"  # not 1.98E+11
    assert _copy_value("0123") == "'0123" and _copy_value("Dec-26") == "'Dec-26"
    assert _copy_value("") is None and _copy_value(7.5) == 7.5 and _copy_value(None) is None
    assert _copy_value(-2146826246) == "#N/A"


def test_card_check():
    from app.cardcopy import card_mismatch, header_text, shows_name

    card = ((None, "EPF No.", None, None), (None, "NIC No.", None, "197502400844"), (7.0, 19.0, -2146826246, 1.5))
    same = ((None, "EPF No.", None, "E-77"), (None, "NIC No.", None, "197502400844"), (7.0, 19.0, -2146826246, 1.5))
    assert card_mismatch(card, same, "B1:E3", skip="E1") is None  # the EPF box aside
    assert card_mismatch(card, same, "B1:E3") == ("E1", "", "E-77")
    as_number = ((None, "EPF No.", None, None), (None, "NIC No.", None, 197502400844.0), card[2])
    assert card_mismatch(card, as_number, "B1:E3") == ("E2", "197502400844", "197502400844")
    wrong = (card[0], card[1], (7.0, 21.0, -2146826246, 1.5))
    assert card_mismatch(card, wrong, "B1:E3") == ("C3", "19", "21")
    text_copy = (card[0], card[1], (7.0, "19", -2146826246, 1.5))  # a text-formatted cell: same on paper
    assert card_mismatch(card, text_copy, "B1:E3") is None
    assert shows_name(7000.0, "7000") and shows_name("inr-02", "INR-02") and not shows_name(None, "INR-02")
    assert header_text("&L&F &A&RPage &P", "Labour Nov.xlsb", "C:\\Work") == "&LLabour Nov.xlsb &A&RPage &P"
    assert header_text("&Z&F", "A&B.xlsb", "C:\\W") == "C:\\W\\A&&B.xlsb"


def test_a_card_failing_the_check_is_not_printed(small_snapshot, tmp_path):
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        fake = app.state.service.workbook
        fake.copy_faults = {"INC-02"}
        body = {"sheet": "Time Card (External)", "cell": "E8", "names": ["INB-01", "INC-02", "INH-03"], "user": "Clerk"}
        c.post("/api/timecards/print", json=body)
        job = wait_done(c)
        assert job["printed"] == ["INB-01"] and job["left"] == ["INC-02", "INH-03"]
        assert "Check failed, INC-02 not printed" in job["error"] and fake.copies_open == []
        fake.copy_faults = set()  # Continue: from INC-02
        c.post("/api/timecards/resume")
        job = wait_done(c)
        assert job["error"] is None and job["printed"] == ["INB-01", "INC-02", "INH-03"]


def test_preview_leaves_no_file(small_snapshot, tmp_path, monkeypatch):
    """The preview's PDF is removed once read: no card is kept on the PC."""
    import tempfile

    from app.cardcopy import remove_folder

    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    app = practice_app(small_snapshot, tmp_path)
    with TestClient(app) as c:
        for copy in (True, False):
            r = c.post("/api/timecards/preview",
                       json={"sheet": "Time Card (External)", "cell": "E8", "name": "INC-02", "tool_copy": copy})  # fmt: skip
            assert r.status_code == 200
    assert list(temp.iterdir()) == []
    gone = tmp_path / "x"
    gone.mkdir()
    (gone / "card.pdf").write_bytes(b"%PDF")
    assert remove_folder(gone) and not gone.exists()


def test_the_tools_own_page_setup(small_snapshot, tmp_path):
    """The tool's copy: A4, fitted on one page, black and white until changed; kept in the tool
    (per workbook kind and card sheet), never written to Excel's card."""
    app = practice_app(small_snapshot, tmp_path)
    sheet = "Time Card (External)"
    with TestClient(app) as c:
        fake = app.state.service.workbook
        fake.page_setups[sheet] = PageSetup(paper="A5", fit="none", zoom=85, black_white=False)  # Excel's card
        v = c.get("/api/timecards/setup", params={"sheet": sheet, "tool_copy": True}).json()
        assert (v["page"]["paper"], v["page"]["fit"], v["page"]["black_white"]) == ("A4", "page", True)
        r = c.post("/api/timecards/preview", json={"sheet": sheet, "cell": "E8", "name": "INC-02"})
        assert b"[0 0 595 842]" in r.content and b"Black and white" in r.content
        assert r.headers["X-Card-Place"].startswith("top 21.2 mm, bottom 21.2 mm")  # measured: in the middle
        # changed in the preview: kept in the tool, Excel's card left as it is
        page = {**v["page"], "orientation": "landscape"}
        v = c.post("/api/timecards/setup", json={"sheet": sheet, "page": page, "tool_copy": True}).json()
        assert v["page"]["orientation"] == "landscape" and fake.page_setups[sheet].paper == "A5"
        assert c.get("/api/timecards/setup", params={"sheet": sheet, "tool_copy": True}).json()["page"]["orientation"] == "landscape"
        assert c.get("/api/timecards/setup", params={"sheet": sheet}).json()["page"]["paper"] == "A5"
        # a run uses it
        c.post("/api/timecards/print", json={"sheet": sheet, "cell": "E8", "names": ["INC-02"], "user": "Clerk"})
        wait_done(c)
        assert fake.copy_pages[sheet].orientation == "landscape" and fake.copy_pages[sheet].black_white
