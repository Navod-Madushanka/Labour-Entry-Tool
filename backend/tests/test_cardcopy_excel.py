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
        rng = self

        class F:
            ColorIndex = None
            Color = property(lambda f: rng._one(rng.sh.fonts.get(k, 0) for k in rng._all()))

            @Color.setter
            def Color(f, v):  # noqa: N802
                for k in rng._all():
                    rng.sh.fonts[k] = v

        return F()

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

            @Color.setter
            def Color(b, v):  # noqa: N802 (like Excel: a colour on an edge with no line draws one)
                for k in keys:
                    style = rng.sh.borders.get(k, (0, -4142))[1]
                    rng.sh.borders[k] = (v, 1 if style == -4142 else style)

            Weight = property(lambda b: rng._one(rng.sh.weights.get(k, 2) for k in keys))

            @Weight.setter
            def Weight(b, v):  # noqa: N802
                for k in keys:
                    rng.sh.weights[k] = v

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

    def ClearContents(self):  # noqa: N802
        for k in self._all():
            self.sh.cells.pop(k, None)

    def Copy(self, dest):  # noqa: N802 (formats, merged cells; the values are written after)
        dest.sh.merged = list(self.sh.merged)
        for name in ("formats", "fonts", "fills", "borders", "weights"):
            getattr(dest.sh, name).update(getattr(self.sh, name))
        if dest.sh is self.sh:  # a cell's format onto another cell of the copy: no shapes in it
            return
        dest.sh.shapes = _copy.deepcopy(self.sh.shapes)  # pictures and drawn shapes come along...
        for s in dest.sh.shapes:  # ...but one set to move and size with cells can land a little off
            s.Left += 3.0
            s.Width *= 1.04


def _per_char(book_api) -> float:
    """Points per width character: Excel measures column widths in the default font."""
    return 0.48 * float(book_api.normal_size)


class Col:
    def __init__(self, sh, c):
        self.sh, self.c = sh, c

    @property
    def ColumnWidth(self):  # noqa: N802
        return self.sh.widths.get(self.c, 8.43)

    @ColumnWidth.setter
    def ColumnWidth(self, v):  # noqa: N802
        self.sh.widths[self.c] = float(v)

    @property
    def Width(self):  # noqa: N802 (points, snapped to whole pixels: 0.75 pt)
        if self.c in self.sh.hidden_cols:
            return 0.0
        return round((self.ColumnWidth * _per_char(self.sh.Parent) + 5) / 0.75) * 0.75

    @property
    def Hidden(self):  # noqa: N802
        return self.c in self.sh.hidden_cols

    @Hidden.setter
    def Hidden(self, v):  # noqa: N802
        (self.sh.hidden_cols.add if v else self.sh.hidden_cols.discard)(self.c)


class Row:
    def __init__(self, sh, r):
        self.sh, self.r = sh, r

    @property
    def RowHeight(self):  # noqa: N802
        return self.sh.heights.get(self.r, 15.0)

    @RowHeight.setter
    def RowHeight(self, v):  # noqa: N802 (snapped to 0.75 pt, like Excel)
        self.sh.heights[self.r] = round(float(v) / 0.75) * 0.75

    @property
    def Hidden(self):  # noqa: N802
        return self.r in self.sh.hidden_rows

    @Hidden.setter
    def Hidden(self, v):  # noqa: N802
        (self.sh.hidden_rows.add if v else self.sh.hidden_rows.discard)(self.r)


class Sheet:
    def __init__(self, name, book_api, protected=False, unlocked=None):
        self.Name, self.Parent = name, book_api
        self.cells, self.formulas, self.merged, self.formats = {}, set(), [], {}
        self.fonts, self.fills, self.borders = {}, {}, {}  # (r, c) -> colour; (r, c, edge) -> (colour, style)
        self.shapes: list = []
        self.widths, self.heights, self.hidden_cols, self.hidden_rows = {}, {}, set(), set()
        self.weights: dict = {}

        self.protected, self.unlocked = protected, unlocked
        self.PageSetup = SimpleNamespace(PrintArea="", Orientation=1, PaperSize=9, Zoom=False, FitToPagesWide=1,
                                         FitToPagesTall=1, CenterFooter="&F &A", LeftHeader="",
                                         BlackAndWhite=False)  # fmt: skip
        self.printed = 0
        self.api = self

    @property
    def Shapes(self):  # noqa: N802 (Excel: Shapes.Item(i), and Shapes("name"))
        sh = self

        class Coll:
            Count = len(sh.shapes)

            def Item(self, i):  # noqa: N802
                return sh.shapes[i - 1]

            def __call__(self, name):
                return next(s for s in sh.shapes if s.Name == name)

        return Coll()

    def Range(self, a):  # noqa: N802
        a = a.replace("$", "")
        p = a.split(":")
        r1, c1 = _rc(p[0])
        r2, c2 = _rc(p[-1])
        return Rng(self, r1, c1, r2, c2)

    def Cells(self, r, c):  # noqa: N802
        return Rng(self, r, c)

    def Columns(self, i):  # noqa: N802
        return Col(self, i)

    def Rows(self, i):  # noqa: N802
        return Row(self, i)

    used = "$A$1:$I$12"
    UsedRange = property(lambda s: SimpleNamespace(Address=s.used))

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
        # a new workbook: Aptos 11 and its theme; the card's workbook: Arial 10 and its theme
        new = name.startswith("Book")
        api = self.api
        api.normal_name, api.normal_size = ("Aptos", 11) if new else ("Arial", 10)
        api.styles_locked = app.styles_locked if new else False
        api.Styles = lambda n: SimpleNamespace(Font=_NormalFont(api))
        colors = {i: (100 + i if not new else 0) for i in range(1, 13)}
        api.Theme = SimpleNamespace(
            ThemeColorScheme=SimpleNamespace(Colors=lambda i: _Rgb(colors, i)),
            ThemeFontScheme=SimpleNamespace(
                MajorFont=SimpleNamespace(Item=lambda i: _FontName(api, "major")),
                MinorFont=SimpleNamespace(Item=lambda i: _FontName(api, "minor")),
            ),
        )
        api.theme_colors = colors
        api.major, api.minor = ("Aptos Display", "Aptos") if new else ("Calibri Light", "Calibri")
        self.api.Close = lambda SaveChanges=False: setattr(self.api, "closed", True)  # noqa: N803
        self.sheets = {}


class _NormalFont:
    def __init__(self, api):
        object.__setattr__(self, "api", api)

    def __getattr__(self, k):
        return getattr(self.api, "normal_" + k.lower())

    def __setattr__(self, k, v):
        if self.api.styles_locked:
            raise RuntimeError("style is protected")
        setattr(self.api, "normal_" + k.lower(), v)


class _Rgb:
    def __init__(self, colors, i):
        object.__setattr__(self, "colors", colors)
        object.__setattr__(self, "i", i)

    @property
    def RGB(self):  # noqa: N802
        return self.colors[self.i]

    @RGB.setter
    def RGB(self, v):  # noqa: N802
        self.colors[self.i] = v


class _FontName:
    def __init__(self, api, which):
        object.__setattr__(self, "api", api)
        object.__setattr__(self, "which", which)

    @property
    def Name(self):  # noqa: N802
        return getattr(self.api, self.which)

    @Name.setter
    def Name(self, v):  # noqa: N802
        setattr(self.api, self.which, v)


class App:
    def __init__(self):
        self.api = SimpleNamespace(PrintCommunication=True)
        self.books = SimpleNamespace(add=self._add)
        self.made = []
        self.on_calc = lambda: None
        self.styles_locked = False  # True: the new workbook's default font cannot be changed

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
    for c in range(2, 10):  # the card's frame: a line along the bottom of row 12 and right of column I
        card.borders[(12, c, 9)] = (0, 1)
    for r in range(1, 13):
        card.borders[(r, 9, 10)] = (0, 1)
    # the card's sizes: column A narrow, the others of their own widths; the title row taller
    card.widths.update({1: 1.71, 2: 6.0, 3: 9.29, 4: 9.29, 5: 7.57, 6: 8.0, 7: 10.14, 8: 12.0, 9: 12.0})
    card.heights.update({3: 21.0, 4: 18.0})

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
        self.Left, self.Top, self.Width, self.Height, self.LockAspectRatio = 20.0, 10.0, 60.0, 30.0, -1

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


def _check_sizes(card, dst):
    for c in range(1, 10):
        assert Col(dst, c).Width == Col(card, c).Width, f"column {c}"
    for r in range(1, 13):
        assert Row(dst, r).RowHeight == Row(card, r).RowHeight, f"row {r}"


def test_exact_sizes_look_and_shapes():
    """The tool's card measures what Excel's card measures, in points: column widths (Excel sets
    them in characters of the default font: Arial 10 on the card, Aptos 11 in a new workbook), row
    heights, theme colours and fonts; pictures where they are on the card."""
    wb, card, app = _card()
    card.shapes = [Shape("logo", 13)]
    card.shapes[0].Left, card.shapes[0].Top, card.shapes[0].Width = 101.25, 4.5, 80.0
    copy = wb.card_copy_open(card.Name)
    nb = app.made[0].api
    assert (nb.normal_name, nb.normal_size) == ("Arial", 10) and (nb.major, nb.minor) == ("Calibri Light", "Calibri")
    assert nb.theme_colors == wb.book.api.theme_colors
    _check_sizes(card, copy.dst)
    assert copy.size_diff == 0
    logo = copy.dst.shapes[0]
    assert (logo.Left, logo.Top, logo.Width, logo.Height) == (101.25, 4.5, 80.0, 30.0)  # put back exactly


def test_widths_corrected_in_points_when_the_default_font_stays():
    wb, card, app = _card()
    app.styles_locked = True  # the new workbook keeps Aptos 11: widths in characters would differ
    copy = wb.card_copy_open(card.Name)
    for c in range(1, 10):
        assert abs(Col(copy.dst, c).Width - Col(card, c).Width) <= 0.75, f"column {c}"  # one pixel at most
    assert copy.size_diff <= 0.75


def test_each_card_clears_and_takes_its_row_heights():
    wb, card, app = _card()
    copy = wb.card_copy_open(card.Name)
    wb.card_copy_fill(copy, "D8", "INR-02", "12345")
    assert copy.dst.cells[(1, 7)] == "INR-02"
    # the next worker: a long name wraps on Excel's card (row 5 taller); G1 empty for them
    calc = app.on_calc

    def calc2():
        calc()
        card.heights[5] = 30.0
        card.cells[(1, 7)] = None

    app.on_calc = calc2
    wb.card_copy_fill(copy, "D8", "INR-03", "")
    assert Row(copy.dst, 5).RowHeight == 30.0 and copy.dst.cells.get((1, 7)) is None
    _check_sizes(card, copy.dst)


def test_the_tools_page_setup_on_the_copy():
    from app.printsetup import PageSetup

    wb, card, app = _card()
    card.PageSetup.PaperSize, card.PageSetup.Zoom = 11, 85  # Excel's card: A5 at 85 %
    copy = wb.card_copy_open(card.Name, PageSetup(paper="A4", fit="page", margins="custom", black_white=True))
    d = copy.dst.PageSetup
    assert (d.PaperSize, d.Zoom, d.FitToPagesWide, d.FitToPagesTall, d.BlackAndWhite) == (9, False, 1, 1, True)
    assert (card.PageSetup.PaperSize, card.PageSetup.Zoom) == (11, 85)  # Excel's card: not changed


def test_no_print_area_the_empty_rows_around_the_card_are_left_out():
    """With no print area Excel prints the used range: formatting left below the card stretches it
    with empty rows, and the card no longer sits in the middle of the page."""
    from app.printsetup import TOOL_DEFAULTS

    wb, card, app = _card()
    card.PageSetup.PrintArea = ""
    card.used = "$A$1:$J$20"  # empty rows 13 to 20, columns A and J empty
    copy = wb.card_copy_open(card.Name)
    assert copy.area == "B1:I12"
    assert TOOL_DEFAULTS["center_v"] and TOOL_DEFAULTS["center_h"] and TOOL_DEFAULTS["margins"] == "normal"


def test_empty_rows_at_the_top_of_the_print_area_are_left_out():
    """An empty row at the top of the print area (or a row of text made white) sat the card low on
    the page: Excel centres what it prints, empty rows too. The EPF row stays when the EPF No. is
    printed; on a card printed without it, an EPF row with nothing else in it is left out."""
    wb, card, app = _card()
    card.PageSetup.PrintArea = "$B$1:$I$12"
    wb_on = wb.card_copy_open(card.Name)
    assert wb_on.area.startswith("B1:")  # the EPF row: the EPF No. goes in D1
    # an empty row above everything: the print area starting one row higher on another card
    card2_wb, card2, _ = _card()
    for (r, c), v in list(card2.cells.items()):
        if r == 1:
            card2.cells.pop((r, c))
    card2.formulas.discard((1, 7))
    card2.borders.pop((1, 9, 10))  # the frame starts at row 2
    card2.PageSetup.PrintArea = "$B$1:$I$12"
    off = card2_wb.card_copy_open(card2.Name, None, False)
    assert off.area.startswith("B2:"), off.area


def test_measured_and_put_in_the_middle(monkeypatch):
    """The card is measured on the page (PDF drawn, ink found) and the margins moved until the space
    above equals the space below, left equals right; their sums kept (the size does not change);
    Move up (mm) after that."""
    from app import inkbox

    wb, card, app = _card()
    copy = wb.card_copy_open(card.Name)
    ps = copy.dst.PageSetup
    ps.TopMargin, ps.BottomMargin, ps.LeftMargin, ps.RightMargin = 54.0, 54.0, 50.0, 50.0
    ps.CenterVertically = ps.CenterHorizontally = True
    # the stand-in "printer": the card 300 x 600 points, centred between the margins, plus 40 points
    # of something above it that does not show (Excel centres it too: the card sits low)

    def place():
        top = ps.TopMargin + (842 - ps.TopMargin - ps.BottomMargin - 640) / 2 + 40
        left = ps.LeftMargin + (595 - ps.LeftMargin - ps.RightMargin - 300) / 2 + 6
        return inkbox.InkBox(595, 842, top, 842 - top - 600, left, 595 - left - 300)

    monkeypatch.setattr(inkbox, "available", lambda: True)
    monkeypatch.setattr(inkbox, "ink_box", lambda pdf: place())
    monkeypatch.setattr(type(wb), "card_copy_pdf", lambda self, c, path: None)
    box = wb.card_copy_centre(copy, shift_up_mm=0)
    assert abs(box.top - box.bottom) < 0.7 and abs(box.left - box.right) < 0.7
    assert ps.TopMargin + ps.BottomMargin == 108 and ps.LeftMargin + ps.RightMargin == 100
    wb.card_copy_centre(copy, shift_up_mm=2)
    assert abs((ps.BottomMargin - ps.TopMargin) - (40 + 2 * 2 * 72 / 25.4)) < 0.01  # 2 mm off the top, onto the bottom


def test_black_and_white_prints_solid_black():
    """Grey letters and lines, and hairlines, printed as faint dots: on the tool's copy in black and
    white they are solid black and thin lines; white ones stay unseen, no line is added."""
    wb, card, app = _card()
    card.fonts[(3, 2)] = 0x595959  # dark grey text
    card.borders[(4, 3, 9)] = (0x808080, 1)  # a grey line under C4
    card.weights = {(4, 3, 9): 1}  # a hairline
    from app.printsetup import PageSetup

    copy = wb.card_copy_open(card.Name, PageSetup(paper="A4", fit="page", black_white=True))
    d = copy.dst
    assert d.PageSetup.BlackAndWhite
    assert d.fonts[(3, 2)] == 0 and d.borders[(4, 3, 9)] == (0, 1) and d.weights[(4, 3, 9)] == 2
    assert d.fonts.get((12, 8)) == 16777215  # the white "Checked By": still white
    lines = {k for k, (c, st) in d.borders.items() if st != -4142}
    assert lines == {k for k, (c, st) in card.borders.items() if st != -4142 and c != 16777215}  # none added
    assert card.fonts[(3, 2)] == 0x595959  # Excel's card: not changed
