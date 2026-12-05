"""A hand's digits read from the rig for part_check.py's tips-in-the-hand test (prime-game#1782), plain Python (no
bpy), so a hand with four digits, or any count, is tested as the rig has it: every child chain of a side's Hand bone
is a digit. Tests: tools/tests/test_part_check.py."""
from __future__ import annotations

SEGMENTS = ("Metacarpal", "Proximal", "Intermediate", "Distal")  # the contract skeleton's digit bones' suffixes
# part_check.py's capsule test (`hands.pen`): the digits it leaves out both ways (no other digit's tip against their
# capsules, none of their tips against another digit's). The thumb: on the four-digit hand its capsules are as thick
# as the thumb itself (37, 31 and 28 mm: metacarpal, proximal, distal; its mound is weighted to the metacarpal), so
# with the thumb across the fist the index's tip reads 18-28 mm "in" each of them in turn, and the thumb's tip 2.9 mm
# in the index's, while the mesh test (`hands.part_pen`) finds the tips at most 1.3 mm (A) and 0.2 mm (B) in the hand.
# The thumb is left to `hands.part_pen` and the thumb-tucked check, at their limits. The engineer's yes, through the
# director on 2026-12-05 (art#431, PR #434): first "Так, пропусти" (the index's tip in the thumb's metacarpal), then
# "Так, винось палець" (the thumb out of the capsule test both ways). Every finger-against-finger pair stays.
CAPSULE_SKIP = frozenset({"Thumb"})


def digit_name(root: str, side: str) -> str:
    """A digit's name: its root bone's without the side and the segment (`RightThumbMetacarpal` -> `Thumb`)."""
    n = root.removeprefix(side)
    for s in SEGMENTS:
        if n.endswith(s) and len(n) > len(s):
            return n[:-len(s)]
    return n


def digits(parents: dict[str, str | None], side: str, weighted: set[str] | None = None) -> dict[str, list[str]]:
    """Per digit of a side's hand, its bones from the root to the tip: every child of the side's Hand bone, in name
    order, and its longest path down (a branch's shorter arm, such as a nail, is left out). With `weighted` (the bones
    that carry vertices), a leaf bone with none (a rig's `Index4` or `_end` marker) is cut first, again and again, so
    the tip is where the skin ends. Two roots that read as the same digit keep their bones' names apart."""
    kids: dict[str | None, list[str]] = {}
    for b, p in parents.items():
        kids.setdefault(p, []).append(b)

    def down(b: str) -> list[str]:
        """The longest weighted path from b down, the first in name order on a tie; [] for a bare unweighted leaf."""
        best: list[str] = []
        for k in sorted(kids.get(b, [])):
            path = down(k)
            if len(path) > len(best):
                best = path
        if not best and weighted is not None and b not in weighted:
            return []
        return [b] + best

    out: dict[str, list[str]] = {}
    for root in sorted(kids.get(side + "Hand", [])):
        chain = down(root)
        if not chain:
            continue
        name = digit_name(root, side)
        out[name if name not in out else root.removeprefix(side)] = chain
    return out


def tip_bones(chain: list[str]) -> list[str]:
    """A digit's tip bones: its two outer phalanges, the last two bones of a chain of three or more whatever they
    are named (a finger's intermediate and distal, the thumb's proximal and distal: the contract thumb has no
    intermediate, and its proximal phalanx curls into the index as a finger's intermediate does); a two-bone digit,
    the one past its root; a one-bone digit, that bone."""
    return chain[-2:] if len(chain) > 2 else chain[1:] or chain


def capsule_bones(bones: list[str], side: str, tip: str, neighbour: str) -> list[str]:
    """The neighbour digit's bones whose capsules part_check.py's capsule test tests a tip digit's vertices against:
    every bone of that side's neighbour digit (by name, as `finger_bones`); none where the tip digit or the neighbour
    is in `CAPSULE_SKIP` (the pair is then not tested, nor counted)."""
    if tip in CAPSULE_SKIP or neighbour in CAPSULE_SKIP:
        return []
    return [b for b in bones if b.startswith(side + neighbour)]
