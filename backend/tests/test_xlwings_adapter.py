"""The xlwings adapter's logic, against a stand-in for xlwings' Book (no Excel on Linux/CI).

What only real Excel can show (protection, recalculation, SaveCopyAs, timing) is checked by
``scripts/excel_smoke.py`` on Windows.
"""

import datetime as dt

import pytest

from app.config import Config
from app.domain.writes import RangeWrite
from app.excel import xlwings_adapter as xa
from app.excel.adapter import NotConnectedError, ProtectionError, WorkbookBusyError, WorkbookError
from app.excel.fake_adapter import FakeWorkbook


class ComError(Exception):
    """Shaped like pywintypes.com_error: args = (hresult, text, excepinfo, argerror)."""

    def __init__(self, hresult, text=""):
        super().__init__(hresult, text, None, None)
        self.hresult = hresult


# --- pure helpers -------------------------------------------------------------------------------


def test_clean_value():
    assert xa.clean_value(None) is None and xa.clean_value("") is None
    assert xa.clean_value(7) == 7.0 and isinstance(xa.clean_value(7), float)
    assert xa.clean_value(True) is True and xa.clean_value("#N/A") == "#N/A"
    assert xa.clean_value(dt.datetime(2026, 10, 1)) == 46296.0  # F3 as pyxlsb returns it
    assert xa.clean_value(dt.datetime(2026, 10, 1, 12)) == 46296.5
    assert xa.clean_value(dt.date(2026, 10, 1)) == 46296.0


def test_grid_from_rows():
    assert xa.grid_from_rows([[None, "a"], [3, ""]], first_row=9) == {(9, 2): "a", (10, 1): 3.0}


def test_match_books():
    names = [
        "Labour Entry Sheet October 2026 - INDIAN (2).xlsb",
        "Book1",
        "labour entry sheet x - indian.xlsb",
    ]
    assert xa.match_books(names, "Labour Entry Sheet * - INDIAN*.xlsb") == [names[0], names[2]]


def test_retry_busy_backs_off_then_succeeds():
    calls, sleeps, now = [], [], [0.0]

    def fn():
        calls.append(1)
        if len(calls) < 4:
            raise ComError(xa.RPC_E_CALL_REJECTED)
        return "ok"

    def sleep(s):
        sleeps.append(s)
        now[0] += s

    assert xa.retry_busy(fn, 10, sleep=sleep, clock=lambda: now[0]) == "ok"
    assert sleeps == [0.1, 0.2, 0.4]


def test_retry_busy_gives_up_and_passes_other_errors():
    now = [0.0]

    def busy():
        raise ComError(xa.VBA_E_IGNORE)

    def sleep(s):
        now[0] += s

    with pytest.raises(ComError):
        xa.retry_busy(busy, 2, sleep=sleep, clock=lambda: now[0])
    assert now[0] <= 2
    with pytest.raises(ValueError):
        xa.retry_busy(lambda: (_ for _ in ()).throw(ValueError()), 10, sleep=sleep)


def test_translate_com_error():
    assert isinstance(xa.translate_com_error(ComError(xa.RPC_E_CALL_REJECTED)), WorkbookBusyError)
    assert isinstance(xa.translate_com_error(ComError(-2147023174)), NotConnectedError)
    err = xa.translate_com_error(ComError(-2146827284, "The cell is on a protected sheet."))
    assert isinstance(err, ProtectionError)
    assert type(xa.translate_com_error(ComError(-1, "boom"))) is WorkbookError


def test_connect_without_xlwings_is_a_clear_error(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_xlwings(name, *a, **kw):
        if name == "xlwings":
            raise ImportError("No module named 'xlwings'")
        return real_import(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", no_xlwings)
    with pytest.raises(NotConnectedError, match="not available"):
        xa.connect(Config(month="2026-10"))


# --- the adapter against a stand-in Book --------------------------------------------------------


class Range:
    def __init__(self, sheet, address):
        self.sheet, self.address, self._opts = sheet, address, {}

    def options(self, **opts):
        self._opts = opts
        return self

    @property
    def value(self):
        app = self.sheet.book.app
        if app.busy:
            app.busy -= 1
            raise ComError(xa.RPC_E_CALL_REJECTED)
        assert self._opts == {"ndim": 2, "err_to_str": True}
        return self.sheet.book.fake.read_range(self.sheet.name, self.address)

    @value.setter
    def value(self, values):
        app = self.sheet.book.app
        app.log.append((self.address, app.calculation, app.screen_updating))
        self.sheet.book.fake.write_ranges(
            [RangeWrite(sheet=self.sheet.name, address=self.address, values=values)]
        )


class Sheet:
    def __init__(self, book, name):
        self.book, self.name = book, name

    def range(self, address):
        return Range(self, address)

    @property
    def used_range(self):
        last = max(r for r, _ in self.book.fake.master_grid)
        return type("Used", (), {"last_cell": type("Cell", (), {"row": last})()})()


class App:
    def __init__(self):
        self.calculation, self.screen_updating = "automatic", True
        self.busy, self.log, self.calculated = 0, [], 0

    def calculate(self):
        self.calculated += 1


class Book:
    def __init__(self, fake):
        self.fake, self.app, self.name = fake, App(), fake.name
        self.fullname = f"C:\\Labour\\{fake.name}"  # saved to a file (a recovered copy has none)
        self.saved, self.copies = 0, []
        self.api = type("Api", (), {"SaveCopyAs": lambda _, p: self.copies.append(p)})()

    @property
    def sheets(self):
        book = self

        class Sheets:
            def __getitem__(self, name):
                if name != book.fake.template.master_sheet and name not in book.fake.grids:
                    raise ComError(-2147352565, "Invalid index.")
                return Sheet(book, name)

        return Sheets()

    def save(self):
        self.saved += 1


@pytest.fixture
def book(small_snapshot):
    return Book(FakeWorkbook(small_snapshot))


@pytest.fixture
def wb(book):
    return xa.XlwingsWorkbook(book, book.fake.template, busy_timeout=1)


def test_reads_build_the_same_models(wb, book):
    assert wb.name == book.fake.name
    assert wb.read_master() == book.fake.read_master()
    assert wb.read_day("1") == book.fake.read_day("1")
    with pytest.raises(KeyError):
        wb.read_day("32")


def test_write_batch_pauses_and_restores_calculation(wb, book):
    writes = [RangeWrite(sheet="1", address="G16:H16", values=[[7.0, 19.0]]),
              RangeWrite(sheet="1", address="J16:K16", values=[["03-11-00-00", 11.0]])]  # fmt: skip
    wb.write_ranges(writes)
    assert book.app.log == [("G16:H16", "manual", False), ("J16:K16", "manual", False)]
    assert (book.app.calculation, book.app.screen_updating, book.app.calculated) == (
        "automatic", True, 1,
    )  # fmt: skip
    assert wb.read_range("1", "E16:E16") == [[11.0]]


def test_write_failure_still_restores_calculation(wb, book):
    with pytest.raises(ProtectionError):
        wb.write_ranges([RangeWrite(sheet="1", address="I16", values=[["x"]])])
    assert (book.app.calculation, book.app.screen_updating) == ("automatic", True)


def test_busy_reads_are_retried(wb, book):
    book.app.busy = 2
    assert wb.read_range("1", "G9:H9") == [[7.0, 19.0]]
    book.app.busy = 1000
    with pytest.raises(WorkbookBusyError, match="Finish editing"):
        wb.read_range("1", "G9:H9")


def test_save_and_copy(wb, book, tmp_path):
    wb.save()
    wb.save_copy(tmp_path / "b" / "copy.xlsb")
    assert book.saved == 1 and book.copies == [str((tmp_path / "b" / "copy.xlsb").resolve())]


def test_calculation_restore_failure_is_reported(wb, book):
    class StuckApp(App):
        def __setattr__(self, name, value):
            if name == "calculation" and value == "automatic" and getattr(self, "stuck", False):
                raise ComError(-1, "refused")
            super().__setattr__(name, value)

    book.app = StuckApp()
    book.app.stuck = True
    with pytest.raises(WorkbookError, match="Calculation Options > Automatic"):
        wb.write_ranges([RangeWrite(sheet="1", address="G16:H16", values=[[7.0, 19.0]])])
    assert book.app.screen_updating is True and book.app.calculated == 1  # the rest still ran
    assert book.fake.read_range("1", "G16:H16") == [[7.0, 19.0]]  # and the data is in


def test_master_read_is_capped(wb, book, monkeypatch):
    seen = []
    real = wb.read_range
    monkeypatch.setattr(
        wb, "read_range", lambda sheet, address: seen.append(address) or real(sheet, address)
    )
    huge = type("U", (), {"last_cell": type("C", (), {"row": 1048576})()})()
    monkeypatch.setattr(Sheet, "used_range", property(lambda self: huge))  # restored afterwards
    wb.read_master()
    assert seen == ["A1:N1002"]  # 502 worker rows + 500 margin, not a million


# --- attaching to the workbook chosen on the start page --------------------------------------


def _fake_xlwings(monkeypatch, open_names, opened):
    import sys
    import types

    def book(name):
        return types.SimpleNamespace(name=name)

    apps = [types.SimpleNamespace(books=[book(n) for n in open_names])]
    module = types.SimpleNamespace(apps=apps, Book=lambda p: opened.append(p) or book(p))
    monkeypatch.setitem(sys.modules, "xlwings", module)


def test_connect_named(monkeypatch, tmp_path):
    cfg = Config(month="2026-10")
    opened = []
    _fake_xlwings(monkeypatch, ["Book1", "Labour October 2026.xlsb"], opened)
    wb = xa.connect_named("labour october 2026.xlsb", None, cfg)  # case-insensitive, like Windows
    assert wb.book.name == "Labour October 2026.xlsb" and opened == []
    assert xa.open_workbook_names() == ["Book1", "Labour October 2026.xlsb"]

    with pytest.raises(NotConnectedError, match="not open in Excel"):
        xa.connect_named("Other.xlsb", None, cfg)
    with pytest.raises(NotConnectedError, match="not open in Excel"):
        xa.connect_named("Other.xlsb", tmp_path / "missing.xlsb", cfg)
    path = tmp_path / "Other.xlsb"
    path.write_bytes(b"x")
    xa.connect_named("Other.xlsb", path, cfg)  # browsed to it: Excel opens it
    assert opened == [str(path.resolve())]

    _fake_xlwings(monkeypatch, ["A.xlsb", "a.xlsb"], opened)
    with pytest.raises(NotConnectedError, match="open twice"):
        xa.connect_named("A.xlsb", None, cfg)


# --- time cards -----------------------------------------------------------------------------------


def test_print_card_writes_recalculates_then_prints():
    import types

    calls = []

    class CardRange:
        def __init__(self, address):
            self.address = address

        def options(self, **kw):
            return self

        @property
        def value(self):
            if self.address == "A1:L60":
                rows = [[None] * 12 for _ in range(60)]
                rows[7][1], rows[7][4] = "Calling Name", "INS-01"
                return rows
            return "INS-01"

        @value.setter
        def value(self, v):
            calls.append(("write", self.address, v))

        @property
        def formula(self):
            rows = [[""] * 12 for _ in range(60)]
            rows[4][4] = "=VLOOKUP($E$8,'Labour Detail'!A:H,2,0)"
            return rows

    printer = types.SimpleNamespace(PrintOut=lambda **kw: calls.append(("print", kw)))
    sheet = types.SimpleNamespace(range=CardRange, name="Time Card (Internal)", api=printer)
    app = types.SimpleNamespace(calculate=lambda: calls.append(("calculate",)))
    book = types.SimpleNamespace(name="wb.xlsb", sheets={"Time Card (Internal)": sheet}, app=app)
    wb = xa.XlwingsWorkbook(book, Config(month="2026-10").template)
    assert wb.calling_name_cell("Time Card (Internal)") == ("E8", "INS-01")
    wb.print_card("Time Card (Internal)", "E8", "INB-05", copies=2)
    assert calls == [("write", "E8", "INB-05"), ("calculate",), ("print", {"Copies": 2})]


def test_excel_refused_is_explained():
    # The error from the time cards tab: DISP_E_EXCEPTION carrying Excel's 0x800A03EC.
    refused = ComError(-2147352567, "Exception occurred.")
    refused.args = (-2147352567, "Exception occurred.", (0, None, None, None, 0, -2146827284), None)
    err = xa.translate_com_error(refused)
    assert type(err) is WorkbookError and "protected" in str(err) and "2146827284" not in str(err)
    locked = ComError(-2147352567, "Exception occurred.")
    message = "The cell you're trying to change is on a protected sheet."
    info = (0, "Microsoft Excel", message, None, 0, -2146827284)
    locked.args = (-2147352567, "Exception occurred.", info, None)
    assert isinstance(xa.translate_com_error(locked), ProtectionError)


def test_time_card_on_a_protected_sheet():
    """Excel refuses to show hidden formulas on a protected sheet: the cell is found by labels,
    and a locked input cell gives instructions instead of a code."""
    import types

    def refused():
        e = ComError(-2147352567, "Exception occurred.")
        e.args = (-2147352567, "Exception occurred.", (0, None, None, None, 0, -2146827284), None)
        return e

    class CardRange:
        def __init__(self, address):
            self.address = address

        def options(self, **kw):
            return self

        @property
        def value(self):
            if self.address == "A1:L60":
                rows = [[None] * 12 for _ in range(60)]
                rows[7][1], rows[7][2], rows[7][4], rows[7][6] = (
                    "Calling Name", "Calling Name", "INS-01", "Employee Code")  # fmt: skip
                return rows
            return "INS-01"

        @value.setter
        def value(self, v):
            raise refused()  # E8 locked on a protected sheet

        @property
        def formula(self):
            raise refused()  # hidden formulas on a protected sheet

    sheet = types.SimpleNamespace(range=CardRange, name="Time Card (Internal)", api=None)
    book = types.SimpleNamespace(name="wb.xlsb", sheets={"Time Card (Internal)": sheet}, app=None)
    wb = xa.XlwingsWorkbook(book, Config(month="2026-10").template, busy_timeout=0)
    assert wb.calling_name_cell("Time Card (Internal)") == ("E8", "INS-01")
    with pytest.raises(WorkbookError, match="unlock E8"):
        wb.print_card("Time Card (Internal)", "E8", "INB-05")


# --- reading only the rows that can hold a worker -------------------------------------------


class _Range:
    def __init__(self, sheet, address):
        self.sheet, self.address = sheet, address

    def options(self, **_):
        return self

    @property
    def value(self):
        from app.excel.refs import parse_range

        self.sheet.reads.append(self.address)
        (r1, c1), (r2, c2) = parse_range(self.address)
        return [
            [self.sheet.cells.get((r, c)) for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)
        ]


class _Sheet:
    def __init__(self, cells, last_row):
        self.cells, self.reads = cells, []
        self.used_range = type("U", (), {"last_cell": type("C", (), {"row": last_row})()})()

    def range(self, address):
        return _Range(self, address)


class _Book:
    name = "Labour Entry Sheet October 2026 - DEMO.xlsb"

    def __init__(self, sheets):
        self.sheets = sheets


def test_day_reads_stop_after_the_last_worker():
    from app.config import TemplateConfig
    from app.excel.xlwings_adapter import BLOCK_MARGIN, XlwingsWorkbook

    t = TemplateConfig()
    master = _Sheet({(3, 1): "INB-01", (4, 1): "INB-02", (5, 1): "INC-03"}, last_row=6)
    day = _Sheet({(9, 1): "INB-01", (9, 7): 7.0, (9, 8): 19.0, (16, 1): "INB-02"}, last_row=3508)
    wb = XlwingsWorkbook(_Book({"Labour Detail": master, "1": day}), t)

    wb.read_day("1")  # Labour Detail not read yet: the whole sheet
    assert day.reads[-1].endswith(str(t.last_block_row))
    wb.read_master()  # three workers -> blocks 0..2, plus a margin
    d = wb.read_day("1")
    last = t.block_row(3 + BLOCK_MARGIN - 1) + t.block_size - 1
    assert day.reads[-1] == f"A1:R{last}" and last < 200
    assert [e.calling_name for e in d.entries] == ["INB-01"]  # same result, a fraction of the rows
    assert d.block_names[:2] == ["INB-01", "INB-02"]


# --- staying connected while Excel prints ---------------------------------------------------


def test_transient_call_failure_is_retried_but_not_for_prints():
    now, slept = [0.0], []

    def sleep(s):
        slept.append(s)
        now[0] += s

    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ComError(xa.RPC_S_CALL_FAILED)
        return "ok"

    assert xa.retry_busy(flaky, 10, sleep=sleep, clock=lambda: now[0]) == "ok"
    calls.clear()
    with pytest.raises(ComError):  # a print is never repeated after a failed-looking call
        xa.retry_busy(flaky, 10, sleep=sleep, clock=lambda: now[0], transient=False)
    assert len(calls) == 1
    assert isinstance(xa.translate_com_error(ComError(xa.RPC_S_CALL_FAILED)), NotConnectedError)


def test_connect_waits_for_a_busy_excel(monkeypatch):
    import sys
    import types

    tries = []

    class Apps:
        def __iter__(self):
            tries.append(1)
            if len(tries) < 3:  # printing: Excel turns the first calls away
                raise ComError(xa.RPC_E_CALL_REJECTED)
            return iter([types.SimpleNamespace(books=[types.SimpleNamespace(name="Book.xlsb")])])

    monkeypatch.setitem(sys.modules, "xlwings", types.SimpleNamespace(apps=Apps()))
    monkeypatch.setattr(xa.time, "sleep", lambda s: None)
    wb = xa.connect_named("Book.xlsb", None, Config(month="2026-10"))
    assert wb.book.name == "Book.xlsb" and len(tries) == 3
    tries.clear()
    assert xa.open_workbook_names() == ["Book.xlsb"]


def test_print_waits_until_excel_is_ready_and_explains_a_stuck_printer(monkeypatch):
    import types

    monkeypatch.setattr(xa.time, "sleep", lambda s: None)
    ready = iter([False, False, True])
    printed = []

    class Rng:
        value = None

    class Api:  # Application.Ready: False while Excel is still printing
        @property
        def Ready(self):
            return next(ready)

    app = types.SimpleNamespace(calculate=lambda: None, api=Api())
    sheet = types.SimpleNamespace(range=lambda a: Rng(), name="Card", api=types.SimpleNamespace(
        PrintOut=lambda **kw: printed.append(kw)))  # fmt: skip
    book = types.SimpleNamespace(name="wb.xlsb", sheets={"Card": sheet}, app=app)
    wb = xa.XlwingsWorkbook(book, Config(month="2026-10").template)
    wb.print_card("Card", "E8", "INB-05")
    assert printed == [{"Copies": 1}]
    with pytest.raises(StopIteration):
        next(ready)  # it asked until Excel said ready

    def busy(**kw):
        raise ComError(xa.RPC_E_CALL_REJECTED)

    sheet.api.PrintOut = busy
    monkeypatch.setattr(xa, "PRINT_PATIENCE", 0.0)
    wb.busy_timeout = 0.0
    with pytest.raises(WorkbookBusyError, match="INB-05's card was not printed"):
        wb.print_card("Card", "E8", "INB-05")


def test_status_name_asks_excel_at_most_every_30_s(monkeypatch):
    from app.config import TemplateConfig
    from app.excel import xlwings_adapter as xa

    class Book:
        calls = 0

        @property
        def name(self):
            Book.calls += 1
            return "DEMO.xlsb"

    now = [100.0]
    monkeypatch.setattr(xa.time, "monotonic", lambda: now[0])
    wb = xa.XlwingsWorkbook(Book(), TemplateConfig())
    assert wb.status_name() == "DEMO.xlsb" and Book.calls == 1
    now[0] += 10
    assert wb.status_name() == "DEMO.xlsb" and Book.calls == 1  # the poll every 10 s: no call
    assert wb.name == "DEMO.xlsb" and Book.calls == 2  # real uses always ask
    now[0] += 31
    wb.status_name()
    assert Book.calls == 3


def test_member_not_found_is_excel_busy_and_unknown_interface_is_excel_gone():
    from app.excel import xlwings_adapter as xa
    from app.excel.adapter import NotConnectedError, WorkbookBusyError

    class Com(Exception):
        pass

    assert isinstance(xa.translate_com_error(Com(-2147352573, "Member not found.")), WorkbookBusyError)
    assert isinstance(xa.translate_com_error(Com(-2147023179, "The interface is unknown.")), NotConnectedError)


def test_a_workbook_never_saved_to_a_file_is_not_saved_somewhere_hidden(book):
    """Excel's recovered copy has no folder: xlwings would save it in the tool's own folder, where
    nobody looks (seen: nine days of work saved there). Refused, with what to do."""
    from app.excel.adapter import WorkbookError

    book.fullname = "Labour Entry Sheet November 2026 - Supply(AutoRecovered).xlsb"  # no folder
    wb = xa.XlwingsWorkbook(book, book.fake.template, busy_timeout=1)
    with pytest.raises(WorkbookError, match="never been saved to a file.*Save As"):
        wb.save()
    assert book.saved == 0


# --- an Excel that does not answer, and low memory (an office PC, 30 Nov: Excel closed while
# opening a fourth workbook, then answered "Unknown name" for over a minute) ----------------------


def test_unknown_name_and_unspecified_error_are_explained_and_retried(monkeypatch):
    for code in (xa.DISP_E_UNKNOWNNAME, xa.E_FAIL):
        err = xa.translate_com_error(ComError(code, "Unknown name."))
        assert isinstance(err, WorkbookBusyError) and "Document Recovery" in str(err)
    # retried (a starting Excel answers a moment later), within the timeout
    calls = []

    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise ComError(xa.DISP_E_UNKNOWNNAME)
        return "ok"

    assert xa.retry_busy(fn, 5.0, sleep=lambda s: None) == "ok" and len(calls) == 3


def _apps(monkeypatch, *apps, opened=None):
    import sys
    import types

    class App:
        def __init__(self, names):
            self.names = names

        @property
        def books(self):
            if isinstance(self.names, Exception):
                raise self.names
            return [types.SimpleNamespace(name=n) for n in self.names]

    def open_book(p):
        if opened is not None:
            opened.append(p)
        return types.SimpleNamespace(name=p)

    module = types.SimpleNamespace(apps=[App(a) for a in apps], Book=open_book)
    monkeypatch.setitem(sys.modules, "xlwings", module)
    monkeypatch.setattr(xa.time, "sleep", lambda s: None)


def test_one_excel_not_answering_does_not_hide_another(monkeypatch, tmp_path):
    cfg = Config(month="2026-10")
    cfg.excel.busy_timeout = 0.5
    starting = ComError(xa.DISP_E_UNKNOWNNAME, "Unknown name.")
    _apps(monkeypatch, starting, ["A.xlsb", "B.xlsb"])
    assert xa.open_workbook_names() == ["A.xlsb", "B.xlsb"]  # the answering Excel's books
    assert xa.connect_named("B.xlsb", None, cfg).book.name == "B.xlsb"
    # not among them: it may be in the Excel that does not answer, so it is never opened twice
    opened = []
    path = tmp_path / "C.xlsb"
    path.write_bytes(b"x")
    _apps(monkeypatch, starting, ["A.xlsb"], opened=opened)
    with pytest.raises(WorkbookBusyError, match="Document Recovery"):
        xa.connect_named("C.xlsb", path, cfg)
    assert opened == []
    # no Excel answering at all: explained, after the retries
    _apps(monkeypatch, starting)
    monkeypatch.setattr(xa, "LIST_WAIT", 0.3)
    with pytest.raises(WorkbookBusyError, match="not answering"):
        xa.open_workbook_names()


def test_low_memory_stops_opening_another_workbook_unless_asked(monkeypatch, tmp_path):
    from app import diag
    from app.excel.adapter import LowMemoryError

    cfg = Config(month="2026-10")
    path = tmp_path / "Fourth.xlsb"
    path.write_bytes(b"x")
    opened = []
    _apps(monkeypatch, ["A.xlsb", "B.xlsb", "C.xlsb"], opened=opened)
    monkeypatch.setattr(xa, "_LOW_MEMORY_OK", set())
    monkeypatch.setattr(diag, "memory_mb", lambda: (7939, 1324))  # as on the office PC
    with pytest.raises(LowMemoryError, match=r"Only 1\.3 GB of memory is free \(of 8 GB\)"):
        xa.connect_named("Fourth.xlsb", path, cfg)
    assert opened == []
    # an open workbook is only attached to: no warning
    assert xa.connect_named("A.xlsb", None, cfg).book.name == "A.xlsb"
    # "Open it anyway"
    xa.allow_low_memory("fourth.xlsb")
    xa.connect_named("Fourth.xlsb", path, cfg)
    assert opened == [str(path.resolve())]
    # enough memory: opened without asking
    opened.clear()
    monkeypatch.setattr(xa, "_LOW_MEMORY_OK", set())
    monkeypatch.setattr(diag, "memory_mb", lambda: (7939, 3000))
    xa.connect_named("Fourth.xlsb", path, cfg)
    assert opened == [str(path.resolve())]
