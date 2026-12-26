"""Finding the ink on a page: a hand-made PDF with one black box at a known place."""

import pytest

from app.inkbox import available, ink_box

pytestmark = pytest.mark.skipif(not available(), reason="pypdfium2 not installed")


def _pdf(path, w, h, ops: bytes):
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R >>" % (w, h),
            b"<< /Length %d >>\nstream\n" % len(ops) + ops + b"\nendstream"]  # fmt: skip
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    path.write_bytes(out)


def test_the_ink_on_an_a4_page(tmp_path):
    p = tmp_path / "card.pdf"
    # A4; a box 400 x 500 points, 100 from the left, 150 from the bottom (PDF counts from the bottom)
    _pdf(p, 595, 842, b"0 g 100 150 400 500 re f")
    box = ink_box(p)
    assert abs(box.left - 100) < 1 and abs(box.right - 95) < 1
    assert abs(box.bottom - 150) < 1 and abs(box.top - 192) < 1
    down, right = box.off_centre()
    assert abs(down - 21) < 1 and abs(right - 2.5) < 1


def test_white_and_blank(tmp_path):
    p = tmp_path / "white.pdf"
    _pdf(p, 595, 842, b"1 g 100 150 400 500 re f")  # white on white: not ink
    assert ink_box(p) is None
