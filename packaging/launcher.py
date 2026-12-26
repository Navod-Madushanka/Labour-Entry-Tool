"""LabourEntryTool.exe (Pattern-Based Labour Entry Assistant): start the tool and open it in the
browser (the Windows package).

Double-clicked a second time while it runs, it only opens the browser. Any error stays on screen
until Enter is pressed, so the window does not just vanish.
"""

from __future__ import annotations

import socket
import sys
import traceback
import webbrowser

NAME = "Pattern-Based Labour Entry Assistant"


def already_running(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def selftest() -> None:
    """``--selftest``: the parts that only load when used (Excel, the file dialog, the readers)
    are in the package. Used by the build (.github/workflows/windows-package.yml)."""
    import importlib

    from app.main import APP

    names = ["app.main", "python_calamine", "pyxlsb", "openpyxl", "uvicorn"]
    if sys.platform == "win32":  # live Excel and the Browse dialog are Windows only
        names += ["xlwings", "win32com.client", "pythoncom", "tkinter.filedialog"]
    for name in names:
        importlib.import_module(name)
    if not (APP / "index.html").exists():
        raise SystemExit(f"entry UI missing: {APP}")
    # the time card measuring: pdfium draws a page with a box at a known place
    import tempfile
    from pathlib import Path

    from app.inkbox import ink_box

    ops = b"0 g 100 150 400 500 re f"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>",
            b"<< /Length %d >>\nstream\n" % len(ops) + ops + b"\nendstream"]  # fmt: skip
    pdf, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(pdf)
    pdf += b"xref\n0 5\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offs)
    pdf += b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % x
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "t.pdf").write_bytes(pdf)
        box = ink_box(Path(d) / "t.pdf")
    if box is None or abs(box.left - 100) > 1 or abs(box.bottom - 150) > 1:
        raise SystemExit(f"time card measuring wrong: {box}")
    names.append("pypdfium2")
    print("selftest ok:", ", ".join(names))


def run() -> None:
    from app.config import load_config
    from app.main import main

    port = load_config().server.port
    if already_running(port):
        print(f"The {NAME} is already running: opening it in the browser.")
        webbrowser.open(f"http://localhost:{port}/")
        return
    print(f"Starting the {NAME}. Keep this window open while you work; close it to stop.")
    main(["--open", *sys.argv[1:]])


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
        sys.exit(0)
    try:
        run()
    except (KeyboardInterrupt, SystemExit):
        pass
    except Exception:
        traceback.print_exc()
        input("\nThe tool stopped because of the error above. Press Enter to close this window.")
