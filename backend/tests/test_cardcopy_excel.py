"""The Excel side of the tool's card copy (app/excel/xlwings_adapter.py), run against a small
stand-in for Excel's COM objects: no Excel here, but every line of the copy, fill, check and close
runs (a mistake like a variable used before it is set shows up here, not on the user's PC).
Made-up data only."""

import copy as _copy
import re
from types import SimpleNamespace

import pytest

from app.cardcopy import CardCheckError
from app.config import TemplateConfig
from app.excel.refs import col_to_index, index_to_col
from app.excel.xlwings_adapter import XlwingsWorkbook


def _rc(a1: str) -> tuple[int, int]:
    m = re.fullmatch(r"([A-Z]+)(\d+)", a1)
    return int(m.group(2)), col_to_index(m.group(1))


class Rng:
    def __init__(self, sh, r1, c1, r2=None, c2=None):
        self.sh, self.r1, self.c1, self.r2, self.c2 = sh, r1, c1, r2 or r1, c2 or c1

    def _all(self):
        return [(r, c) for r in range(self.r1, self.r2 + 1) for c in range(self.c1, self.c2 + 1)]

    def _one(self, values):  # Excel: one value for the range, or None when they differ
        values = set(values)
        return values.pop() if len(values) == 1 else None

    @property
    def Font(self):  # noqa: N802
        return SimpleNamespace(Color=self._one(self.sh.fonts.get(k, 0) for k in self._all()), ColorIndex=None)

    @property
    def Interior(self):  # noqa: N802
        fills = [self.sh.fills.get(k) for k in self._all()]
        return SimpleNamespace(Pattern=-4142 if all(f is None for f in fills) else 1,
                               Color=self._one(16777215 if f is None else f for f in fills))  # fmt: skip

    def Borders(self, edge):  # noqa: N802
        rng, keys = self, [(r, c, edge if edge != 11 else 10) for r, c in self._all()]

        class B:
            Color = property(lambda b: rng._one(rng.sh.borders.get(k, (0, -4142))[0] for k in keys))
            LineStyle = property(lambda b: rng._one(rng.sh.borders.get(k, (0, -4142))[1] for k in keys))

            @LineStyle.setter
            def LineStyle(b, v):  # noqa: N802
                for k in keys:
                    rng.sh.borders[k] = (0, v)

        return B()

    Row = property(lambda s: s.r1)
    Column = property(lambda s: s.c1)
    Rows = property(lambda s: SimpleNamespace(Count=s.r2 - s.r1 + 1))
    Columns = property(lambda s: SimpleNamespace(Count=s.c2 - s.c1 + 1))
    Address = property(lambda s: f"${index_to_col(s.c1)}${s.r1}")
    HasFormula = property(lambda s: (s.r1, s.c1) in s.sh.formulas)

    @property
    def NumberFormat(self):  # noqa: N802
        return self.sh.formats.get((self.r1, self.c1), "General")

    @NumberFormat.setter
    def NumberFormat(self, v):  # noqa: N802
        self.sh.formats[(self.r1, self.c1)] = v

    @property
    def MergeCells(self):  # noqa: N802 (False: no merged cell in the range)
        hit = any(r1 <= self.r2 and r1 >= self.r1 and c <= self.c2 and c + n - 1 >= self.c1 for r1, c, n in self.sh.merged)
        return None if hit else False

    @property
    def MergeArea(self):  # noqa: N802
        for r, c, n in self.sh.merged:
            if r == self.r1 and c <= self.c1 < c + n:
                return Rng(self.sh, r, c, r, c + n - 1)
        return self

    def Cells(self, i, j):  # noqa: N802
        return Rng(self.sh, self.r1 + i - 1, self.c1 + j - 1)

    def _get(self, r, c):
        return self.sh.cells.get((r, c))

    def _put(self, r, c, v):
        if any(r == mr and mc < c < mc + n for mr, mc, n in self.sh.merged):
            self.sh.cells.pop((r, c), None)  # under a merged box: Excel keeps only the first cell's
            return
        if self.sh.protected and (r, c) != self.sh.unlocked:
            raise RuntimeError("The cell or chart you're trying to change is on a protected sheet.")
        if isinstance(v, str) and v.startswith("'"):
            v = v[1:]  # Excel's text prefix: not part of the value
        elif isinstance(v, str) and self.sh.formats.get((r, c)) != "@" and re.fullmatch(r"\d+", v):
            v = float(v)  # Excel turns number-like text into a number
        self.sh.cells[(r, c)] = v

    @property
    def Value2(self):  # noqa: N802
        if (self.r1, self.c1) == (self.r2, self.c2):
            return self._get(self.r1, self.c1)
        return tuple(tuple(self._get(r, c) for c in range(self.c1, self.c2 + 1)) for r in range(self.r1, self.r2 + 1))

    @Value2.setter
    def Value2(self, v):  # noqa: N802
        if not isinstance(v, tuple):
            v = ((v,),)
        for i, row in enumerate(v):
            for j, x in enumerate(row):
                self._put(self.r1 + i, self.c1 + j, x)

    value = Value2

    def Copy(self, dest):  # noqa: N802 (formats, merged cells; the values are written after)
        dest.sh.merged = list(self.sh.merged)
        for name in ("formats", "fonts", "fills", "borders"):
            getattr(dest.sh, name).update(getattr(self.sh, name))
        dest.sh.shapes = _copy.deepcopy(self.sh.shapes)  # pictures and drawn shapes come along


class Sheet:
    def __init__(self, name, book_api, protected=False, unlocked=None):
        self.Name, self.Parent = name, book_api
        self.cells, self.formulas, self.merged, self.formats = {}, set(), [], {}
        self.fonts, self.fills, self.borders = {}, {}, {}  # (r, c) -> colour; (r, c, edge) -> (colour, style)
        self.shapes: list = []

        self.protected, self.unlocked = protected, unlocked
        self.PageSetup = SimpleNamespace(PrintArea="", Orientation=1, PaperSize=9, Zoom=False, FitToPagesWide=1,
                                         FitToPagesTall=1, CenterFooter="&F &A", LeftHeader="",
                                         BlackAndWhite=False)  # fmt: skip
        self.printed = 0
        self.api = self

    @property
    def Shapes(self):  # noqa: N802
        sh = self
        return SimpleNamespace(Count=len(sh.shapes), Item=lambda i: sh.shapes[i - 1])

    def Range(self, a):  # noqa: N802
        a = a.replace("$", "")
        p = a.split(":")
        r1, c1 = _rc(p[0])
        r2, c2 = _rc(p[-1])
        return Rng(self, r1, c1, r2, c2)

    def Cells(self, r, c):  # noqa: N802
        return Rng(self, r, c)

    def Columns(self, i):  # noqa: N802
        return SimpleNamespace(ColumnWidth=10)

    def Rows(self, i):  # noqa: N802
        return SimpleNamespace(RowHeight=15)

    UsedRange = property(lambda s: SimpleNamespace(Address="$A$1:$I$12"))

    def range(self, a):  # xlwings
        rng = self.Range(a)
        rng.options = lambda **k: rng
        rng.formula = ()
        return rng

    def PrintOut(self, Copies=1):  # noqa: N802, N803
        self.printed += Copies

    def ExportAsFixedFormat(self, *a):  # noqa: N802
        open(a[1], "wb").write(b"%PDF-1.4 copy")


class Book:
    def __init__(self, name, app):
        self.name, self.app = name, app
        self.api = SimpleNamespace(Name=name, Path="" if name.startswith("Book") else "C:\\Work",
                                   Windows=lambda i: SimpleNamespace(Visible=True), closed=False)  # fmt: skip
        self.api.Close = lambda SaveChanges=False: setattr(self.api, "closed", True)  # noqa: N803
        self.sheets = {}


class App:
    def __init__(self):
        self.api = SimpleNamespace(PrintCommunication=True)
        self.books = SimpleNamespace(add=self._add)
        self.made = []
        self.on_calc = lambda: None

    def _add(self):
        nb = Book(f"Book{len(self.made) + 2}", self)
        s = Sheet("Sheet1", nb.api)
        nb.sheets = {0: s, "Sheet1": s}
        self.made.append(nb)
        return nb

    def calculate(self):
        self.on_calc()


def _card():
    """The External card's layout: EPF No. B1:C1 (nothing in front), NIC No. B2:C2, its value in D2
    (a hidden lookup formula), calling name in D8 (the one unlocked cell), G1 the calling name too."""
    app = App()
    book = Book("Labour Nov.xlsb", app)
    card = Sheet("Time Card (External)", book.api, protected=True, unlocked=(8, 4))
    card.cells.update({(1, 2): "EPF No.", (2, 2): "NIC No.", (8, 2): "Calling Name", (10, 2): 1.0})
    card.formulas = {(2, 4), (10, 3), (1, 7)}
    card.merged = [(1, 2, 2), (2, 2, 2), (6, 2, 2), (8, 2, 2)]
    card.cells.update({(6, 2): "Site", (6, 3): "Site"})  # a leftover value under the "Site" box (C6)
    card.PageSetup.PrintArea = "'Time Card (External)'!$B$1:$I$12"  # with the sheet's name
    # "Checked By" the company stopped using: white text with a white dotted line above it; and a
    # white heading on a dark fill (seen: kept)
    card.cells.update({(12, 8): "Checked By", (9, 7): "Total"})
    card.fonts.update({(12, 8): 16777215, (9, 7): 16777215})
    card.fills[(9, 7)] = 0x404040
    card.borders[(12, 8, 8)] = (16777215, -4118)

    def calc():
        name = card.cells.get((8, 4))
        card.cells[(2, 4)] = "197502400844"  # text: must not become 1.98E+11
        card.cells[(10, 3)] = 7.0
        card.cells[(1, 7)] = name

    app.on_calc = calc
    book.sheets = {card.Name: card}
    wb = XlwingsWorkbook(book, TemplateConfig(), busy_timeout=1)
    return wb, card, app


def test_copy_open_fill_check_print_close():
    wb, card, app = _card()
    copy = wb.card_copy_open(card.Name)
    assert copy.area == "B1:I12" and copy.epf_cell == "D1"  # not the card itself; the box in front of EPF No.
    dst = copy.dst
    assert {"C1", "C2", "C6", "C8"} <= copy.hidden
    assert dst is not card and dst.Name == card.Name
    assert dst.PageSetup.CenterFooter == "Labour Nov.xlsb &A"  # the workbook's name, not Book2
    wb.card_copy_fill(copy, "D8", "INR-02", "12345")
    assert dst.cells[(1, 4)] == "12345" and dst.cells[(2, 4)] == "197502400844"
    assert dst.cells[(1, 7)] == "INR-02"  # G1 left as Excel fills it
    wb.card_copy_print(copy, 2)
    assert dst.printed == 2 and card.printed == 0
    wb.card_copy_close(copy)
    assert app.made[0].api.closed and not wb.book.api.closed


def test_a_copy_that_differs_is_stopped():
    wb, card, app = _card()
    copy = wb.card_copy_open(card.Name)
    real = Rng._put

    def lossy(self, r, c, v):  # the copy loses a value
        real(self, r, c, 8.0 if (self.sh is copy.dst and (r, c) == (10, 3)) else v)

    Rng._put = lossy
    try:
        with pytest.raises(CardCheckError, match="C10 on the tool's copy is '8', Excel's card has '7'"):
            wb.card_copy_fill(copy, "D8", "INR-02", "12345")
    finally:
        Rng._put = real


def test_text_no_one_sees_stays_unseen_in_black_and_white():
    wb, card, app = _card()
    card.PageSetup.BlackAndWhite = True
    copy = wb.card_copy_open(card.Name)
    assert "H12" in copy.blank and "G9" not in copy.blank  # white on a dark fill is seen
    wb.card_copy_fill(copy, "D8", "INR-02", "12345")  # the check passes
    assert copy.dst.cells.get((12, 8)) is None and copy.dst.cells[(9, 7)] == "Total"
    assert copy.dst.borders[(12, 8, 8)][1] == -4142  # the white dotted line: gone
    # in colour the white line stays (unseen anyway); the white text is still left out
    wb2, card2, _ = _card()
    copy2 = wb2.card_copy_open(card2.Name)
    assert card2.borders[(12, 8, 8)][1] == -4118 and copy2.dst.borders[(12, 8, 8)][1] == -4118
    assert "H12" in copy2.blank


class Shape:
    def __init__(self, name, kind, line=None, fill=None, text=None, text_color=0):
        self.Name, self.Type = name, kind
        self.Line = SimpleNamespace(Visible=-1 if line is not None else 0, Transparency=0.0,
                                    ForeColor=SimpleNamespace(RGB=line if line is not None else 0))  # fmt: skip
        self.Fill = SimpleNamespace(Visible=-1 if fill is not None else 0, Transparency=0.0,
                                    ForeColor=SimpleNamespace(RGB=fill if fill is not None else 0))  # fmt: skip
        self.TextFrame2 = SimpleNamespace(HasText=-1 if text else 0, TextRange=SimpleNamespace(
            Text=text or "", Font=SimpleNamespace(Fill=SimpleNamespace(ForeColor=SimpleNamespace(RGB=text_color)))))
        self.deleted = False

    def Delete(self):  # noqa: N802
        self.deleted = True


WHITE = 16777215


def test_unseen_shapes_and_nothing_kept():
    wb, card, app = _card()
    card.PageSetup.BlackAndWhite = True
    card.shapes = [
        Shape("dotted line", 9, line=WHITE),  # above "Checked By": white
        Shape("logo", 13),  # a picture: kept
        Shape("signature line", 9, line=0),  # black: seen, kept
        Shape("Checked By box", 17, text="Checked By", text_color=WHITE),  # white text, no fill
        Shape("cover", 1, line=WHITE, fill=WHITE),  # a white box over something: kept, line hidden
    ]
    copy = wb.card_copy_open(card.Name)
    by = {s.Name: s for s in copy.dst.shapes}
    assert by["dotted line"].deleted and by["Checked By box"].deleted
    assert not by["logo"].deleted and not by["signature line"].deleted and not by["cover"].deleted
    assert by["cover"].Line.Visible == 0
    assert not any(s.deleted for s in card.shapes)  # the workbook's card: not changed
    # never saved: no AutoRecover; nothing to save if Excel is closed with the copy still open
    wb.card_copy_fill(copy, "D8", "INR-02", "12345")
    assert app.made[0].api.EnableAutoRecover is False and app.made[0].api.Saved is True
