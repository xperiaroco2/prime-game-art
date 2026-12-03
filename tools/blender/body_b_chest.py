"""Body B on the axolotl, round 3 (art#415): her chest shaped toward the approved concept C3S, in Blender.

    blender -b --python body_b_chest.py -- --blend <build>/axolotl_b.blend --settings body_dims/chest_b.toml
        --variant b --out DIR

Round 2's chest followed B.toml's chest rounds (+17 mm at 1130) through D3's station fit, which keeps her own body's
relief: the build read as a flat chest with pec and rib relief, a thin boy at game distance, where C3S shows two
clearly rounded forms. The concept, not that one number, is the target (the director, 2026-12-03). On the build's
rest mesh (world = rest, the front at -y, metres; the settings in mm), body vertices only:

1. **smooth** (`[smooth]`): inside a zone over the chest and the collarbones, eased in over `ease` mm and weighted by
   how far round the trunk's front a vertex lies (by place: the old pecs' undersides face down) and how far its
   surface faces ahead in the level plane (a depth field folds where it turns sideways), the front's depth is replaced by a locally quadratic fit of its neighbours
   (Gaussian weights of `sigma` mm over x and z): any bump narrower than about two sigmas (pecs' edges, ribs, the
   collarbones' ridges) goes, the torso's own curvature stays; `[bridge]`: between z_lo and z_hi the front at each
   x becomes a cubic Hermite from the surface's depth and slope at z_lo to those at z_hi (value and slope meet the
   body at both ends); with `fill_only` the surface only comes forward to it (its hollows filled: the step over the old
   pecs, the ribs' lower edge; taking the old mass away folded its flanks); then `taubin` Taubin rounds over the mesh by the zone's weight;
   `[collar]`: the knob at the collarbone's end (the shoulder's front top in the side view) smoothed by Taubin
   rounds of a Gaussian position average inside its box;
2. **rounds** (the variant): two rounds added along the smoothed surface's normal laid level (no downward share:
   it made them droop), centred at (+-`cx`, `cz`), `depth`
   mm at their centres, `rx` mm wide to each side, `rz_up` up and `rz_dn` down; the profile below and to the sides a
   spheroid's cap sqrt(1 - r^2)^p_dn (a round underside), above a ramp ((1 - r)^2 (1 + 2r))^p_up that meets the upper
   chest with no step, blended by the direction; the move field is then smoothed over `soften` mm so the underside's fold is soft;
3. **weights** (`weight_core`): inside the rounds the skin weights lean toward UpperChest by up to `weight_core` x
   the profile's square root, so a shoulder's swing does not drag a round sideways;
4. normals: the build's custom normals plus the change of the mesh's own smooth normals (zero where nothing moved).

Vertices are moved per position (the GLB splits a vertex at UV and normal seams: every copy moves alike); the head,
the ring and everything outside the zone never move. Writes DIR/axolotl_b.blend and chest.json (the settings, the moves,
the side profile at the rounds' centre and at the middle before and after).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

import bpy
import numpy as np

KEY_DIGITS = 5


def smoothstep(e0: float, e1: float, x):
    t = np.clip((np.asarray(x, dtype=np.float64) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def unique_points(me, mw, verts: list) -> tuple[np.ndarray, np.ndarray]:
    """The distinct positions of `verts` (world, m) and, per vertex in `verts`, its position's index."""
    keys, idx, pts = {}, [], []
    for vi in verts:
        co = mw @ me.vertices[vi].co
        k = tuple(round(c, KEY_DIGITS) for c in co)
        if k not in keys:
            keys[k] = len(pts)
            pts.append(tuple(co))
        idx.append(keys[k])
    return np.array(pts, dtype=np.float64), np.array(idx, dtype=np.int64)


def point_normals(pts: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Area-weighted smooth normals of the merged positions."""
    a, b, c = pts[tris[:, 0]], pts[tris[:, 1]], pts[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    n = np.zeros_like(pts)
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-12)


def loess_depth(px: np.ndarray, pz: np.ndarray, pd: np.ndarray, pw: np.ndarray, tx: np.ndarray, tz: np.ndarray,
                sigma: float) -> np.ndarray:
    """The depth at (tx, tz) from a weighted quadratic fit d ~ 1, x, z, x^2, xz, z^2 of the points (px, pz, pd), each
    weighted by its Gaussian distance (sigma) times pw (how much it faces the front)."""
    out = np.empty(len(tx))
    for s in range(0, len(tx), 400):
        x0, z0 = tx[s:s + 400, None], tz[s:s + 400, None]
        dx, dz = px[None, :] - x0, pz[None, :] - z0
        w = np.exp(-(dx * dx + dz * dz) / (2.0 * sigma * sigma)) * pw[None, :]
        basis = np.stack([np.ones_like(dx), dx, dz, dx * dx, dx * dz, dz * dz], axis=-1)  # (t, n, 6)
        wb = basis * w[..., None]
        ata = np.einsum("tni,tnj->tij", wb, basis) + np.eye(6)[None] * 1e-9
        atb = np.einsum("tni,tn->ti", wb, np.broadcast_to(pd[None, :], dx.shape))
        out[s:s + 400] = np.linalg.solve(ata, atb[..., None])[:, 0, 0]
    return out


def side_profile(pts: np.ndarray, x: float, zs: list, band: float = 0.008) -> list:
    """The front's y (mm) at x for each z (mm): the most forward point within `band` m."""
    row = []
    for z in zs:
        sel = (np.abs(pts[:, 0] - x) < band) & (np.abs(pts[:, 2] - z / 1000.0) < band) & (pts[:, 1] < 0)
        row.append([z, round(float(pts[sel, 1].min()) * 1000.0, 1) if sel.any() else None])
    return row


def silhouette(pts: np.ndarray, zs: list, band: float = 0.006) -> list:
    """The side view's front edge (mm): the most forward body point at each height, any x within the trunk."""
    row = []
    for z in zs:
        sel = (np.abs(pts[:, 2] - z / 1000.0) < band) & (np.abs(pts[:, 0]) < 0.17)
        row.append([z, round(float(pts[sel, 1].min()) * 1000.0, 1) if sel.any() else None])
    return row


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--settings", required=True)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    cfg = tomllib.loads(Path(a.settings).read_text(encoding="utf-8"))
    sm, v = cfg["smooth"], cfg["variants"][a.variant]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    char = [o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("_char")][0]
    me, mw = char.data, char.matrix_world
    body_mat = len(me.materials) - 1
    body = sorted({vi for p in me.polygons if p.material_index == body_mat for vi in p.vertices})
    pts, pidx = unique_points(me, mw, body)
    local = {vi: k for k, vi in enumerate(body)}
    me.calc_loop_triangles()
    tris = np.array([[pidx[local[i]] for i in t.vertices] for t in me.loop_triangles
                     if t.material_index == body_mat], dtype=np.int64)
    n0 = point_normals(pts, tris)
    before = pts.copy()
    mm = 1000.0
    x, z = pts[:, 0] * mm, pts[:, 2] * mm
    # the front by place, not by normal (the old pecs' undersides face down and must be smoothed too): the cosine of a
    # vertex's direction from the trunk's axis (x 0, y axis_y) to straight ahead, from face_min to face_full
    ry = pts[:, 1] * mm - sm["axis_y"]
    cos_front = -ry / np.maximum(np.sqrt(x * x + ry * ry), 1e-6)
    front = smoothstep(sm["face_min"], sm["face_full"], cos_front)
    # and by how far the surface itself faces ahead in the level plane (a depth field folds where it turns sideways:
    # the old pecs' outer side by the armpit; facing down, as their undersides do, is fine)
    hz = -n0[:, 1] / np.maximum(np.hypot(n0[:, 0], n0[:, 1]), 1e-6)
    front *= smoothstep(sm["level_min"], sm["level_full"], hz)
    # vertices bound to the arms never move (the arm hangs beside the chest's side in the rest pose)
    names = {g.index: g.name for g in char.vertex_groups}
    arm = np.zeros(len(pts))
    for k, vi in enumerate(body):
        s = sum(g.weight for g in me.vertices[vi].groups if "Arm" in names[g.group] or "Hand" in names[g.group])
        arm[pidx[k]] = max(arm[pidx[k]], s)
    keep_arm = 1.0 - smoothstep(sm["arm_free"], sm["arm_fixed"], arm)
    e = sm["ease"]
    zone_x = 1.0 - smoothstep(sm["x1"] - e, sm["x1"], np.abs(x))
    zone = (smoothstep(sm["z0"], sm["z0"] + e, z) * (1.0 - smoothstep(sm["z1"] - e, sm["z1"], z))
            * zone_x * front * keep_arm)
    zone[pts[:, 1] > 0.0] = 0.0
    # 1. the relief smoothed: the front depth from the neighbours' local quadratic
    near = (z > sm["z0"] - 3 * sm["sigma"]) & (z < sm["z1"] + 3 * sm["sigma"]) & (front > 0.05) & (pts[:, 1] < 0)
    near &= np.abs(x) < sm["x1"] + 3 * sm["sigma"]
    tgt = np.nonzero(zone > 1e-4)[0]
    depth = -pts[:, 1] * mm
    fit = loess_depth(x[near], z[near], depth[near], front[near], x[tgt], z[tgt], sm["sigma"])
    move_s = np.zeros(len(pts))
    move_s[tgt] = (fit - depth[tgt]) * zone[tgt]
    pts[:, 1] -= move_s / mm
    # 1c. the old chest mass bridged (`[bridge]`): between z_lo and z_hi the front's depth at each x becomes a cubic
    # Hermite from the surface's depth and slope at z_lo to those at z_hi (each from a local quadratic of `sigma` mm,
    # the slope over `delta` mm): value and slope meet the body at both ends, so no seam; by the zone's x and front
    # weights. Round 2's pecs (a steep top at 1180-1190, a lower edge toward the armpit) go with it.
    br = cfg.get("bridge")
    bridge_move = np.zeros(len(pts))
    if br:
        depth = -pts[:, 1] * mm
        zl, zh, dl, bs = br["z_lo"], br["z_hi"], br["delta"], br["sigma"]
        be = br["ease"]  # the local quadratic is not the surface itself: the bridge eases in from both ends
        bw = zone_x * front * keep_arm * smoothstep(zl, zl + be, z) * (1.0 - smoothstep(zh - be, zh, z))
        bi = np.nonzero(bw > 1e-4)[0]
        nb = (z > zl - 4 * bs) & (z < zh + 4 * bs) & (front > 0.05) & (pts[:, 1] < 0)
        def at(zv):
            return loess_depth(x[nb], z[nb], depth[nb], front[nb], x[bi], np.full(len(bi), zv), bs)
        d0, d1 = at(zl), at(zh)
        m0 = (at(zl + dl) - at(zl - dl)) / (2 * dl)
        m1 = (at(zh + dl) - at(zh - dl)) / (2 * dl)
        L = zh - zl
        t = (z[bi] - zl) / L
        h00, h10, h01, h11 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2
        base = h00 * d0 + h10 * L * m0 + h01 * d1 + h11 * L * m1
        gap = base - depth[bi]
        if br.get("fill_only", False):  # only fill: removing the old mass folded its flanks (round 3's first tries)
            gap = np.maximum(gap, 0.0)
        bridge_move[bi] = gap * bw[bi]
        pts[:, 1] -= bridge_move / mm
    # 1a. then Taubin rounds over the mesh (positions merged: every copy alike), by the zone's weight: what the
    # quadratic left of the relief, and its fit's own ripples
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    deg = np.bincount(edges.ravel(), minlength=len(pts)).astype(np.float64)
    for _ in range(int(sm.get("taubin", 0))):
        for lam in (0.5, -0.53):
            acc = np.zeros_like(pts)
            np.add.at(acc, edges[:, 0], pts[edges[:, 1]])
            np.add.at(acc, edges[:, 1], pts[edges[:, 0]])
            lap = acc / np.maximum(deg, 1.0)[:, None] - pts
            pts += (lam * zone)[:, None] * lap
    # 1b. the collarbone's end (`[collar]`): a knob at the shoulder's front top in the side view (round 2's neck_b14):
    # Taubin rounds of a Gaussian position average (sigma mm) inside a box, eased in over `ease` mm
    co = cfg.get("collar")
    if co:
        x, z = pts[:, 0] * mm, pts[:, 2] * mm
        ce = co["ease"]
        cz = (smoothstep(co["z0"], co["z0"] + ce, z) * (1.0 - smoothstep(co["z1"] - ce, co["z1"], z))
              * smoothstep(co["x0"], co["x0"] + ce, np.abs(x)) * (1.0 - smoothstep(co["x1"] - ce, co["x1"], np.abs(x)))
              * (1.0 - smoothstep(co["y_back"] - ce, co["y_back"], pts[:, 1] * mm)))
        ci = np.nonzero(cz > 1e-4)[0]
        cn = np.nonzero((z > co["z0"] - 40) & (z < co["z1"] + 40) & (np.abs(x) > co["x0"] - 40)
                        & (np.abs(x) < co["x1"] + 40))[0]
        sig = co["sigma"] / mm
        for _ in range(int(co["rounds"])):
            for lam in (co["lam"], co["mu"]):
                q = pts[cn]
                d2 = ((pts[ci][:, None, :] - q[None, :, :]) ** 2).sum(-1)
                w = np.exp(-d2 / (2 * sig * sig))
                avg = (w[..., None] * q[None]).sum(1) / w.sum(1)[:, None]
                pts[ci] += (lam * cz[ci])[:, None] * (avg - pts[ci])
    # 2. the rounds along the smoothed surface's normal
    n1 = point_normals(pts, tris)
    x, z = pts[:, 0] * mm, pts[:, 2] * mm
    dxl = np.abs(x) - v["cx"]
    dzl = z - v["cz"]
    up = dzl > 0
    rz = np.where(up, v["rz_up"], v["rz_dn"])
    s2 = (dxl / v["rx"]) ** 2 + (dzl / rz) ** 2
    r = np.sqrt(s2)
    ang = dzl / np.maximum(np.sqrt(dxl * dxl + dzl * dzl), 1e-6)  # +1 straight up, -1 down
    # below and to the sides a spheroid's cap (a round underside: its fold softened below), above a ramp that meets
    # the upper chest with no step: (1 - r)^2 (1 + 2r); blended by the direction
    low = np.sqrt(np.clip(1.0 - s2, 0.0, 1.0)) ** v["p_dn"]
    ramp = np.where(r < 1.0, (1.0 - np.minimum(r, 1.0)) ** 2 * (1.0 + 2.0 * np.minimum(r, 1.0)), 0.0) ** v["p_up"]
    k_up = smoothstep(-0.1, 0.6, ang)
    prof = np.where(s2 < 1.0, low * (1.0 - k_up) + ramp * k_up, 0.0)
    prof *= (pts[:, 1] < 0) * smoothstep(0.1, 0.5, -n1[:, 1]) * keep_arm
    if v.get("soften", 0.0) > 0.0:  # the move field smoothed over positions (every copy of a position alike)
        sig = v["soften"] / mm
        idx = np.nonzero((s2 < 1.6) & (pts[:, 1] < 0))[0]
        q = pts[idx]
        sm_prof = np.empty(len(idx))
        for s in range(0, len(idx), 500):
            d2 = ((q[s:s + 500, None, :] - q[None, :, :]) ** 2).sum(-1)
            w = np.exp(-d2 / (2 * sig * sig))
            sm_prof[s:s + 500] = (w * prof[idx][None, :]).sum(1) / w.sum(1)
        prof[idx] = sm_prof
    move_r = v["depth"] * prof
    # along the smoothed normal laid level: forward and out, never down (a downward share made the rounds droop)
    lev = n1.copy()
    lev[:, 2] = 0.0
    lev /= np.maximum(np.linalg.norm(lev, axis=1, keepdims=True), 1e-9)
    pts += lev * (move_r / mm)[:, None]
    # write the positions back
    for k, vi in enumerate(body):
        me.vertices[vi].co = mw.inverted() @ __import__("mathutils").Vector(pts[pidx[k]])
    # 4. normals: the build's custom normals plus the change of the smooth normals
    n2 = point_normals(pts, tris)
    dn = n2 - n0
    vnorm = [None] * len(me.vertices)
    for li, lp in enumerate(me.loops):
        if vnorm[lp.vertex_index] is None:
            vnorm[lp.vertex_index] = np.array(me.corner_normals[li].vector, dtype=np.float64)
    # where a position moved, the new smooth normal itself (the custom normal plus the change drifts on large moves)
    moved = np.linalg.norm(pts - before, axis=1) * mm
    kn = smoothstep(0.0, 2.0, moved)
    for k, vi in enumerate(body):
        q = pidx[k]
        if np.abs(dn[q]).max() > 1e-7:
            nn = (vnorm[vi] + dn[q]) * (1.0 - kn[q]) + n2[q] * kn[q]
            vnorm[vi] = nn / max(np.linalg.norm(nn), 1e-12)
    # folds: triangles whose normal turned more than 90 degrees, or shrank to under a fifth of their area
    def face_n(P):
        return np.cross(P[tris[:, 1]] - P[tris[:, 0]], P[tris[:, 2]] - P[tris[:, 0]])
    fa, fb = face_n(before), face_n(pts)
    la, lb = np.linalg.norm(fa, axis=1), np.linalg.norm(fb, axis=1)
    bad = ((fa * fb).sum(1) < 0) | (lb < 0.2 * la)
    folds = [[round(float(c) * mm, 1) for c in before[tris[i]].mean(0)] for i in np.nonzero(bad)[0][:20]]
    me.normals_split_custom_set_from_vertices([tuple(n) for n in vnorm])
    me.update()
    # 3. weights toward UpperChest inside the rounds
    wc = float(v.get("weight_core", 0.0))
    reweighted = 0
    if wc > 0.0:
        uc = char.vertex_groups["UpperChest"]
        core = np.sqrt(np.clip(prof, 0.0, 1.0)) * wc
        for k, vi in enumerate(body):
            kk = float(core[pidx[k]])
            if kk < 1e-3:
                continue
            groups = [(g.group, g.weight) for g in me.vertices[vi].groups]
            for gi, w in groups:
                char.vertex_groups[gi].add([vi], w * (1.0 - kk), "REPLACE")
            old = dict(groups).get(uc.index, 0.0)
            uc.add([vi], old * (1.0 - kk) + kk, "REPLACE")
            reweighted += 1
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "axolotl_b.blend"))
    zs = list(range(980, 1300, 10))
    total = np.linalg.norm(pts - before, axis=1) * mm
    rep = {"blend": a.blend, "settings": a.settings, "variant": a.variant, "smooth": sm, "rounds": v,
           "positions": len(pts), "moved_over_0_5mm": int((total > 0.5).sum()), "max_move_mm": round(float(total.max()), 2),
           "smooth_max_mm": round(float(np.abs(move_s).max()), 2), "collar": co, "bridge": br,
           "bridge_max_mm": round(float(np.abs(bridge_move).max()), 2), "rounds_max_mm": round(float(move_r.max()), 2),
           "reweighted_vertices": reweighted, "folded_triangles": int(bad.sum()), "folds_at_mm": folds,
           "profile_at_cx_before": side_profile(before, v["cx"] / mm, zs),
           "profile_at_cx_after": side_profile(pts, v["cx"] / mm, zs),
           "profile_mid_after": side_profile(pts, 0.0, zs),
           "side_silhouette_before": silhouette(before, zs), "side_silhouette_after": silhouette(pts, zs)}
    (out / "chest.json").write_text(json.dumps(rep, indent=1), encoding="utf-8", newline="\n")
    print("CHEST", json.dumps({k: rep[k] for k in ("variant", "positions", "moved_over_0_5mm", "max_move_mm",
                                                    "smooth_max_mm", "rounds_max_mm", "reweighted_vertices",
                                                    "folded_triangles", "folds_at_mm")}),
          flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit as e:
        if e.code not in (0, None):
            print(f"FAILED: {e.code}", flush=True)
        raise
