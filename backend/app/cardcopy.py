"""The tool's copy of a time card: printed instead of Excel's card.

Excel still fills the card: the tool puts each calling name into the card's calling name cell
(not locked, as before) and Excel works out the rest. Then the tool copies the card into a hidden
workbook of its own, not protected: its formats, column widths, row heights, pictures and page
setup once per run, and each worker's values; on the External card it writes the worker's EPF
number from Labour Detail into the cell beside "EPF No.". That copy is printed (or shown in the
preview); the workbook in use is not changed (no formula edited, no password needed). The copy
is closed without saving when the run or the preview ends.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CardCopy:
    sheet: str  # the card sheet copied
    area: str  # its print area (or used range), e.g. "A1:K45"
    epf_cell: str | None  # beside "EPF No." (None: not found)
    book: Any = None  # the hidden workbook (Excel), or the practice stand-in's record
    dst: Any = None  # its sheet
    filled: dict = field(default_factory=dict)  # practice: what was written last
    # cells hidden under a merged box (not its first cell): never printed, and Excel keeps only the
    # first cell's value on the copy, so the check leaves them out (C6 under "Site" B6:C6)
    hidden: set = field(default_factory=set)
    # cells whose text cannot be seen (white, or the colour of the cell's fill: "Checked By" a
    # company stopped using): left empty on the copy, so black and white does not print them black
    blank: set = field(default_factory=set)
    epf_on: bool = True  # made for printing the EPF No. (its row kept in the print area)
    size_diff: float = 0.0
    measured: bool = False  # put in the middle of the page by measuring it (once, on the first card)
    ink: object = None  # app.inkbox.InkBox: where the card is on the page after that  # the largest column width difference left with Excel's card, in points


from app.excel.adapter import WorkbookError  # noqa: E402


class CardCheckError(WorkbookError):
    """The tool's copy differs from Excel's card: the card is not printed (see app/excel)."""


def _cell_at(area: str, r: int, c: int) -> str:
    from app.excel.refs import col_to_index, index_to_col

    m = re.match(r"([A-Z]+)(\d+)", area)
    return f"{index_to_col(col_to_index(m.group(1)) + c)}{int(m.group(2)) + r}"


def _shown(v: Any) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return "" if v is None else str(v)


def card_mismatch(card: Sequence, copy: Sequence, area: str, skip=None):
    """The first cell where the copy (read back) differs from Excel's card (both as Value2), as
    (cell, card's value, copy's value); None: the same everywhere. ``skip``: the EPF box, or a set
    of cells (with the cells hidden under merged boxes)."""
    skip = {skip} if isinstance(skip, str) else set(skip or ())
    if len(card) != len(copy):
        return area, f"{len(card)} rows", f"{len(copy)} rows"
    for r, (a_row, b_row) in enumerate(zip(card, copy)):
        for c in range(max(len(a_row), len(b_row))):
            a = a_row[c] if c < len(a_row) else None
            b = b_row[c] if c < len(b_row) else None
            if a == "":
                a = None
            if a == b or _same_on_paper(a, b):
                continue
            cell = _cell_at(area, r, c)
            if cell not in skip:
                return cell, _shown(a), _shown(b)
    return None


def _same_on_paper(a: Any, b: Any) -> bool:
    if type(a) is int and type(b) is int:  # an Excel error both (#N/A, #SPILL!: codes)
        return True
    # a number on the card, text on the copy (a text-formatted cell): printed the same. Not the
    # other way: text on the card that became a number on the copy (197502400844 -> 1.98E+11)
    return type(a) is float and isinstance(b, str) and _shown(a) == b.strip()


def shows_name(value: Any, calling_name: str) -> bool:
    """The card's calling name cell holds this worker (7000.0 is "7000")."""
    return _shown(value).strip().casefold() == calling_name.strip().casefold()


def remove_folder(path, tries: int = 20, pause: float = 0.25) -> bool:
    """Remove a temporary folder (a preview's PDF), trying again for a few seconds while Windows
    or Excel still holds a file in it. True: gone."""
    import shutil
    import time
    from pathlib import Path

    for _ in range(tries):
        shutil.rmtree(path, ignore_errors=True)
        if not Path(path).exists():
            return True
        time.sleep(pause)
    return False


def header_text(text: str, book_name: str, folder: str) -> str:
    """A header/footer of the card for the copy: the file name (&F) and folder (&Z) codes would
    print the copy's own ("Book2"), so they become the workbook's, as text (& doubled)."""
    if not text:
        return text
    esc = lambda s: s.replace("&", "&&")  # noqa: E731
    text = re.sub(r"(?<!&)&\[?F(ile)?\]?", lambda m: esc(book_name), text, flags=re.I)
    return re.sub(r"(?<!&)&\[?Z(Path)?\]?", lambda m: esc(folder.rstrip("\\/") + "\\"), text, flags=re.I)
