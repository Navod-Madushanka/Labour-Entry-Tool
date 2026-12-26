"""Live Excel through xlwings/COM (Windows only, PLAN.md §8). Implements ``LiveWorkbook``.

- Attaches to the workbook the user picked on the start page (or the one open workbook matching
  ``workbook_pattern``). Opens it only when the user browsed to its file; never closes or
  unprotects it.
- Bulk reads only: one range read per sheet, turned into the same grid the pyxlsb reader builds.
- One batch per write: calculation set to manual and screen updating off, every range written,
  then both restored and the workbook recalculated.
- COM "call rejected" (the user is editing a cell) is retried for ``busy_timeout`` seconds.

Every call must happen on the ``ExcelWorker`` thread (``com_init``/``com_uninit`` set it up).
The pure helpers at the top run anywhere and are unit-tested on Linux.
"""

from __future__ import annotations

import datetime as dt
import fnmatch
import logging
import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TypeVar

from app.config import Config, TemplateConfig
from app.domain.models import CellValue, DaySheet, MasterData, SnapshotMeta, WorkbookSnapshot
from app.domain.writes import RangeWrite
from app.excel.adapter import (
    LowMemoryError,
    NotConnectedError,
    ProtectionError,
    WorkbookBusyError,
    WorkbookError,
)
from app.excel.grid import (
    Grid,
    clean_value,
    day_from_grid,
    day_max_col,
    grid_from_rows,
    master_from_grid,
    master_max_col,
)
from app.excel.refs import col_to_index, index_to_col

T = TypeVar("T")
log = logging.getLogger("labour.excel")

# HRESULTs: Excel busy / in edit mode, and Excel gone.
RPC_E_CALL_REJECTED = -2147418111  # 0x80010001
VBA_E_IGNORE = -2146777998  # 0x800AC472, Excel is in edit mode
RPC_E_SERVERCALL_RETRYLATER = -2147417846  # 0x8001010A
# "Member not found": what a busy Excel (a cell being edited, a dialog open) answers some calls
# with; seen on an office PC on day-sheet reads, which worked again a moment later
DISP_E_MEMBERNOTFOUND = -2147352573  # 0x80020003
BUSY_HRESULTS = frozenset(
    {RPC_E_CALL_REJECTED, VBA_E_IGNORE, RPC_E_SERVERCALL_RETRYLATER, DISP_E_MEMBERNOTFOUND}
)
RPC_S_CALL_FAILED = -2147023170  # 0x800706BE "the remote procedure call failed"
# RPC server unavailable, call failed, object disconnected: Excel gone (after the retries)
# RPC_S_UNKNOWN_IF (-2147023179, "The interface is unknown"): Excel closing down
GONE_HRESULTS = frozenset({-2147023174, RPC_S_CALL_FAILED, -2147417848, -2147023179})
# "Unknown name" and "Unspecified error": what an Excel answers while it starts up (after a
# crash, with Document Recovery open) or shows a window of its own ("file is locked", "repair?").
# Seen on an office PC for over a minute after Excel closed while opening a fourth workbook.
DISP_E_UNKNOWNNAME = -2147352570  # 0x80020006
E_FAIL = -2147467259  # 0x80004005
STARTING_HRESULTS = frozenset({DISP_E_UNKNOWNNAME, E_FAIL})
# Seen for a moment while Excel prints (or shows a dialog): retried like "busy" before the
# connection is called lost. Not for the print itself, which must never run twice.
TRANSIENT_HRESULTS = frozenset({RPC_S_CALL_FAILED}) | STARTING_HRESULTS
# Free memory (MB) below which the tool does not ask Excel to open another workbook unasked: on
# an 8 GB office PC Excel closed while opening a fourth 32-sheet workbook with ~1.3 GB free.
LOW_MEMORY_MB = 1500
LIST_WAIT = 10.0  # seconds the start page's list of open workbooks waits for a busy Excel
PRINT_PATIENCE = 120.0  # seconds a printing Excel may stay busy before the next card gives up

MASTER_MARGIN = 500  # rows read past Labour Detail's last worker row
BLOCK_MARGIN = 10  # day-sheet blocks read past the one of Labour Detail's last worker


# --- Pure helpers ------------------------------------------------------------------------------


def match_books(names: Sequence[str], pattern: str) -> list[str]:
    """Open workbook names matching the config pattern (case-insensitive, like Windows)."""
    return [n for n in names if fnmatch.fnmatch(n.casefold(), pattern.casefold())]


def hresult(exc: BaseException) -> int | None:
    code = getattr(exc, "hresult", None)
    if code is None and exc.args and isinstance(exc.args[0], int):
        code = exc.args[0]
    return code


def is_busy_error(exc: BaseException) -> bool:
    return hresult(exc) in BUSY_HRESULTS


def is_transient_error(exc: BaseException) -> bool:
    """Busy, or a failed call Excel usually answers again a moment later."""
    return hresult(exc) in BUSY_HRESULTS | TRANSIENT_HRESULTS


XL_REFUSED = -2146827284  # 0x800A03EC: Excel's "can't do that here" (protected sheet, bad range…)


def excel_scode(exc: BaseException) -> int | None:
    """The Excel error inside a DISP_E_EXCEPTION: args = (hresult, text, excepinfo, argerr) and
    excepinfo = (wcode, source, description, helpfile, helpcontext, scode)."""
    args = getattr(exc, "args", ())
    info = args[2] if len(args) > 2 else None
    return info[5] if isinstance(info, tuple) and len(info) > 5 else None


def excel_description(exc: BaseException) -> str | None:
    args = getattr(exc, "args", ())
    info = args[2] if len(args) > 2 else None
    return info[2] if isinstance(info, tuple) and len(info) > 2 and info[2] else None


def translate_com_error(exc: BaseException) -> WorkbookError:
    """A COM error as something the user can act on."""
    text = " ".join(str(a) for a in getattr(exc, "args", ()) if a)
    described = excel_description(exc)
    if is_busy_error(exc):
        return WorkbookBusyError(
            "Excel is busy. Finish editing the cell in Excel (press Enter or Esc), then try again."
        )
    if hresult(exc) in STARTING_HRESULTS:
        return WorkbookBusyError(
            "Excel is not answering: it may be starting up (after closing unexpectedly), or "
            "showing a window of its own (Document Recovery, a locked or damaged file). Finish or "
            "close that window in Excel, then try again."
        )
    if hresult(exc) in GONE_HRESULTS:
        return NotConnectedError("Lost the connection to Excel. Is the workbook still open?")
    if "protect" in text.casefold():
        return ProtectionError(f"Excel refused to change a protected cell: {described or text}")
    if excel_scode(exc) == XL_REFUSED:
        return WorkbookError(
            "Excel refused the request"
            + (f": {described}" if described else ". The sheet may be protected, or a cell locked.")
        )
    return WorkbookError(f"Excel error: {described or text or exc!r}")


def retry_busy(
    fn: Callable[[], T],
    timeout: float,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    transient: bool = True,
) -> T:
    """Call ``fn``; while Excel rejects the call as busy, retry with backoff up to ``timeout``.
    ``transient``: also retry a call that failed for a moment (only for calls safe to repeat)."""
    retry = is_transient_error if transient else is_busy_error
    deadline, delay = clock() + timeout, 0.1
    while True:
        try:
            return fn()
        except Exception as exc:
            if not retry(exc) or clock() + delay > deadline:
                raise
            sleep(delay)
            delay = min(delay * 2, 1.0)


# --- COM thread setup ----------------------------------------------------------------------------


def com_init() -> None:
    import pythoncom  # pywin32

    pythoncom.CoInitialize()


def com_uninit() -> None:
    import pythoncom

    pythoncom.CoUninitialize()


# --- The adapter ---------------------------------------------------------------------------------


def _books_by_app(xw: Any) -> tuple[list[Any], list[Exception]]:
    """The workbooks of every running Excel, and the errors of those that did not answer: one Excel
    starting up (or stuck on a window) must not hide the workbooks open in another."""
    books: list[Any] = []
    errors: list[Exception] = []
    for app in xw.apps:
        try:
            books.extend(list(app.books))
        except Exception as exc:  # this Excel: busy, starting, or closing
            errors.append(exc)
    if errors and not books:
        raise errors[0]  # none answered: as before (retried while busy, then explained)
    if errors:
        log.info("skipped %d Excel that did not answer: %s", len(errors), errors[0])
    return books, errors


def _open_books(xw: Any, timeout: float) -> list[Any]:
    """Every workbook open in Excel. Excel busy (printing, a cell being edited) is waited for: a
    busy Excel is not a lost one."""
    return _open_books_and_errors(xw, timeout)[0]


def _open_books_and_errors(xw: Any, timeout: float) -> tuple[list[Any], list[Exception]]:
    return retry_busy(lambda: _books_by_app(xw), timeout)


def _not_found(errors: list[Exception], text: str) -> WorkbookError:
    """A workbook not among those answering: if an Excel did not answer, it may be there."""
    return translate_com_error(errors[0]) if errors else NotConnectedError(text)


def allow_low_memory(name: str) -> None:
    """The user chose "Open it anyway" for this workbook despite little free memory."""
    _LOW_MEMORY_OK.add(name.casefold())


_LOW_MEMORY_OK: set[str] = set()


def _check_memory(name: str) -> None:
    from app.diag import memory_mb

    mem = memory_mb()
    if mem is None or mem[1] >= LOW_MEMORY_MB or name.casefold() in _LOW_MEMORY_OK:
        return
    total, free = mem
    raise LowMemoryError(
        f"Only {free / 1024:.1f} GB of memory is free (of {total / 1024:.0f} GB). Opening {name} "
        "in Excel now may make Excel close, with every workbook open in it. Close a workbook you "
        "do not need, or other programs (a browser with many tabs), then press Check again."
    )


def connect(config: Config) -> XlwingsWorkbook:
    """Attach to the single open workbook matching ``config.workbook_pattern``."""
    try:
        import xlwings as xw
    except ImportError as exc:  # not Windows, or not installed
        raise NotConnectedError(f"Live Excel is not available on this computer ({exc}).") from exc
    try:
        books, errors = _open_books_and_errors(xw, config.excel.busy_timeout)
    except Exception as exc:
        raise translate_com_error(exc) from exc
    names = match_books([b.name for b in books], config.workbook_pattern)
    if not names:
        raise _not_found(
            errors, f"No open workbook matches {config.workbook_pattern!r}. Open it in Excel first."
        )
    if len(names) > 1:
        raise NotConnectedError(
            f"{len(names)} open workbooks match {config.workbook_pattern!r} ({', '.join(names)}). "
            "Close the others."
        )
    book = next(b for b in books if b.name == names[0])
    return XlwingsWorkbook(book, config.template, config.excel.busy_timeout)


def open_workbook_names() -> list[str]:
    """Names of every workbook open in Excel (empty when Excel is not running)."""
    try:
        import xlwings as xw
    except ImportError:
        return []
    try:
        return [book.name for book in _open_books(xw, LIST_WAIT)]
    except Exception as exc:
        raise translate_com_error(exc) from exc


def connect_named(name: str, path: Path | None, config: Config) -> XlwingsWorkbook:
    """Attach to the open workbook called ``name`` (the one the user picked on the start page).
    Not open and ``path`` known: open it in Excel. Not open and no path: ask the user to open it."""
    try:
        import xlwings as xw
    except ImportError as exc:
        raise NotConnectedError(f"Live Excel is not available on this computer ({exc}).") from exc
    try:
        books, errors = _open_books_and_errors(xw, config.excel.busy_timeout)
        found = [b for b in books if b.name.casefold() == name.casefold()]
        if len(found) > 1:
            raise NotConnectedError(f"{name} is open twice in Excel. Close one of them.")
        if found:
            book = found[0]
        elif errors:  # an Excel did not answer: it may be there, or be opening it; never open twice
            raise translate_com_error(errors[0])
        elif path is not None and Path(path).exists():
            _check_memory(name)  # Excel opening another big workbook with too little memory
            book = xw.Book(str(Path(path).resolve()))
        else:
            raise NotConnectedError(
                f"{name} is not open in Excel. Open it, then press Check again."
            )
    except WorkbookError:
        raise
    except Exception as exc:
        raise translate_com_error(exc) from exc
    return XlwingsWorkbook(book, config.template, config.excel.busy_timeout)


# Excel's cell error codes (as COM gives them in Value2) and their text, for the tool's card copy
_XL_ERRORS = {-2146826281: "#DIV/0!", -2146826246: "#N/A", -2146826259: "#NAME?", -2146826288: "#NULL!",
              -2146826252: "#NUM!", -2146826265: "#REF!", -2146826273: "#VALUE!"}  # fmt: skip



def _whiteish(color: Any) -> bool:
    """An Excel colour (BGR number) that is white or nearly: each part 240 or more."""
    try:
        n = int(color)
    except (TypeError, ValueError):
        return False
    return n >= 0 and all((n >> s) & 255 >= 240 for s in (0, 8, 16))


def _apply_page(ps: Any, page) -> None:
    """A PageSetup (app/printsetup.py) onto Excel's PageSetup object (a card, or the tool's copy).
    Margins "custom": the ones there are kept."""
    from app.printsetup import MARGINS, ORIENTATION, PAPER

    ps.Orientation = ORIENTATION[page.orientation]
    if page.paper:
        ps.PaperSize = PAPER[page.paper]
    if page.fit == "none":
        ps.Zoom = page.zoom
    else:
        ps.Zoom = False
        ps.FitToPagesWide = 1
        ps.FitToPagesTall = 1 if page.fit == "page" else False
    if page.margins in MARGINS:
        lr, tb, hf = (x * 72 for x in MARGINS[page.margins])  # inches to points
        ps.LeftMargin = ps.RightMargin = lr
        ps.TopMargin = ps.BottomMargin = tb
        ps.HeaderMargin = ps.FooterMargin = hf
    ps.CenterHorizontally = page.center_h
    ps.CenterVertically = page.center_v
    ps.BlackAndWhite = page.black_white


def _visible_extent(src: Any, dst: Any, area: str, blank: set, keep: set) -> str:
    """The card's print area without empty rows and columns at its edges: Excel centres what it
    prints, empty rows included, so an empty row at the top sat the card low on the page. Empty:
    no value that can be seen (text made white counts as none), no formula that can be seen, no
    line that can be seen, no fill, no picture or drawn shape. ``keep``: cells that count as filled
    (the EPF No. box, when the EPF No. is printed). Values and formulas from the card; lines, fill and
    shapes from the tool's copy (white lines and shapes already taken off there)."""
    rng = src.Range(area)
    top, left = int(rng.Row), int(rng.Column)
    bottom, right = top + int(rng.Rows.Count) - 1, left + int(rng.Columns.Count) - 1
    raw = rng.Value2
    rows = raw if isinstance(raw, tuple) else ((raw,),)
    r0, c0 = top, left  # where the values start (top and left move as rows go)
    shapes = []
    try:
        for i in range(1, int(dst.Shapes.Count) + 1):
            s = dst.Shapes.Item(i)
            shapes.append((int(s.TopLeftCell.Row), int(s.BottomRightCell.Row),
                           int(s.TopLeftCell.Column), int(s.BottomRightCell.Column)))  # fmt: skip
    except Exception:
        pass

    def seen(r1: int, c1: int, r2: int, c2: int, edges: tuple[int, ...]) -> bool:
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                v = rows[r - r0][c - c0] if r - r0 < len(rows) and c - c0 < len(rows[r - r0]) else None
                at = f"{index_to_col(c)}{r}"
                if at in keep or (v not in (None, "") and not str(v).isspace() and at not in blank):
                    return True
        if any(a <= r2 and b >= r1 and x <= c2 and y >= c1 for a, b, x, y in shapes):
            return True
        addr = f"{index_to_col(c1)}{r1}:{index_to_col(c2)}{r2}"
        try:
            if src.Range(addr).HasFormula is not False:  # some formulas: seen unless made white
                for r in range(r1, r2 + 1):
                    for c in range(c1, c2 + 1):
                        if src.Cells(r, c).HasFormula and f"{index_to_col(c)}{r}" not in blank:
                            return True
            part = dst.Range(addr)
            fill = part.Interior
            if fill.Pattern is None or (int(fill.Pattern) != -4142 and not _whiteish(fill.Color)):
                return True
            for e in edges:  # a line shared with the card's edge belongs to the card, not this row
                b = part.Borders(e)
                if b.LineStyle is None or (b.LineStyle != -4142 and not _whiteish(b.Color)):
                    return True
        except Exception:  # Excel would not say: kept
            return True
        return False

    while bottom > top and not seen(bottom, left, bottom, right, (7, 9, 10, 11)):
        bottom -= 1
    while top < bottom and not seen(top, left, top, right, (7, 8, 10, 11)):
        top += 1
    while right > left and not seen(top, right, bottom, right, (8, 9, 10, 12)):
        right -= 1
    while left < right and not seen(top, left, bottom, left, (7, 8, 9, 12)):
        left += 1
    return f"{index_to_col(left)}{top}:{index_to_col(right)}{bottom}"


def _shift_up(ps: Any, mm: float) -> None:
    """The card moved up (down when negative) on the page by this many millimetres: the top margin
    less, the bottom margin more (centred down the page, the card moves by the same)."""
    if not mm:
        return
    pts = mm * 72 / 25.4
    top, bottom = float(ps.TopMargin), float(ps.BottomMargin)
    pts = max(-bottom, min(top, pts))  # never a margin below nothing
    ps.TopMargin = top - pts
    ps.BottomMargin = bottom + pts


def _match_look(src_book: Any, dst_book: Any) -> None:
    """The copy's workbook gets the card's workbook look: its theme colours and fonts (a cell in
    the theme's font would otherwise change font: Calibri on the card, Aptos in a new workbook) and
    its default (Normal) font, which Excel measures column widths in."""
    try:
        s_colors, d_colors = src_book.Theme.ThemeColorScheme, dst_book.Theme.ThemeColorScheme
        for i in range(1, 13):
            d_colors.Colors(i).RGB = s_colors.Colors(i).RGB
    except Exception:
        pass
    try:
        s_fonts, d_fonts = src_book.Theme.ThemeFontScheme, dst_book.Theme.ThemeFontScheme
        for part in ("MajorFont", "MinorFont"):
            getattr(d_fonts, part).Item(1).Name = getattr(s_fonts, part).Item(1).Name  # Latin
    except Exception:
        pass
    try:
        s_font, d_font = src_book.Styles("Normal").Font, dst_book.Styles("Normal").Font
        d_font.Name = s_font.Name
        d_font.Size = s_font.Size
    except Exception:
        pass


def _match_sizes(src: Any, dst: Any, last_row: int, last_col: int) -> float:
    """Every column and row up to the card's last one as on Excel's card, measured in points (a
    column width is set in characters of the default font: set, then corrected until its width in
    points is the card's). Hidden ones hidden. Returns the largest difference left, in points."""
    worst = 0.0
    for c in range(1, last_col + 1):
        s, d = src.Columns(c), dst.Columns(c)
        d.ColumnWidth = s.ColumnWidth
        target = float(s.Width)
        for _ in range(4):
            got = float(d.Width)
            if abs(got - target) < 0.05 or got <= 0 or target <= 0:
                break
            d.ColumnWidth = max(0.0, float(d.ColumnWidth) * target / got)
        if target > 0:
            worst = max(worst, abs(float(d.Width) - target))
        if bool(s.Hidden):
            d.Hidden = True
    for r in range(1, last_row + 1):
        s, d = src.Rows(r), dst.Rows(r)
        d.RowHeight = s.RowHeight  # in points: exact (and fixed: writing values does not resize it)
        if bool(s.Hidden):
            d.Hidden = True
    return worst


def _sync_heights(src: Any, dst: Any, top: int, bottom: int):
    """This card's row heights onto the tool's card. Returns None, or (row, card's, copy's) for a
    row whose height still differs afterwards (the check stops that card)."""
    for r in range(top, bottom + 1):
        want = float(src.Rows(r).RowHeight)
        d = dst.Rows(r)
        if abs(float(d.RowHeight) - want) > 0.01:
            d.RowHeight = want
            got = float(d.RowHeight)
            if abs(got - want) > 0.3:
                return r, want, got
    return None


def _place_shapes(src: Any, dst: Any) -> None:
    """Pictures, lines and boxes on the tool's card at the same place and size, in points, as on
    Excel's card (copied with the cells, a shape set to move and size with its cells could land a
    little off). Matched by name."""
    try:
        shapes = src.Shapes
        count = int(shapes.Count)
    except Exception:
        return
    for i in range(1, count + 1):
        try:
            s = shapes.Item(i)
            d = dst.Shapes(s.Name)
        except Exception:  # not copied (outside the print area)
            continue
        try:
            d.LockAspectRatio = 0
        except Exception:
            pass
        for prop in ("Left", "Top", "Width", "Height"):
            try:
                setattr(d, prop, float(getattr(s, prop)))
            except Exception:
                pass


_PICTURES = (11, 13)  # msoLinkedPicture, msoPicture: a logo, kept as it is
_DRAWN = (1, 2, 5, 9, 17)  # autoshape, callout, freeform, line, text box (charts, controls: kept)


def _shape_parts(s: Any) -> dict:
    """The colours of what a shape shows (None: that part not shown)."""
    out: dict = {"line": None, "fill": None, "text": None}
    try:
        ln = s.Line
        if int(ln.Visible) != 0 and float(ln.Transparency) < 1:
            out["line"] = ln.ForeColor.RGB
    except Exception:
        pass
    try:
        f = s.Fill
        if int(f.Visible) != 0 and float(f.Transparency) < 1:
            out["fill"] = f.ForeColor.RGB
    except Exception:
        pass
    try:
        tf = s.TextFrame2
        if int(tf.HasText) != 0:
            out["text"] = tf.TextRange.Font.Fill.ForeColor.RGB
    except Exception:
        pass
    return out


_HAIRLINE, _THIN = 1, 2  # Excel's border weights (xlHairline, xlThin)


def _solid_black(dst: Any, area: str) -> int:
    """Black and white on the tool's copy: what shows prints solid black. Lines and letters in
    dark greys or colours come out of the printer as faint grey dots (a copy of a bad copy), and
    hairlines nearly vanish, more so with the card shrunk to fit. So every line and letter that is
    not white becomes black, and hairlines thin lines; white ones stay as they are (unseen).
    Shapes' lines and text likewise. Only the tool's copy changes. Returns how many changed."""
    changed = 0
    rng = dst.Range(area)
    top, left = int(rng.Row), int(rng.Column)
    rows, cols = int(rng.Rows.Count), int(rng.Columns.Count)

    def font(target: Any) -> bool | None:
        """True: done; None: mixed colours (look closer)."""
        nonlocal changed
        color = target.Font.Color
        if color is None:
            return None
        if not _whiteish(color) and int(color) != 0:
            target.Font.Color = 0
            changed += 1
        return True

    def lines(target: Any, edges: tuple[int, ...]) -> bool:
        """Lines black and hairlines thin. Never on an edge with no line, or mixed lines (setting
        a colour there would draw a line): False, look closer."""
        nonlocal changed
        whole = True
        for e in edges:
            b = target.Borders(e)
            style, color, weight = b.LineStyle, b.Color, b.Weight
            if style == -4142:
                continue
            if style is None or color is None or weight is None:
                whole = False
                continue
            if _whiteish(color):
                continue
            if int(color) != 0:
                b.Color = 0
                changed += 1
            if int(weight) == _HAIRLINE:
                b.Weight = _THIN
                changed += 1
        return whole

    for r in range(top, top + rows):
        line = dst.Range(f"{index_to_col(left)}{r}:{index_to_col(left + cols - 1)}{r}")
        try:
            if font(line) is None:
                for c in range(left, left + cols):
                    font(dst.Cells(r, c))
            if not lines(line, (7, 8, 9, 10, 11)):  # left, top, bottom, right, inside
                for c in range(left, left + cols):
                    lines(dst.Cells(r, c), (7, 8, 9, 10))
        except Exception:  # a row Excel will not describe: left as it is
            continue
    try:
        shapes = dst.Shapes
        for i in range(1, int(shapes.Count) + 1):
            s = shapes.Item(i)
            if int(s.Type) in _PICTURES or int(s.Type) not in _DRAWN:
                continue
            p = _shape_parts(s)
            if p["line"] is not None and not _whiteish(p["line"]) and int(p["line"]) != 0:
                s.Line.ForeColor.RGB = 0
                changed += 1
            if p["text"] is not None and not _whiteish(p["text"]) and int(p["text"]) != 0:
                s.TextFrame2.TextRange.Font.Fill.ForeColor.RGB = 0
                changed += 1
    except Exception:
        pass
    return changed


def _hide_unseen_shapes(dst: Any) -> int:
    """Shapes on the copy whose lines and text are white (a dotted line above "Checked By"): black
    and white printing would print them black. One with no fill is taken off the copy; one with a
    fill (it may cover something) keeps its fill and loses its white line and white text. Pictures
    (a logo), charts and controls are kept. Only the copy changes. Returns how many changed."""
    changed = 0
    try:
        shapes = dst.api.Shapes
        count = int(shapes.Count)
    except Exception:
        return 0
    for i in range(count, 0, -1):
        try:
            s = shapes.Item(i)
            kind = int(s.Type)
            if kind in _PICTURES:
                continue
            if kind == 6:  # a group: taken off when every shape in it is unseen
                items = s.GroupItems
                parts = [_shape_parts(items.Item(j)) for j in range(1, int(items.Count) + 1)]
                if all(p["fill"] is None and all(_whiteish(v) for v in (p["line"], p["text"]) if v is not None)
                       for p in parts):  # fmt: skip
                    s.Delete()
                    changed += 1
                continue
            if kind not in _DRAWN:
                continue
            p = _shape_parts(s)
            if p["fill"] is None:
                if all(_whiteish(v) for v in (p["line"], p["text"]) if v is not None):
                    s.Delete()
                    changed += 1
                continue
            if p["line"] is not None and _whiteish(p["line"]):
                s.Line.Visible = 0
                changed += 1
            if p["text"] is not None and _whiteish(p["text"]) and _whiteish(p["fill"]):
                s.TextFrame2.TextRange.Text = ""
                changed += 1
        except Exception:  # a shape Excel will not describe: left as it is
            continue
    return changed


def _a1_rc(cell: str) -> tuple[int, int]:
    m = re.match(r"([A-Z]+)(\d+)", cell)
    return int(m.group(2)), col_to_index(m.group(1))


def _copy_value(v: Any) -> Any:
    """A card value as the tool's copy gets it. Text stays text: Excel's ' prefix (not shown, not
    printed) stops it turning "197502400844" into 1.98E+11, "0123" into 123 or "1/2" into a date.
    An error cell comes as its code and is written as its text (#N/A)."""
    if type(v) is int:
        return _XL_ERRORS.get(v, "#VALUE!")
    if isinstance(v, str):
        return "'" + v if v else None
    return v


class XlwingsWorkbook:
    def __init__(self, book: Any, template: TemplateConfig, busy_timeout: float = 10.0):
        self.book = book
        self.template = template
        self.busy_timeout = busy_timeout
        # Day-sheet blocks that can hold a worker (block k shows Labour Detail row k): set by
        # read_master, so a day read stops after them instead of reading all 500 blocks through
        # Excel. None until Labour Detail has been read: then the whole sheet is read.
        self._blocks: int | None = None
        self._name: tuple[float, str] | None = None  # (when read, name): see status_name

    def _com(self, fn: Callable[[], T], timeout: float | None = None, transient: bool = True) -> T:
        try:
            return retry_busy(
                fn, self.busy_timeout if timeout is None else timeout, transient=transient
            )
        except WorkbookError:
            raise
        except Exception as exc:
            raise translate_com_error(exc) from exc

    @property
    def name(self) -> str:
        name = self._com(lambda: self.book.name)
        self._name = (time.monotonic(), name)
        return name

    NAME_FRESH = 30.0  # seconds

    def status_name(self) -> str:
        """The name for the status line, polled all day: asked of Excel at most every 30 s (each
        call waits its turn on the Excel thread and can catch Excel mid-edit). Every other use
        (audit log, backups) reads ``name`` fresh. A closed workbook still shows within 30 s."""
        if self._name is None or time.monotonic() - self._name[0] > self.NAME_FRESH:
            return self.name
        return self._name[1]

    @property
    def full_path(self) -> Path | None:
        """Where the workbook is saved (None for a new, unsaved one)."""
        full = self._com(lambda: self.book.fullname)
        return Path(full) if full and ("\\" in full or "/" in full) else None

    # --- reads ---

    def _sheet(self, sheet: str) -> Any:
        try:
            return self._com(lambda: self.book.sheets[sheet])
        except (NotConnectedError, WorkbookBusyError):
            raise  # Excel closed or busy: not a missing sheet
        except WorkbookError as exc:
            if not self._alive():
                raise NotConnectedError(
                    "Lost the connection to Excel. Is the workbook still open?"
                ) from exc
            raise KeyError(f"no sheet {sheet!r} in the workbook") from exc

    def _alive(self) -> bool:
        """The workbook still answers (closed in Excel: every call on it fails)."""
        try:
            self._com(lambda: self.book.name, timeout=2.0)
        except WorkbookError:
            return False
        return True

    def read_range(self, sheet: str, address: str) -> list[list[CellValue]]:
        sht = self._sheet(sheet)
        rows = self._com(lambda: sht.range(address).options(ndim=2, err_to_str=True).value)
        return [[clean_value(v) for v in row] for row in rows]

    def _grid(self, sheet: str, last_row: int, last_col: int) -> Grid:
        return grid_from_rows(self.read_range(sheet, f"A1:{index_to_col(last_col)}{last_row}"))

    def read_master(self) -> MasterData:
        t = self.template
        sht = self._sheet(t.master_sheet)
        used = self._com(lambda: sht.used_range.last_cell.row)
        # Formatting far down can stretch the used range to a million rows: never read past the
        # worker rows / activity list (plus a margin for a longer list).
        last = min(max(used, t.master_rows[1]), t.master_rows[1] + MASTER_MARGIN)
        grid = self._grid(t.master_sheet, last, master_max_col(t))
        master = master_from_grid(grid, t)
        if master.workers:
            last_block = t.block_for_master_row(max(w.row for w in master.workers))
            self._blocks = min(t.blocks, last_block + 1 + BLOCK_MARGIN)
        return master

    def day_sheet_names(self) -> list[str]:
        return self.template.day_sheet_names()

    def read_day(self, sheet: str) -> DaySheet:
        """Rows past the blocks that can hold a worker are not read: those blocks have no name,
        so they come out empty, as they are (the INDIAN file: 1,780 rows instead of 3,508)."""
        t = self.template
        last_row = (
            t.block_row(self._blocks - 1) + t.block_size - 1 if self._blocks else t.last_block_row
        )
        return day_from_grid(sheet, self._grid(sheet, last_row, day_max_col(t)), t)

    def snapshot(self) -> WorkbookSnapshot:
        return WorkbookSnapshot(
            meta=SnapshotMeta(source_name=self.name, read_at=dt.datetime.now().astimezone()),
            master=self.read_master(),
            days=[self.read_day(s) for s in self.day_sheet_names()],
        )

    # --- writes ---

    def write_ranges(self, writes: Sequence[RangeWrite]) -> None:
        app = self._com(lambda: self.book.app)
        calculation = self._com(lambda: app.calculation)
        screen = self._com(lambda: app.screen_updating)
        self._com(lambda: setattr(app, "screen_updating", False))
        self._com(lambda: setattr(app, "calculation", "manual"))
        try:
            for w in writes:
                try:
                    sht = self._sheet(w.sheet)
                except KeyError as exc:
                    raise WorkbookError(str(exc)) from exc
                rng = self._com(lambda sht=sht, w=w: sht.range(w.address))
                self._com(lambda rng=rng, w=w: setattr(rng, "value", w.values))
        except BaseException:
            self._restore(app, calculation, screen, report=False)  # the write error wins
            raise
        self._restore(app, calculation, screen, report=True)

    def _restore(self, app: Any, calculation: str, screen: bool, report: bool) -> None:
        """Put calculation and screen updating back. Each step is tried even if another fails;
        a workbook left on manual calculation would silently stop updating its formulas."""
        failed = []
        for label, step in (
            ("calculation", lambda: setattr(app, "calculation", calculation)),
            ("screen updating", lambda: setattr(app, "screen_updating", screen)),
            ("recalculation", app.calculate),
        ):
            try:
                self._com(step)
            except WorkbookError:
                failed.append(label)
        if failed and report:
            raise WorkbookError(
                f"Written, but Excel did not take back: {', '.join(failed)}. In Excel, set "
                f"Formulas > Calculation Options > {calculation.title()} and press F9."
            )

    # --- time cards ---

    def all_sheet_names(self) -> list[str]:
        return self._com(lambda: [s.name for s in self.book.sheets])

    def card_block(self, sheet: str) -> tuple[list, Sequence]:
        """A time card's top block (A1:L60): values, and formulas (empty when hidden)."""
        sht = self._sheet(sheet)
        values = self._com(lambda: sht.range("A1:L60").options(ndim=2).value)
        try:
            formulas = self._com(lambda: sht.range("A1:L60").formula)
        except WorkbookError:  # a protected sheet with hidden formulas: find it by labels only
            formulas = ()
        return values, formulas

    def calling_name_cell(self, sheet: str) -> tuple[str | None, CellValue]:
        """Where the time card's calling name is typed, and what it holds now."""
        from app.timecards import find_input_cell

        sht = self._sheet(sheet)
        values, formulas = self.card_block(sheet)
        cell = find_input_cell(values, formulas)
        current = clean_value(self._com(lambda: sht.range(cell).value)) if cell else None
        return cell, current

    def set_cell(self, sheet: str, cell: str, value: CellValue) -> None:
        sht = self._sheet(sheet)
        self._com(lambda: setattr(sht.range(cell), "value", value))

    def print_card(self, sheet: str, cell: str, calling_name: str, copies: int = 1) -> None:
        """Calling name in, Excel recalculates the card, the sheet prints with its own page setup
        on Excel's current printer (no print dialog)."""
        sht = self._sheet(sheet)
        wait = max(self.busy_timeout, PRINT_PATIENCE)  # the card before may still be printing
        try:
            self._com(lambda: setattr(sht.range(cell), "value", calling_name), timeout=wait)
        except WorkbookBusyError as exc:
            raise WorkbookBusyError(
                f"Excel stayed busy for {wait:.0f} s (still printing the card before, or a message "
                f"open), so {calling_name}'s card was not printed. Check Excel and the printer, "
                "then press Continue."
            ) from exc
        except WorkbookError as exc:
            raise WorkbookError(
                f"Excel did not accept the calling name in {sheet}!{cell} ({exc}). If the sheet is "
                f"protected, unlock {cell} (Format Cells > Protection > untick Locked) or "
                "unprotect the sheet, then try again."
            ) from exc
        try:
            app = self._com(lambda: self.book.app, timeout=wait)
            self._com(app.calculate, timeout=wait)
            # never repeated: a failed-looking print may have printed (only "busy, not started" is)
            self._com(lambda: sht.api.PrintOut(Copies=copies), timeout=wait, transient=False)
        except WorkbookBusyError as exc:
            raise WorkbookBusyError(
                f"Excel stayed busy for {wait:.0f} s, so {calling_name}'s card was not printed. "
                "Check Excel and the printer for an open message (paper, printer offline), close "
                "it, then press Continue."
            ) from exc
        self._wait_ready(app, wait)

    # --- the printer and the time card's page setup (app/printsetup.py) ---

    def printers(self) -> tuple[list[str], str | None]:
        """The printers installed on this PC, and the one Excel prints to now (without its port)."""
        import re as _re

        names: list[str] = []
        try:
            import win32print  # pywin32, with xlwings

            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            names = [p[2] for p in win32print.EnumPrinters(flags, None, 1)]
        except Exception:  # not Windows, or the spooler did not answer: Excel's printer only
            names = []
        current = None
        try:
            full = self._com(lambda: self.book.app.api.ActivePrinter)
            current = _re.sub(r" on [^ ]+:$", "", str(full)) if full else None
        except WorkbookError:
            current = None
        if current and current not in names:
            names.append(current)
        return sorted(set(names), key=str.casefold), current

    def use_printer(self, name: str) -> str | None:
        """Excel prints to ``name`` from now on; returns the printer it used before (to put back)."""
        api = self.book.app.api
        before = self._com(lambda: api.ActivePrinter)

        def try_set(full: str) -> bool:
            try:
                api.ActivePrinter = full
                return True
            except Exception:
                return False

        # Excel wants "<printer> on NeXX:" (the port it gave that printer): found by trying
        if not try_set(name) and not any(try_set(f"{name} on Ne{k:02d}:") for k in range(100)):
            raise WorkbookError(
                f"Excel would not print to {name}. Choose it once in Excel (File > Print), then "
                "try again here."
            )
        return str(before) if before else None

    def restore_printer(self, full: str) -> None:
        api = self.book.app.api
        try:
            api.ActivePrinter = full
        except Exception:  # gone meanwhile: Excel keeps the one chosen
            pass

    def page_setup(self, sheet: str):
        from app.printsetup import ORIENTATION, PAPER, PageSetup, margins_of

        ps = self._sheet(sheet).api.PageSetup

        def read() -> PageSetup:
            zoom = ps.Zoom
            if isinstance(zoom, (int, float)) and not isinstance(zoom, bool) and zoom:
                fit, pct = "none", int(zoom)
            else:
                tall = ps.FitToPagesTall
                fit, pct = ("page" if tall == 1 else "width"), 100
            paper = next((k for k, v in PAPER.items() if v == ps.PaperSize), None)
            orient = next((k for k, v in ORIENTATION.items() if v == ps.Orientation), "portrait")
            return PageSetup(orientation=orient, paper=paper, fit=fit, zoom=max(10, min(400, pct)),
                             margins=margins_of(float(ps.LeftMargin) / 72), center_h=bool(ps.CenterHorizontally),
                             center_v=bool(ps.CenterVertically), black_white=bool(ps.BlackAndWhite))  # fmt: skip

        return self._com(read)

    def set_page_setup(self, sheet: str, page) -> None:
        """The card's page setup, saved in the workbook. All in one go: with PrintCommunication
        off Excel does not ask the printer driver after every single setting (slow on some)."""
        app = self.book.app.api
        ps = self._sheet(sheet).api.PageSetup

        def apply() -> None:
            try:
                app.PrintCommunication = False
            except Exception:  # an old Excel: one by one
                pass
            try:
                _apply_page(ps, page)
            finally:
                try:
                    app.PrintCommunication = True
                except Exception:
                    pass

        self._com(apply, timeout=max(self.busy_timeout, 30.0), transient=False)

    def card_pdf(self, sheet: str, cell: str, calling_name: str, path: Path) -> None:
        """The card as it will print, with this calling name: Excel's own print, as a PDF."""
        sht = self._sheet(sheet)
        self._com(lambda: setattr(sht.range(cell), "value", calling_name))
        app = self.book.app
        self._com(app.calculate)
        # ExportAsFixedFormat(Type=PDF, Filename, Quality=standard, IncludeDocProperties, IgnorePrintAreas=False)
        self._com(lambda: sht.api.ExportAsFixedFormat(0, str(Path(path).resolve()), 0, True, False),
                  timeout=max(self.busy_timeout, 60.0), transient=False)  # fmt: skip

    # --- the tool's copy of a time card (app/cardcopy.py) ---

    def card_copy_open(self, sheet: str, page=None, epf_on: bool = True):
        """A hidden workbook of the tool's own, with the card's look: its formats (merged cells,
        borders, fonts), column widths, row heights, pictures and page setup. Excel refusing to
        copy from the protected card: said, and the card prints as before."""
        from app.cardcopy import CardCopy, header_text

        src = self._sheet(sheet)
        values, _ = self.card_block(sheet)
        found_cell, epf_style = self._com(lambda: self._epf_cell(src, values))
        app = self.book.app

        def build() -> CardCopy:
            epf_cell = found_cell  # its own name here: build() changes it (the merged box's first cell)
            ps = src.api.PageSetup
            # A1:K45 only: Excel can give the print area with the sheet's name ('Time Card'!$B$1:$I$42),
            # which on the copy would point back at the card itself
            area = str(ps.PrintArea or "") or str(src.api.UsedRange.Address)
            area = area.split(",")[0].split("!")[-1].replace("$", "").replace("'", "").strip()
            if not re.fullmatch(r"[A-Z]{1,3}\d+(:[A-Z]{1,3}\d+)?", area):
                raise WorkbookError(f"{sheet}: print area {area!r} not understood. Choose \"Excel's card\".")
            if ":" not in area:
                area = f"{area}:{area}"
            if epf_cell and epf_on:  # the EPF row above the print area: printed when the EPF No. is
                er = int(re.search(r"\d+", epf_cell).group())
                top_m = re.match(r"([A-Z]+)(\d+)(.*)", area)
                if er < int(top_m.group(2)):
                    area = f"{top_m.group(1)}{er}{top_m.group(3)}"
            nb = app.books.add()
            try:
                nb.api.Windows(1).Visible = False
            except Exception:
                pass
            try:  # never saved: not by Excel's AutoRecover either, during a long run or a crash
                nb.api.EnableAutoRecover = False
            except Exception:
                pass
            dst = nb.sheets[0]
            try:
                dst.api.Name = sheet  # a header's sheet name code (&A) prints the card's name
            except Exception:
                pass
            if str(dst.api.Parent.Name) != str(nb.api.Name) or str(nb.api.Name) == str(self.book.api.Name):
                self._close_own_copy(nb)
                raise WorkbookError("The tool's copy did not open as a workbook of its own. Choose \"Excel's card\".")
            # The tool's card, made once per print queue: Excel's look first (theme fonts and colours,
            # the default font that column widths are measured in), then the exact sizes, then the
            # card itself, then its pictures and lines where they are on Excel's card.
            _match_look(self.book.api, nb.api)
            rng = src.api.Range(area)
            last_row = int(rng.Row) + int(rng.Rows.Count) - 1
            last_col = int(rng.Column) + int(rng.Columns.Count) - 1
            size_diff = _match_sizes(src.api, dst.api, last_row, last_col)
            try:
                src.api.Range(area).Copy(dst.api.Range(area))  # formats, merged cells, pictures
            except Exception as exc:
                self._close_own_copy(nb)
                raise WorkbookError(
                    f"Excel would not copy {sheet} for the tool's copy ({exc}). Choose \"Excel's card\" to print as before."
                ) from exc
            _place_shapes(src.api, dst.api)
            if epf_cell:
                if epf_style:  # an EPF box that never held anything: dressed like the NIC No. value
                    dst.api.Range(epf_style).MergeArea.Copy(dst.api.Range(epf_cell))
                    dst.api.Range(epf_cell).MergeArea.Cells(1, 1).Font.ColorIndex = 1  # black, not hidden
                # the box's own cell (top left when merged): the check leaves it out
                epf_cell = str(dst.api.Range(epf_cell).MergeArea.Cells(1, 1).Address).replace("$", "")
            d = dst.api.PageSetup
            try:
                app.api.PrintCommunication = False
            except Exception:
                pass
            try:
                for prop in ("Orientation", "PaperSize", "LeftMargin", "RightMargin", "TopMargin",
                             "BottomMargin", "HeaderMargin", "FooterMargin", "CenterHorizontally",
                             "CenterVertically", "BlackAndWhite", "PrintGridlines", "PrintHeadings",
                             "Order", "FirstPageNumber",
                             "DifferentFirstPageHeaderFooter", "OddAndEvenPagesHeaderFooter",
                             "ScaleWithDocHeaderFooter", "AlignMarginsHeaderFooter"):  # fmt: skip
                    try:
                        setattr(d, prop, getattr(ps, prop))
                    except Exception:
                        pass
                # headers and footers, as Excel prints them on the card (file name and folder: the
                # workbook's, not the copy's); their pictures (a logo) too
                parts = ("LeftHeader", "CenterHeader", "RightHeader", "LeftFooter", "CenterFooter", "RightFooter")
                book_name, folder = str(self.book.api.Name), str(self.book.api.Path or "")
                for part in parts:
                    try:
                        setattr(d, part, header_text(str(getattr(ps, part) or ""), book_name, folder))
                    except Exception:
                        pass
                    try:
                        pic = getattr(ps, part + "Picture")
                        if str(pic.Filename or ""):
                            getattr(d, part + "Picture").Filename = pic.Filename
                    except Exception:
                        pass
                for which in ("FirstPage", "EvenPage"):  # the first page's / even pages' own, if set
                    for part in parts:
                        try:
                            text = str(getattr(getattr(ps, which), part).Text or "")
                            getattr(getattr(d, which), part).Text = header_text(text, book_name, folder)
                        except Exception:
                            pass
                zoom = ps.Zoom
                if isinstance(zoom, (int, float)) and not isinstance(zoom, bool) and zoom:
                    d.Zoom = zoom
                else:
                    d.Zoom = False
                    d.FitToPagesWide = ps.FitToPagesWide
                    d.FitToPagesTall = ps.FitToPagesTall
                if page is not None:  # the tool's own page setup for this card (A4, fit, black and white)
                    _apply_page(d, page)  # Move up (mm): after the card is measured (card_copy_centre)
                try:  # draft quality prints without most lines and pictures: never on the copy
                    d.Draft = False
                except Exception:
                    pass
                try:  # one card on one page: no rows repeated at its top (they sat it low)
                    d.PrintTitleRows = ""
                    d.PrintTitleColumns = ""
                except Exception:
                    pass
                d.PrintArea = area
            finally:
                try:
                    app.api.PrintCommunication = True
                except Exception:
                    pass
            blank = self._invisible_text(src, area) - {epf_cell}
            _hide_unseen_shapes(dst)  # a white line or text box: not printed black in black and white
            if bool(d.BlackAndWhite):  # Excel prints white lines black too: not on the copy
                self._clear_white_borders(dst, area)
                _solid_black(dst.api, area)  # greys and hairlines: solid black, not faint dots
            # what is printed, centred: without empty rows and columns at the edges
            keep = {epf_cell} if epf_cell and epf_on else set()
            area = _visible_extent(src.api, dst.api, area, blank, keep)
            d.PrintArea = area
            return CardCopy(sheet=sheet, area=area, epf_cell=epf_cell, book=nb, dst=dst, epf_on=epf_on,
                            hidden=self._under_merges(dst, area), blank=blank, size_diff=size_diff)  # fmt: skip

        return self._com(build, timeout=max(self.busy_timeout, 60.0), transient=False)

    def card_copy_fill(self, copy, cell: str, calling_name: str, epf) -> None:
        """This worker's card: Excel fills the card, its values go into the copy, then the EPF.
        Then the check: the card shows this worker, and the copy read back holds what Excel's card
        holds in every cell (the EPF box aside); else CardCheckError and the card is not printed."""
        from app.cardcopy import CardCheckError, card_mismatch, shows_name

        src = self._sheet(copy.sheet)
        try:
            self._com(lambda: setattr(src.range(cell), "value", calling_name))
        except WorkbookError as exc:
            raise type(exc)(f"Putting {calling_name} in {copy.sheet} {cell}: {exc}") from exc
        self._com(self.book.app.calculate)
        # Excel's raw values (dates and times as numbers: the copy has the card's formats); an error
        # cell comes as its code and is written as its text (#N/A)
        raw = self._com(lambda: src.api.Range(copy.area).Value2)
        rows = raw if isinstance(raw, tuple) else ((raw,),)
        vals = tuple(tuple(_copy_value(v) for v in row) for row in rows)
        if copy.blank:  # text no one can see: left empty (black and white would print it black)
            b_top, b_left = _a1_rc(copy.area.split(":")[0])
            vals = tuple(
                tuple(None if f"{index_to_col(b_left + j)}{b_top + i}" in copy.blank else v for j, v in enumerate(row))
                for i, row in enumerate(vals)
            )
        def clear() -> None:  # the last worker's card off the tool's card first
            try:
                copy.dst.api.Range(copy.area).ClearContents()
            except Exception:  # a merged box cut by the print area: the values below replace all
                pass

        self._com(clear)
        # Excel's card can change a row's height for a worker (a long name that wraps): the
        # tool's card takes this card's heights
        top, left = _a1_rc(copy.area.split(":")[0])
        heights = self._com(lambda: _sync_heights(src.api, copy.dst.api, top, top + len(rows) - 1))
        try:
            self._com(lambda: setattr(copy.dst.api.Range(copy.area), "Value2", vals))
        except WorkbookError as exc:
            raise type(exc)(f"Writing the tool's copy ({copy.area}): {exc}") from exc
        if epf is not None and copy.epf_cell:  # the top-left cell when it is merged
            def put() -> None:
                c = copy.dst.api.Range(copy.epf_cell).MergeArea.Cells(1, 1)
                if epf and c.NumberFormat != "@":
                    c.NumberFormat = "@"  # as typed: leading zeros kept, no 1.2E+04
                c.Value2 = epf or None

            self._com(put)
        try:  # nothing to save: Excel does not ask "Save changes to Book2?" if left open
            copy.book.api.Saved = True
        except Exception:
            pass
        shown = self._com(lambda: src.api.Range(cell).Value2)
        if not shows_name(shown, calling_name):
            raise CardCheckError(
                f"Check failed, {calling_name} not printed: Excel's card shows {shown!r} in {cell}, "
                "not this calling name. Press Continue to try again."
            )
        if heights:
            raise CardCheckError(
                f"Check failed, {calling_name} not printed: row {heights[0]} on the tool's copy is "
                f"{heights[2]:.2f} pt high, on Excel's card {heights[1]:.2f} pt. Press Continue to try again."
            )
        back = self._com(lambda: copy.dst.api.Range(copy.area).Value2)
        back_rows = back if isinstance(back, tuple) else ((back,),)
        diff = card_mismatch(rows, back_rows, copy.area, copy.hidden | copy.blank | {copy.epf_cell})
        if diff:
            where, card_v, copy_v = diff
            raise CardCheckError(
                f"Check failed, {calling_name} not printed: {where} on the tool's copy is "
                f"{copy_v!r}, Excel's card has {card_v!r}. Choose \"Excel's card\" for this one, or "
                "press Continue to try again."
            )

    @staticmethod
    def _invisible_text(src: Any, area: str) -> set[str]:
        """Cells of the card whose text cannot be seen: white (or nearly), or the colour of the
        cell's own fill. A row in one font colour is looked at in one call."""
        top, left = _a1_rc(area.split(":")[0])
        rng = src.api.Range(area)
        rows, cols = int(rng.Rows.Count), int(rng.Columns.Count)
        out: set[str] = set()

        def unseen(cell: Any) -> bool:
            color = cell.Font.Color
            if color is None:  # mixed colours in one cell: shown
                return False
            inner = cell.Interior
            filled = int(inner.Pattern) != -4142
            if _whiteish(color):  # white text: unseen on white paper, seen on a dark fill
                return not filled or _whiteish(inner.Color)
            return filled and inner.Color == color  # text the colour of its fill

        for r in range(top, top + rows):
            line = src.api.Range(f"{index_to_col(left)}{r}:{index_to_col(left + cols - 1)}{r}")
            color = line.Font.Color
            if color is not None and not _whiteish(color) and line.Interior.Color != color:
                continue  # one visible colour across the row
            for c in range(left, left + cols):
                cell = src.api.Cells(r, c)
                if unseen(cell):
                    out.add(f"{index_to_col(c)}{r}")
        return out

    @staticmethod
    def _clear_white_borders(dst: Any, area: str) -> None:
        """Black and white prints every line black, white ones too: the copy has no white lines
        (left, top, bottom, right and the lines inside)."""
        top, left = _a1_rc(area.split(":")[0])
        rng = dst.api.Range(area)
        rows, cols = int(rng.Rows.Count), int(rng.Columns.Count)

        def clear(target: Any, edges: tuple[int, ...]) -> bool:
            """True: done; False: mixed colours, look closer."""
            mixed = False
            for e in edges:
                b = target.Borders(e)
                color = b.Color
                if color is None:
                    mixed = True
                elif _whiteish(color) and b.LineStyle != -4142:
                    b.LineStyle = -4142  # no line
            return not mixed

        for r in range(top, top + rows):
            line = dst.api.Range(f"{index_to_col(left)}{r}:{index_to_col(left + cols - 1)}{r}")
            if not clear(line, (7, 8, 9, 10, 11)):  # left, top, bottom, right, inside
                for c in range(left, left + cols):
                    clear(dst.api.Cells(r, c), (7, 8, 9, 10))

    @staticmethod
    def _under_merges(dst: Any, area: str) -> set[str]:
        """The cells of the copy hidden under a merged box (all but its first cell). Rows without
        a merged cell are passed over in one call each."""
        rng = dst.api.Range(area)
        top, left = int(rng.Row), int(rng.Column)
        rows, cols = int(rng.Rows.Count), int(rng.Columns.Count)
        out: set[str] = set()
        for r in range(top, top + rows):
            line = dst.api.Range(f"{index_to_col(left)}{r}:{index_to_col(left + cols - 1)}{r}")
            if line.MergeCells is False:
                continue
            c = left
            while c < left + cols:
                m = dst.api.Cells(r, c).MergeArea
                mr, mc = int(m.Row), int(m.Column)
                nr, nc = int(m.Rows.Count), int(m.Columns.Count)
                if nr > 1 or nc > 1:
                    for rr in range(mr, mr + nr):
                        for cc in range(mc, mc + nc):
                            if (rr, cc) != (mr, mc):
                                out.add(f"{index_to_col(cc)}{rr}")
                c = max(c + 1, mc + nc)
        return out

    @staticmethod
    def _epf_cell(src: Any, values) -> tuple[str | None, str | None]:
        """Where the EPF number goes: the empty box in front of the "EPF No." label, in the column
        of the NIC No. value below it (D1 on both cards); without a NIC No. line, the cell right
        after the label. Never a filled cell further along the row (G1 holds the calling name).
        Also the NIC No. value cell, whose look (font, size, alignment) the empty box is given."""
        from app.timecards import EPF_LABEL, NIC_LABEL, label_at

        def after(r: int, c: int) -> int:  # first column (from 1) right of the label's merged cells
            m = src.api.Cells(r + 1, c + 1).MergeArea
            return int(m.Column) + int(m.Columns.Count)

        def filled(r: int, col: int) -> bool:
            cell = src.api.Cells(r + 1, col)
            return bool(cell.HasFormula) or bool(str(cell.Value2 or "").strip())

        pos = label_at(values, EPF_LABEL)
        if pos is None:
            return None, None
        r, c = pos
        col, style = after(r, c), None
        if nic := label_at(values, NIC_LABEL, (r + 1, r - 1, r + 2)):
            s = after(*nic)
            nic_col = next((x for x in range(s, s + 6) if filled(nic[0], x)), s)
            if nic_col >= col:  # the NIC No. value's column, not inside the EPF label
                col = nic_col
            style = f"{index_to_col(col)}{nic[0] + 1}"
        return f"{index_to_col(col)}{r + 1}", style

    def card_copy_print(self, copy, copies: int = 1) -> None:
        app = self.book.app
        wait = max(self.busy_timeout, PRINT_PATIENCE)
        self._com(lambda: copy.dst.api.PrintOut(Copies=copies), timeout=wait, transient=False)
        self._wait_ready(app, wait)

    def card_copy_centre(self, copy, shift_up_mm: float = 0.0):
        """Put the tool's card in the middle of the page by measuring it: saved as a PDF exactly as
        it prints, the ink found on the page, the margins moved so the space above equals the
        space below and left equals right (their sum kept: the size on paper does not change),
        measured again, at most three times. Down the page and across only where the page setup
        says centre. Then ``shift_up_mm`` (for a printer that prints low). Returns where the card
        is (app.inkbox.InkBox), None if it could not be measured (Excel's centring stays)."""
        import tempfile

        from app import inkbox
        from app.cardcopy import remove_folder

        if not inkbox.available():
            return None
        folder = Path(tempfile.mkdtemp(prefix="ltc-"))
        try:
            def measure():
                pdf = folder / "m.pdf"
                pdf.unlink(missing_ok=True)
                self.card_copy_pdf(copy, pdf)
                return inkbox.ink_box(pdf)

            def move(ps, down: float, right: float) -> None:
                if ps.CenterVertically and abs(down) >= 0.5:
                    top, bottom = float(ps.TopMargin), float(ps.BottomMargin)
                    d = max(-bottom, min(top, down))
                    ps.TopMargin, ps.BottomMargin = top - d, bottom + d
                if ps.CenterHorizontally and abs(right) >= 0.5:
                    left, right_m = float(ps.LeftMargin), float(ps.RightMargin)
                    d = max(-right_m, min(left, right))
                    ps.LeftMargin, ps.RightMargin = left - d, right_m + d

            ps = copy.dst.api.PageSetup
            box = None
            for _ in range(3):
                box = self._com(measure, timeout=max(self.busy_timeout, 60.0), transient=False)
                if box is None:
                    return None
                down, right = box.off_centre()
                if (abs(down) < 0.7 or not ps.CenterVertically) and (abs(right) < 0.7 or not ps.CenterHorizontally):
                    break
                self._com(lambda: move(ps, down, right))
            else:
                box = self._com(measure, timeout=max(self.busy_timeout, 60.0), transient=False)
            if shift_up_mm:
                self._com(lambda: _shift_up(ps, shift_up_mm))
            try:
                copy.book.api.Saved = True
            except Exception:
                pass
            return box
        except Exception as exc:  # measuring is a help: printing goes on with Excel's centring
            log.warning("time card %s: not measured (%s); Excel's centring used", copy.sheet, exc)
            return None
        finally:
            remove_folder(folder)

    def card_copy_pdf(self, copy, path: Path) -> None:
        self._com(lambda: copy.dst.api.ExportAsFixedFormat(0, str(Path(path).resolve()), 0, True, False),
                  timeout=max(self.busy_timeout, 60.0), transient=False)  # fmt: skip

    def card_copy_close(self, copy) -> None:
        try:
            self._com(lambda: self._close_own_copy(copy.book))
        except Exception:  # already gone
            pass

    def _close_own_copy(self, nb: Any) -> None:
        """The one close in the tool: its own card copy, a new book never saved (no path), never
        the workbook in use or any other open file."""
        if nb is None or nb.name == self.book.name or str(nb.api.Path or ""):
            return
        nb.api.Close(SaveChanges=False)  # tool's own unsaved card copy only

    def _wait_ready(self, app: Any, timeout: float) -> None:
        """After PrintOut Excel goes on spooling (its "Printing…" box) and turns calls away: wait
        until it is ready again, so the next card or entry does not find it busy."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if app.api.Ready:
                    return
            except AttributeError:  # not real Excel (tests)
                return
            except Exception as exc:
                if not is_transient_error(exc):
                    return  # the next call reports it
            time.sleep(0.25)

    def save(self) -> None:
        # A workbook never saved to a file (Excel's recovered copy, a new book) has no folder:
        # xlwings would then save it in the tool's own working folder, where nobody looks.
        if self.full_path is None:
            raise WorkbookError(
                f"{self.name} has never been saved to a file (Excel's recovered copy?). In Excel, "
                "use File > Save As and save it over your workbook file, then choose it again here."
            )
        self._com(self.book.save)

    def has_unsaved_changes(self) -> bool:
        """Excel's own flag: anything changed since the workbook was last saved (typed in Excel
        or written by the tool). Asked briefly: a busy Excel answers next time."""
        return not self._com(lambda: self.book.api.Saved, timeout=2.0)

    def save_copy(self, path: Path) -> None:
        path = Path(path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._com(lambda: self.book.api.SaveCopyAs(str(path)))
