"""The pinball field's contract (art #412, Gate 1): reads the game's table scene (prime-game
levels/pinball/pinball_table.tscn, the approved blueprint of prime-game#1741) as text, in plain Python, and writes or
checks the [bodies] and [inserts] tables of tools/blender/pinball_field_dims.toml. Those two tables are never edited by
hand: the scene is the truth for places, sizes and names (the host simulates its collision).

    $PYTHON_BIN tools/blender/pinball_field_contract.py --scene <pinball_table.tscn> [--write]

Without --write it compares and exits 1 on any difference. Lengths are in centimetres in the table's frame (x right,
z toward the player, y up, the field's top at y 0); yaw is degrees about +y, as Godot turns.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
import tomllib
from pathlib import Path

DIMS = Path(__file__).with_name("pinball_field_dims.toml")
MARK = "# --- from the game's scene, written by pinball_field_contract.py; never by hand ---"
TOL = 0.002      # cm or degrees: the scene's floats, rounded to 3 places


def parse(text: str) -> tuple[dict, dict, dict]:
    """(bodies, inserts, markers) of the scene: {name: {...}} in cm and degrees."""
    subs, bodies, inserts, markers = {}, {}, {}, {}
    for block in re.split(r"\n(?=\[)", text):
        head = block.splitlines()[0]
        props = dict(re.findall(r"^([\w/]+) = (.+)$", block, re.M))
        if head.startswith("[sub_resource"):
            kind, sid = re.search(r'type="(\w+)" id="(\w+)"', head).groups()
            if kind == "BoxShape3D":
                subs[sid] = {"box": [float(v) * 100 for v in re.findall(r"[-\d.e]+", props["size"].split("(")[1])]}
            elif kind == "CylinderShape3D":
                subs[sid] = {"cyl": [float(props["radius"]) * 100, float(props["height"]) * 100]}
            continue
        if not head.startswith("[node"):
            continue
        name = re.search(r'name="([^"]+)"', head).group(1)
        parent = re.search(r'parent="([^"]+)"', head)
        kind = re.search(r'type="(\w+)"', head)
        kind = kind.group(1) if kind else ""                       # an instance: strange() names it
        at, yaw = [0.0, 0.0, 0.0], 0.0
        if "transform" in props:
            t = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", props["transform"].split("(")[1])]
            at = [v * 100 for v in t[9:]]
            yaw = math.degrees(math.atan2(t[2], t[0]))
        if kind in ("StaticBody3D", "AnimatableBody3D"):
            bodies[name] = {"kind": props.get("metadata/kind", "").strip('"') or
                            ("flipper" if kind == "AnimatableBody3D" else "wall"), "at": at, "yaw": yaw}
            if "metadata/tip_radius_m" in props:
                bodies[name]["tip_r"] = float(props["metadata/tip_radius_m"]) * 100
        elif kind == "CollisionShape3D":
            shape = re.search(r'SubResource\("(\w+)"\)', props["shape"]).group(1)
            bodies[parent.group(1)].update(subs[shape])
            if any(abs(v) > 1e-6 for v in at):
                bodies[parent.group(1)]["shape_at"] = at
        elif kind == "Marker3D":
            (inserts if name.startswith("Insert") else markers)[name] = {"at": at}
    return bodies, inserts, markers


def strange(text: str) -> list[str]:
    """What the scene holds that parse() does not read, so that no layout change passes unseen: a moved parent, a body that
    is tilted, scaled or mirrored, a turned insert, a turned or switched-off shape, a body with no shape or a second one, a
    body inside another, another kind of node."""
    found, plain, shapes = [], {"."}, {}
    for block in re.split(r"\n(?=\[)", text):
        head = block.splitlines()[0]
        if not head.startswith("[node"):
            continue
        props = dict(re.findall(r"^([\w/]+) = (.+)$", block, re.M))
        name = re.search(r'name="([^"]+)"', head).group(1)
        kind = re.search(r'type="(\w+)"', head)
        kind = kind.group(1) if kind else "an instance"
        if kind not in ("Node3D", "StaticBody3D", "AnimatableBody3D", "CollisionShape3D", "Marker3D"):
            found.append(f"{name}: {kind} is no kind of node the art knows")
        parent = re.search(r'parent="([^"]+)"', head)
        parent = parent.group(1) if parent else "."
        t = [float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", props.get("transform", "").partition("(")[2])][:9]
        t = t or [1, 0, 0, 0, 1, 0, 0, 0, 1]

        def turned(by: tuple) -> bool:
            return any(abs(v - w) > 1e-5 for v, w in zip(t, by))
        if kind == "Node3D":
            plain.add(name)
            if "transform" in props:
                found.append(f"{name}: a parent is moved, so all it holds is")
        elif kind in ("StaticBody3D", "AnimatableBody3D"):
            shapes[name] = 0
            size = math.hypot(t[0], t[2]) or 1.0
            c, s = t[0] / size, t[2] / size
            if turned((c, 0, s, 0, 1, 0, -s, 0, c)):
                found.append(f"{name}: a body tilted, scaled or mirrored; the art knows only a turn about y")
        elif kind == "Marker3D" and turned((1, 0, 0, 0, 1, 0, 0, 0, 1)):
            found.append(f"{name}: a turned or scaled marker")
        elif kind == "CollisionShape3D":
            if turned((1, 0, 0, 0, 1, 0, 0, 0, 1)):
                found.append(f"{name} of {parent}: a turned or scaled shape")
            if props.get("disabled") == "true":
                found.append(f"{name} of {parent}: a shape switched off")
            shapes[parent] = shapes.get(parent, 0) + 1
        if kind in ("StaticBody3D", "AnimatableBody3D", "Marker3D") and parent not in plain:
            found.append(f"{name}: it hangs on {parent}, so it moves with it")
    return found + [f"{body}: {n} shapes, not one" for body, n in shapes.items() if n != 1]


def fmt(v) -> str:
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, list):
        return "[" + ", ".join(fmt(x) for x in v) + "]"
    return f"{round(v, 3) + 0.0:g}"


def table(tables: tuple[dict, dict, dict]) -> str:
    out = [MARK]
    for title, rows in zip(("bodies", "inserts", "markers"), tables):
        out += ["", f"[{title}]"]
        out += [f"{n} = {{ " + ", ".join(f"{k} = {fmt(v)}" for k, v in row.items()) + " }" for n, row in rows.items()]
    return "\n".join(out) + "\n"


def differences(dims: dict, tables: tuple[dict, dict, dict]) -> list[str]:
    """Every element of the scene the dims lack, have in excess, or hold with another number."""
    found = []

    def same(a, b) -> bool:
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        if isinstance(a, str) or isinstance(b, str):
            return a == b
        return abs(a - b) <= TOL
    for title, rows in zip(("bodies", "inserts", "markers"), tables):
        have = dims.get(title, {})
        found += [f"{title}: {n} is in the scene, not in the dims" for n in rows if n not in have]
        found += [f"{title}: {n} is in the dims, not in the scene" for n in have if n not in rows]
        for n in rows.keys() & have.keys():
            for k in rows[n].keys() | have[n].keys():
                if k not in rows[n] or k not in have[n] or not same(rows[n][k], have[n][k]):
                    found.append(f"{title}: {n}.{k}: scene {rows[n].get(k)}, dims {have[n].get(k)}")
    return sorted(found)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    scene = args.scene.read_text(encoding="utf-8")
    odd = strange(scene)
    tables = parse(scene)
    if args.write:
        text = DIMS.read_text(encoding="utf-8")
        DIMS.write_text(text.split(MARK)[0].rstrip("\n") + "\n\n" + table(tables), encoding="utf-8", newline="\n")
    found = odd + differences(tomllib.loads(DIMS.read_text(encoding="utf-8")), tables)
    print(*found, sep="\n")
    kinds: dict[str, int] = {}
    for b in tables[0].values():
        kinds[b["kind"]] = kinds.get(b["kind"], 0) + 1
    print(f"PINBALL_CONTRACT bodies {len(tables[0])} {kinds}, inserts {len(tables[1])}, markers {len(tables[2])}, "
          f"differences {len(found)}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
