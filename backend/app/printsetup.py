"""Printing time cards from the tool: the printer and the card's page setup, and a preview.

Two page setups: the tool's copy of a card (app/cardcopy.py) has its own, kept in the tool for each
workbook kind and card sheet (A4, fitted on one page, black and white until changed); Excel's card
(the other choice) uses the time card sheet's own (Excel's Page Layout), saved in the workbook. The preview is
Excel's own print of the card as a PDF, with a worker's calling name in it: exactly what will come
out of the printer. Two things Excel cannot set are left to the printer's own settings: printing on
both sides, and the paper tray.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Orientation = Literal["portrait", "landscape"]
Paper = Literal["A4", "A5", "A3", "Letter", "Legal"]
Fit = Literal["page", "width", "none"]
Margins = Literal["normal", "narrow", "wide", "custom"]

# Excel's numbers for them (XlPaperSize, XlPageOrientation)
PAPER = {"A4": 9, "A5": 11, "A3": 8, "Letter": 1, "Legal": 5}
ORIENTATION = {"portrait": 1, "landscape": 2}
# Excel's margin presets, in inches: (left/right, top/bottom, header/footer)
MARGINS = {"normal": (0.7, 0.75, 0.3), "narrow": (0.25, 0.75, 0.3), "wide": (1.0, 1.0, 0.5)}
# paper sizes in points (1/72 inch), portrait: for the practice preview
PAPER_POINTS = {"A4": (595, 842), "A5": (420, 595), "A3": (842, 1191), "Letter": (612, 792), "Legal": (612, 1008)}


class PageSetup(BaseModel):
    orientation: Orientation = "portrait"
    paper: Paper | None = "A4"  # None: a size the tool does not name (left as it is)
    fit: Fit = "page"  # the card on one page, the width on one page, or a percentage
    zoom: int = Field(100, ge=10, le=400)  # with fit "none"
    margins: Margins = "normal"
    center_h: bool = True
    center_v: bool = False
    black_white: bool = False
    # the tool's copy only: the card moved up (negative: down) on the page, for a printer that
    # prints a little low or high
    shift_up_mm: float = Field(0.0, ge=-30, le=30)


# the tool's copy of a card, until changed in the preview: A4, the card fitted on one page, black and
# white, in the middle of the page (equal margins, centred across and down); orientation as on
# Excel's card. Excel's card's own margins can be uneven (more at the top): the card sat low.
TOOL_DEFAULTS = {"paper": "A4", "fit": "page", "black_white": True, "margins": "normal",
                 "center_h": True, "center_v": True}  # fmt: skip


class PrintSetupView(BaseModel):
    printers: list[str]  # the printers installed on this PC
    printer: str | None  # the one Excel prints to now
    page: PageSetup
    practice: bool = False


def margins_of(left_in: float) -> Margins:
    for name, (lr, _tb, _hf) in MARGINS.items():
        if abs(left_in - lr) < 0.02:
            return name  # type: ignore[return-value]
    return "custom"


def simple_pdf(lines: list[str], width: int, height: int, title: str = "") -> bytes:
    """A one-page PDF with lines of text in a box (the practice preview; no library needed)."""

    def esc(t: str) -> str:
        return t.encode("latin-1", "replace").decode("latin-1").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    m = 36
    ops = [f"0.6 w {m} {m} {width - 2 * m} {height - 2 * m} re S"]
    y = height - m - 30
    if title:
        ops.append(f"BT /F1 16 Tf {m + 14} {y} Td ({esc(title)}) Tj ET")
        y -= 28
    for line in lines:
        ops.append(f"BT /F1 11 Tf {m + 14} {y} Td ({esc(line)}) Tj ET")
        y -= 17
    stream = "\n".join(ops).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
