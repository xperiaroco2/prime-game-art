"""The pinball playfield's pictures for the likeness gate (art #412, docs/likeness.md), in headless Blender with numpy:
the concept sheet's two views side by side and the build's two renders, each on a plain grey margin, so the gate can cut
every figure from its ground (the straight-down sheet fills its picture, the seat's view runs out of it at the bottom:
both are framed the same way for the concept and the build).

  blender -b ... --python tools/blender/pinball_field_like.py -- <concept_top> <concept_seat> <like_top> <like_seat> <out>
Out: concept.png (top, seat, left to right), build_top.png, build_seat.png, boxes.txt (--concept-boxes).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import pinball_field_art as art  # noqa: E402  (beside this file)

GREY = np.array([0.52, 0.55, 0.58], np.float32)
M = 64


def card(img: np.ndarray, ground: np.ndarray | None) -> np.ndarray:
    """The picture on a grey card with a margin; its own plain ground (near the given colour) becomes the card's."""
    if ground is not None:
        near = np.abs(img - ground).max(-1) < 0.055
        # only the ground joined to the picture's sides and top, never a like colour inside the figure
        keep = np.zeros(near.shape, bool)
        for row in range(near.shape[0]):
            r = near[row]
            a = np.argmin(r) if not r.all() else len(r)
            b = np.argmin(r[::-1]) if not r.all() else len(r)
            keep[row, :a] = True
            if b:
                keep[row, -b:] = True
        img = np.where(keep[..., None], GREY, img)
    out = np.ones((img.shape[0] + 2 * M, img.shape[1] + 2 * M, 3), np.float32) * GREY
    out[M:-M, M:-M] = img
    return out


def main() -> None:
    c_top, c_seat, b_top, b_seat, out = (Path(p) for p in sys.argv[sys.argv.index("--") + 1:][:5])
    out.mkdir(parents=True, exist_ok=True)
    top, seat = card(art.load(c_top), None), art.load(c_seat)
    seat = card(seat, seat[20:60, 20:60].reshape(-1, 3).mean(0))
    h = max(top.shape[0], seat.shape[0])
    sheet = np.ones((h, top.shape[1] + seat.shape[1], 3), np.float32) * GREY
    sheet[:top.shape[0], :top.shape[1]] = top
    sheet[:seat.shape[0], top.shape[1]:] = seat
    art.save(sheet, out / "concept.png")
    (out / "boxes.txt").write_text(f"0,0,{top.shape[1]},{top.shape[0]};{top.shape[1]},0,{seat.shape[1]},{seat.shape[0]}\n", encoding="utf-8")
    b = art.load(b_top)                                                   # it has its margin already
    art.save(b, out / "build_top.png")
    b = art.load(b_seat)
    art.save(card(b, b[20:60, 20:60].reshape(-1, 3).mean(0)), out / "build_seat.png")
    print("PINBALL_LIKE", out)


if __name__ == "__main__":
    main()
