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
