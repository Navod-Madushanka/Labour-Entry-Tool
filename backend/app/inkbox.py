"""Where the ink is on a printed page: the tool's copy of a card is saved as a PDF exactly as it would
print, the page is drawn, and the first and last rows and columns with anything dark in them are
found. Used to put the card in the middle of the page whatever the card: Excel's own centring
counts empty rows, white text and the like, which do not show on paper.

pypdfium2 (the PDF engine in Chrome) draws the page; it is in the Windows package. Without it the
tool keeps Excel's centring."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

SCALE = 3  # 216 dots per inch: a dot is 0.12 mm
DARK = 230  # 0 black .. 255 white: lighter than this is paper (a light grey fill still counts)


@dataclass(frozen=True)
class InkBox:
    """Points (1/72 inch) from the page's edges to the ink: what is above, below, left and right."""

    page_w: float
    page_h: float
    top: float
    bottom: float
    left: float
    right: float

    def off_centre(self) -> tuple[float, float]:
        """How far (points) the ink is below the middle, and right of it."""
        return (self.top - self.bottom) / 2, (self.left - self.right) / 2

    def mm(self) -> str:
        f = 25.4 / 72
        return (f"top {self.top * f:.1f} mm, bottom {self.bottom * f:.1f} mm, "
                f"left {self.left * f:.1f} mm, right {self.right * f:.1f} mm")  # fmt: skip


def available() -> bool:
    try:
        import pypdfium2  # noqa: F401
    except Exception:
        return False
    return True


def ink_box(pdf: Path, page_no: int = 0) -> InkBox | None:
    """The ink on that page of the PDF; None if the page is blank."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    try:
        page = doc[page_no]
        page_w, page_h = page.get_size()
        bitmap = page.render(scale=SCALE, grayscale=True)
        try:
            w, h, stride = bitmap.width, bitmap.height, bitmap.stride
            data = bytes(bitmap.buffer)
            per_px = max(1, stride // w) if w else 1  # grey: 1 byte a dot (some builds give BGR)
        finally:
            bitmap.close()
        page.close()
    finally:
        doc.close()
    dark = bytes(1 if i < DARK else 0 for i in range(256))
    first = last = None
    lo, hi = w, -1
    for y in range(h):
        row = data[y * stride: y * stride + w * per_px]
        if per_px > 1:
            row = row[::per_px]  # one channel is enough: black and white or grey
        if min(row) >= DARK:
            continue
        marks = row.translate(dark)
        lo = min(lo, marks.find(1))
        hi = max(hi, marks.rfind(1))
        if first is None:
            first = y
        last = y
    if first is None:
        return None
    sx, sy = page_w / w, page_h / h
    return InkBox(page_w=page_w, page_h=page_h, top=first * sy, bottom=page_h - (last + 1) * sy,
                  left=lo * sx, right=page_w - (hi + 1) * sx)  # fmt: skip
