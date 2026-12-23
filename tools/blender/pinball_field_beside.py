"""The new playfield's straight-down render beside the engineer's approved blueprint, and the blueprint's lines over it,
at one scale (plain Python; a headless Chrome draws the page, no window).

  python tools/blender/pinball_field_beside.py --page <decision_page.html> --top <top.png> --out <beside.png>

The page holds the blueprint as an inline SVG in millimetres about the field's middle; top.png is 1.1 px per mm.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
from pathlib import Path

CHROME = Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
PX = 1.1                     # per millimetre, top.png's own scale
VIEW = (-470, -700, 940, 1400)


def main() -> None:
    ap = argparse.ArgumentParser()
    for n in ("page", "top", "out"):
        ap.add_argument("--" + n, required=True, type=Path)
    a = ap.parse_args()
    text = a.page.read_text(encoding="utf-8")
    svg = re.search(r"<svg viewBox=\"-470 -700 940 1400\".*?</svg>", text, re.S).group(0)
    style = "".join(re.findall(r"<style.*?</style>", text, re.S))
    w, h = round(VIEW[2] * PX), round(VIEW[3] * PX)
    iw, ih = 824, 1474
    img = f'<img src="{a.top.resolve().as_uri()}" style="position:absolute;left:{(w - iw) / 2}px;top:{(h - ih) / 2}px">'
    sized = svg.replace("<svg ", f'<svg style="position:absolute;left:0;top:0;width:{w}px;height:{h}px;max-width:none" ', 1)
    cell = f'<div style="position:absolute;top:0;width:{w}px;height:{h}px;overflow:hidden;left:%dpx">%s</div>'
    over = f'<div style="mix-blend-mode:screen;opacity:.75">{sized}</div>'
    page = (f'<!doctype html><meta charset="utf-8">{style}<body style="margin:0;padding:0;max-width:none;background:#0b1216">'
            + cell % (0, sized) + cell % (w, img) + cell % (2 * w, img + over))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        f = Path(tmp) / "beside.html"
        f.write_text(page, encoding="utf-8")
        subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        f"--user-data-dir={tmp}/profile", f"--window-size={3 * w},{h}", f"--screenshot={a.out.resolve()}",
                        f.as_uri()], check=True, capture_output=True, timeout=60)
    print(a.out.resolve(), a.out.stat().st_size)


if __name__ == "__main__":
    main()
