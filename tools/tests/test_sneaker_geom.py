"""sneaker_geom (art #196, S1): the code-built sneaker's maths on synthetic feet, no Blender: the foot's frame, the
outline and opening, the mesh's size, closure and normals, parametric to the foot, the bend's weights, the toes' cap."""
import math
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import sneaker_geom as G  # noqa: E402


def synth_foot(scale: float = 1.0, wide: float = 1.0) -> G.Foot:
    """A chunky foot like the base body's (25 cm long, 15 cm wide, the toes 8 cm high, the ankle at 11.5 cm),
    scaled in length and height by scale and in width by wide."""
    pts = []
    L = 0.254 * scale
    for i in range(41):
        u = L * i / 40
        t = u / L
        half = (0.035 + 0.045 * math.sin(min(1, t / 0.85) * math.pi / 2) if t < 0.85
                else 0.08 * math.sqrt(max(0, 1 - ((t - 0.85) / 0.15) ** 2)))
        half *= min(1, 0.4 + t * 3) * wide
        top = (0.08 + 0.05 * math.exp(-((u / scale - 0.06) / 0.04) ** 2)) * scale
        for j in range(9):
            v = -half + 2 * half * j / 8
            for k in range(6):
                z = top * k / 5 * math.sqrt(max(0.05, 1 - (v / max(half, 1e-3)) ** 2))
                pts.append((u, v + 0.005 * wide, z))
    return G.Foot(pts, ball_u=0.2235 * scale, ankle_u=0.046 * scale, ankle_z=0.115 * scale)


def normal(sh, f):
    a, b, c = (sh.verts[i] for i in f[:3])
    return G._unit(G._cross(G._sub(b, a), G._sub(c, a)))


class FrameTest(unittest.TestCase):
    def test_frame_points_out_and_mirrors_the_right_foot(self):
        pts = [(0.11, y / 100, 0.0) for y in range(-12, 14)]
        left = G.frame((0.114, 0.09, 0.115), (0.114, -0.087, 0.026), pts)
        self.assertAlmostEqual(left.fwd[1], -1.0)
        self.assertGreater(left.out[0], 0.99)  # out: away from x = 0
        self.assertAlmostEqual(left.origin[1], 0.13, places=6)  # the hindmost point
        self.assertFalse(left.mirrored())
        right = G.frame((-0.114, 0.09, 0.115), (-0.114, -0.087, 0.026), [(-x, y, z) for x, y, z in pts])
        self.assertLess(right.out[0], -0.99)
        self.assertTrue(right.mirrored())
        q = (0.15, 0.0, 0.05)
        self.assertEqual(tuple(round(c, 9) for c in left.world(left.local(q))), q)

    def test_frame_refuses_coincident_bones(self):
        with self.assertRaises(ValueError):
            G.frame((0.1, 0.0, 0.1), (0.1, 0.0, 0.02), [(0.1, 0.0, 0.0)])


class CurveTest(unittest.TestCase):
    def test_hull_offset_and_resample(self):
        sq = [(0, 0), (1, 0), (1, 1), (0, 1), (0.5, 0.5)]
        h = G.hull(sq)
        self.assertEqual(len(h), 4)
        self.assertGreater(G.area(h), 0)
        o = G.offset(h, 0.1)
        self.assertAlmostEqual(G.area(o), 1.44, places=6)  # corners pushed along the bisector by d / cos
        self.assertAlmostEqual(G.area(G.offset(h[::-1], 0.1)), -1.44, places=6)  # either winding grows
        r = G.resample(h, 16)
        self.assertEqual(len(r), 16)
        steps = [math.dist(r[i], r[(i + 1) % 16]) for i in range(16)]
        self.assertLess(max(steps) - min(steps), 1e-6)

    def test_resample_is_denser_at_the_ball(self):
        ring = [(math.cos(a) * 0.12 + 0.12, math.sin(a) * 0.05) for a in [2 * math.pi * i / 200 for i in range(200)]]
        r = G.resample(G.start_at_heel(ring), 40, dense_at=0.2)
        near = sum(abs(p[0] - 0.2) < 0.02 for p in r)
        far = sum(abs(p[0] - 0.08) < 0.02 for p in r)
        self.assertGreater(near, far)


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foot = synth_foot()
        cls.shoe = G.build(cls.foot)

    def test_budget_and_parts(self):
        sh = self.shoe
        # E1j: S1's pair (2,920) plus 900; r12 K: + 220 a shoe for round steel grommets (8 sides, a top, a hole)
        self.assertTrue(1000 <= sh.tris <= 2130, sh.tris)
        parts = Counter(sh.part)
        for p in ("sole", "upper", "lining", "bottom", "tongue", "eyelet", "lace"):
            self.assertGreater(parts[p], 0, p)
        self.assertEqual(sh.info["eyelets_per_side"], 5)
        self.assertEqual(len(sh.faces), len(sh.uvs))
        for f, uv in zip(sh.faces, sh.uvs):
            self.assertEqual(len(f), len(uv))
            self.assertTrue(all(-1e-9 <= c <= 1 + 1e-9 for p in uv for c in p))

    def test_fits_the_foot(self):
        sh, f = self.shoe, self.foot
        us = [q[0] for q in f.pts]
        self.assertGreater(sh.info["outline_len_m"], f.length + 0.01)  # the clearance and the toe room
        self.assertLess(sh.info["outline_len_m"], f.length + 0.03)
        # E1j2: a slimmer last than the soft foot (the dress shrinks the kept skin inside), its length kept
        k = G.Params().slim
        self.assertGreater(sh.info["outline_width_m"], k * f.width)
        self.assertLess(sh.info["outline_width_m"], k * f.width + 0.025)
        self.assertLess(sh.info["outline_width_m"], f.width)
        lo, hi = sh.info["rim_z_min_max"]
        self.assertLess(lo, f.ankle_z)  # a low top: the collar under the ankle
        self.assertGreater(min(q[0] for q in sh.verts), min(us) - 0.012)

    def test_normals_point_out(self):
        sh = self.shoe
        cnt = Counter()
        for f, part in zip(sh.faces, sh.part):
            n = normal(sh, f)
            c = [sum(sh.verts[i][k] for i in f) / len(f) for k in range(3)]
            if part == "sole":
                cnt["sole_out"] += n[0] * (c[0] - 0.12) + n[1] * c[1] > 0
                cnt["sole"] += 1
            if part == "bottom":
                cnt["down"] += n[2] < 0
                cnt["bottom"] += 1
        self.assertEqual(cnt["sole_out"], cnt["sole"])
        self.assertEqual(cnt["down"], cnt["bottom"])

    def test_shell_edges_shared_twice_but_the_lining(self):
        """The sole, the bottom and the upper are one closed skin up to the lining's lower edge: every edge of the
        shell is shared by two faces except that edge's ring."""
        sh = self.shoe
        edges = Counter()
        for f, part in zip(sh.faces, sh.part):
            if part in ("sole", "upper", "lining", "bottom"):
                for i in range(len(f)):
                    edges[tuple(sorted((f[i], f[(i + 1) % len(f)])))] += 1
        open_ = [e for e, k in edges.items() if k == 1]
        self.assertEqual(len(open_), sh.info["columns"])
        self.assertFalse([e for e, k in edges.items() if k > 2])

    def test_parametric_to_the_foot(self):
        big = G.build(synth_foot(scale=1.1, wide=1.1))
        self.assertGreater(big.info["outline_len_m"], self.shoe.info["outline_len_m"] + 0.02)
        self.assertGreater(big.info["outline_width_m"], self.shoe.info["outline_width_m"] + 0.012)
        self.assertGreater(big.info["rim_z_min_max"][1], self.shoe.info["rim_z_min_max"][1])  # the collar
        self.assertEqual(big.tris, self.shoe.tris)  # the same topology

    def test_symmetric_pair_from_merged_feet(self):
        """A real mirrored right foot: both feet placed in the world (the front faces -Y, the left at +x), each
        measured in its own frame; the right lies on the left, so the merged pair builds the left's shoe."""
        f = synth_foot()
        y0 = 0.09  # the heel's y

        def place(sx):
            pts = [(sx * (0.114 + v), y0 - u, z) for u, v, z in f.pts]
            foot_head, toes_head = (sx * 0.114, y0 - f.ankle_u, f.ankle_z), (sx * 0.114, y0 - f.ball_u, 0.026)
            return G.measure(G.frame(foot_head, toes_head, pts), pts, foot_head, toes_head)
        left, right = place(1.0), place(-1.0)
        for p, q in zip(left.pts, right.pts):
            self.assertTrue(all(abs(x - y) < 1e-9 for x, y in zip(p, q)), (p, q))
        pair = G.build(G.merge(left, right))
        self.assertAlmostEqual(pair.info["outline_len_m"], G.build(left).info["outline_len_m"], places=6)
        self.assertAlmostEqual(pair.info["outline_width_m"], G.build(left).info["outline_width_m"], places=6)


class BendTest(unittest.TestCase):
    def test_toes_weight_blends_short_at_the_ball(self):
        self.assertEqual(G.toes_weight(0.18, 0.22, 0.025), 0.0)
        self.assertEqual(G.toes_weight(0.24, 0.22, 0.025), 1.0)
        self.assertAlmostEqual(G.toes_weight(0.22, 0.22, 0.025), 0.5)

    def test_crease_starts_ahead_of_the_throat(self):
        foot, p = G.Foot([], ball_u=0.22, ankle_u=0.05, ankle_z=0.11), G.Params()
        c = G.crease_u(foot, p)
        self.assertGreaterEqual(c, foot.ball_u)
        self.assertEqual(G.toes_weight(G.throat_u(foot, p) + p.crease_gap, c, p.blend), 0.0)  # the lacing: Foot only
        self.assertEqual(G.toes_weight(c + p.blend, c, p.blend), 1.0)
        far = G.Params(throat=0.05)  # a throat far behind the ball: the crease stays at the ball
        self.assertEqual(G.crease_u(foot, far), foot.ball_u)

    def test_soft_cap(self):
        self.assertEqual(G.soft_cap_deg(20, 32, 6), 20)
        self.assertLess(G.soft_cap_deg(57.5, 32, 6), 32)
        self.assertGreater(G.soft_cap_deg(57.5, 32, 6), 31.9)
        self.assertLess(G.soft_cap_deg(30, 32, 6), 30)
        self.assertGreater(G.soft_cap_deg(30, 32, 6), G.soft_cap_deg(28, 32, 6))  # monotone
        with self.assertRaises(ValueError):
            G.soft_cap_deg(10, 5, 6)

    def test_cap_quat_keeps_the_axis(self):
        a = math.radians(50) / 2
        q = (math.cos(a), math.sin(a), 0.0, 0.0)
        w, x, y, z = G.cap_quat(q, 32, 6)
        self.assertAlmostEqual(math.degrees(2 * math.acos(w)), G.soft_cap_deg(50, 32, 6), places=6)
        self.assertGreater(x, 0)
        self.assertAlmostEqual(y, 0)
        small = (math.cos(0.1), 0.0, math.sin(0.1), 0.0)
        self.assertEqual(G.cap_quat(small, 32, 6), small)



class PolishTest(unittest.TestCase):
    """E1j3: the columns spent on the curves, the round heel, the heel's cup and the toe box's dome."""

    def test_curvature_of_a_circle(self):
        r = 0.05
        ring = [(r * math.cos(2 * math.pi * i / 400), r * math.sin(2 * math.pi * i / 400)) for i in range(400)]
        for k in G.curvature(ring)[::50]:
            self.assertAlmostEqual(k, 1 / r, delta=0.5)
        line = [(0.001 * i, 0.0) for i in range(100)]
        self.assertAlmostEqual(G.curvature(line)[50], 0.0, places=6)

    def test_resample_spends_columns_on_the_bends(self):
        # a stadium: two straight sides 20 cm long, round ends of 3 cm
        r, L = 0.03, 0.2
        pts = [(L / 2 + r * math.cos(a), r * math.sin(a)) for a in [-math.pi / 2 + math.pi * i / 60 for i in range(61)]]
        pts += [(-L / 2 + r * math.cos(a), r * math.sin(a)) for a in [math.pi / 2 + math.pi * i / 60 for i in range(61)]]

        def on_ends(q):
            return sum(abs(x) > L / 2 + 1e-4 for x, _ in q)
        plain, bent = G.resample(pts, 40), G.resample(pts, 40, bend=1.5)
        self.assertEqual(len(bent), 40)
        self.assertGreater(on_ends(bent), on_ends(plain) + 4)

    def test_slim_narrows_the_heel_only(self):
        pts = [(u / 100, v) for u in range(-5, 21) for v in (-0.05, 0.05)]
        out = G.slim(pts, 1.0, 0.05, 0.15, heel=0.8)
        back = [q for q in out if q[0] == -0.05]
        self.assertAlmostEqual(abs(back[0][1]), 0.04, places=6)
        self.assertEqual([q for q in out if q[0] >= 0.05], [q for q in pts if q[0] >= 0.05])

    def test_column_shape(self):
        f, p = synth_foot(), G.Params()
        w, d = G.column_shape(f.ankle_u - 0.05, f, p)
        self.assertEqual((w, d), (p.heel_wall, 0.0))
        w, d = G.column_shape(f.ball_u + 0.05, f, p)
        self.assertEqual((w, d), (p.wall, p.dome))

    def test_dome_raises_mid_rows_only(self):
        p = G.Params()
        b, o = (0.0, 0.0), (0.05, 0.0)
        for k in (0.0, 1.0):
            self.assertAlmostEqual(G._ring_point(b, o, 0.04, 0.08, k, p, None, 0.006)[2],
                                   G._ring_point(b, o, 0.04, 0.08, k, p)[2], places=9)
        self.assertAlmostEqual(G._ring_point(b, o, 0.04, 0.08, 0.5, p, None, 0.006)[2]
                               - G._ring_point(b, o, 0.04, 0.08, 0.5, p)[2], 0.006, places=9)
        # a lower wall exponent leans the wall in sooner (the heel's cup)
        self.assertGreater(G._ring_point(b, o, 0.04, 0.08, 0.3, p, 0.55)[0], G._ring_point(b, o, 0.04, 0.08, 0.3, p)[0])


class ToeFadeRimTest(unittest.TestCase):
    """art #199 r12 R: the laces' allowance fades out ahead of the throat; the heel rim's heights smoothed."""

    def test_lace_allow_fades_ahead_of_the_throat(self):
        p = G.Params(prof_lace=0.014)
        self.assertAlmostEqual(G.lace_allow(p, 0.2, 0.25), 0.014)  # old: the whole toe box under the laces
        p = G.Params(prof_lace=0.014, toe_fade=0.03)
        self.assertAlmostEqual(G.lace_allow(p, 0.2, 0.2), 0.014)  # full at the throat
        self.assertAlmostEqual(G.lace_allow(p, 0.2, 0.25), 0.0)  # gone 3 cm ahead of it
        self.assertAlmostEqual(G.lace_allow(p, 0.2, 0.1), 0.0)  # and none 3 cm behind, as before

    def test_rim_z_smooth_keeps_the_ends_and_calms_the_heel(self):
        foot = synth_foot()
        p0 = G.Params(around=40)
        out = G.outline(foot, p0)
        _, z0, info = G.rim_points(foot, p0, out)
        _, z1, _ = G.rim_points(foot, G.Params(around=40, rim_z_smooth=8), out)
        n, lat, med = len(out), info["lat"], info["med"]
        rear = list(range(med + 1, n)) + list(range(0, lat))
        for i in rear[:2] + rear[-2:] + list(range(lat, med + 1)):
            self.assertEqual(z0[i], z1[i])

        def rough(z):
            return max(abs(z[rear[k - 1]] + z[rear[k + 1]] - 2 * z[rear[k]]) for k in range(3, len(rear) - 3))
        self.assertLessEqual(rough(z1), rough(z0) + 1e-12)


class CapRoundTest(unittest.TestCase):
    """art #199 r12 S: the toe cap a rounded rubber shell: the rubber's wall ends lower under the cap, no step in at
    the join there, the sole's stripes keep their UV rows; the cap's lip along the surface's normal."""

    def test_cap_round_lowers_the_toe_wall_only_and_keeps_the_sole_uvs(self):
        foot = synth_foot()
        cap = (0.028, 0.055, 0.010)
        a = G.build(foot, G.Params(around=40, toe_cap=cap))
        b = G.build(foot, G.Params(around=40, toe_cap=cap, cap_round=0.8))
        self.assertEqual(a.tris, b.tris)  # no new rows
        rows = a.info["rows"]
        tip = a.info["slot"]["tip"]
        top_a, top_b = a.verts[tip * rows + 5], b.verts[tip * rows + 5]
        self.assertLessEqual(top_b[2], top_a[2])  # the rubber's top no higher at the tip
        self.assertEqual(G.cap_drop_weight(0.3, 0.0, 0.3, 0.05, cap), 1.0)
        self.assertEqual(G.cap_drop_weight(0.2, 0.0, 0.3, 0.05, cap), 0.0)
        self.assertGreaterEqual(top_b[2], G.Params().band[1] + 0.004 - 1e-9)  # never into the band
        self.assertEqual(a.verts[0 * rows + 5], b.verts[0 * rows + 5])  # the heel's column unchanged
        for va, vb in zip(a.uv_rows["sole_v"], b.uv_rows["sole_v"]):  # the sole rows' v from the join unchanged
            self.assertAlmostEqual((va - a.uv_rows["join"]) / a.uv_rows["scale_v"],
                                   (vb - b.uv_rows["join"]) / b.uv_rows["scale_v"])  # in metres

    def test_cap_weight_and_lip_normal(self):
        p = G.Params(toe_cap=(0.02, 0.05, 0.01))
        self.assertEqual(G.cap_weight(0.02, p), 1.0)
        self.assertEqual(G.cap_weight(0.0, p), 0.0)
        self.assertAlmostEqual(G.cap_weight(0.01, p), 0.5)
        n = G.lip_normal((0, 0, 0), (0, 0, 0.01), (1.0, 0.0))  # a vertical wall facing +u: the normal is +u
        self.assertAlmostEqual(n[0], 1.0)
        n = G.lip_normal((0.01, 0, 0.05), (0, 0, 0.05), (1.0, 0.0))  # a flat top running inward: the normal is up
        self.assertAlmostEqual(n[2], 1.0)


if __name__ == "__main__":
    unittest.main()


class SectionTest(unittest.TestCase):
    """E1, S1's collar shards: the collar's section comes from the foot's section points (any Foot, Toes or LowerLeg
    weight low on the leg) while the outline keeps the foot's own points."""

    def test_the_collar_takes_the_section_points(self):
        foot = synth_foot()
        sh0 = G.build(foot)
        # the ankle's mostly-shin skin round the heel at collar height, a little wider and further back than the
        # foot's own points there (the heel's section from u 0, v -4.4 to 5.4 cm)
        z = G.Params().heel_collar * foot.ankle_z
        ring = [(0.055 + 0.047 * math.cos(t / 16 * math.pi), 0.005 + 0.04 * math.sin(t / 16 * math.pi), z + dz)
                for t in range(32) for dz in (-0.004, 0.0, 0.008)]
        wide = G.Foot(foot.pts, foot.ball_u, foot.ankle_u, foot.ankle_z, foot.pts + ring)
        sh1 = G.build(wide)
        self.assertEqual(len(sh0.verts), len(sh1.verts))  # the same topology
        self.assertAlmostEqual(wide.length, foot.length)  # the outline is the foot's own
        self.assertAlmostEqual(wide.width, foot.width)
        r0 = G.rim_points(foot, G.Params(), G.outline(foot, G.Params()))[0]
        r1 = G.rim_points(wide, G.Params(), G.outline(wide, G.Params()))[0]
        # round the heel (the columns behind u 6 cm) the collar moves out toward the ankle's skin, never in; it
        # stays inside the shoe's outline, which is the foot's own
        heel = [(a, b) for a, b in zip(r0, r1) if a[0] < 0.06]
        self.assertGreater(len(heel), 4)
        d = [math.hypot(b[0] - 0.055, b[1] - 0.005) - math.hypot(a[0] - 0.055, a[1] - 0.005) for a, b in heel]
        self.assertGreaterEqual(min(d), -1e-4)
        self.assertGreater(max(d), 0.002)

    def test_merge_keeps_both_sections(self):
        a, b = synth_foot(), synth_foot()
        a.sect, b.sect = [(0.0, 0.0, 0.05)], [(0.01, 0.0, 0.05)]
        self.assertEqual(G.merge(a, b).section_pts, [(0.0, 0.0, 0.05), (0.01, 0.0, 0.05)])
        self.assertEqual(synth_foot().section_pts, synth_foot().pts)


class SlimTest(unittest.TestCase):
    """E1j2: the slim last, the collar's rim inside it, the tongue's back."""

    def test_slim_scales_about_the_middle_line(self):
        pts = [(u / 100, v / 100) for u in range(0, 21) for v in (-3, 7)]  # middle line at v = 0.02
        out = G.slim(pts, 0.5)
        for (u, v), (u2, v2) in zip(pts, out):
            self.assertAlmostEqual(u, u2)
            self.assertAlmostEqual(v2 - 0.02, 0.5 * (v - 0.02))
        self.assertEqual(G.slim(pts, 1.0), pts)
        graded = G.slim(pts, 0.5, 0.05, 0.15)  # 1 behind u0, 0.5 from u1 on
        for (u, v), (u2, v2) in zip(pts, graded):
            if u <= 0.05:
                self.assertAlmostEqual(v2, v)
            if u >= 0.15:
                self.assertAlmostEqual(v2 - 0.02, 0.5 * (v - 0.02))

    def test_inside_by_pushes_only_points_too_far_out(self):
        b, nin = (0.0, 0.05), (0.0, -1.0)
        self.assertEqual(G.inside_by(b, (0.01, 0.03), nin, 0.005), (0.01, 0.03))  # 2 cm inside: kept
        q = G.inside_by(b, (0.01, 0.06), nin, 0.005)  # 1 cm outside: to 5 mm inside
        self.assertAlmostEqual(q[0], 0.01)
        self.assertAlmostEqual(q[1], 0.045)

    def test_tongue_back_behind_the_slot_and_the_shoe_keeps_its_rim_inside(self):
        f = synth_foot()
        p = G.Params()
        tb = G.tongue_back_u(f, p)
        self.assertLess(tb, G.slot_rear(f, p) - 0.012)
        self.assertGreater(tb, f.ankle_u)
        sh = G.build(f, p)
        tongue = [sh.verts[i] for fi, part in enumerate(sh.part) if part == "tongue" for i in sh.faces[fi]]
        self.assertAlmostEqual(min(q[0] for q in tongue), tb, delta=0.004)
        # the collar's rim inside the outline: the shell is no wider at the rim than at the foot line
        self.assertLessEqual(max(abs(q[1]) for q in sh.verts if q[2] > 0.06),
                             max(abs(q[1]) for q in sh.verts if q[2] < 0.03) + 1e-6)

    def test_row_ks_put_the_first_row_on_the_toe_caps_edge(self):
        p = G.Params()
        b, o = (0.25, 0.0), (0.22, 0.0)
        even = G.row_ks(b, o, 0.04, 0.08, p, 0.0)
        self.assertEqual(even, [j / p.upper_rows for j in range(1, p.upper_rows + 1)])
        ks = G.row_ks(b, o, 0.04, 0.08, p, 0.02)
        a = G._ring_point(b, o, 0.04, 0.08, 0.0, p)
        pts = [G._ring_point(b, o, 0.04, 0.08, i * ks[0] / 100, p) for i in range(101)]
        arc = sum(math.dist(x, y) for x, y in zip(pts, pts[1:]))
        self.assertAlmostEqual(arc, 0.02, delta=0.001)
        self.assertEqual(ks[-1], 1.0)
        self.assertTrue(all(x < y for x, y in zip(ks, ks[1:])))
        self.assertEqual(G.row_ks(b, o, 0.04, 0.08, p, 0.0005), even)  # under a tenth of a row: the even rows
        self.assertIsNotNone(a)


class ToeLenTest(unittest.TestCase):
    """art #199 r12 J: Params.toe_len shortens the forefoot ahead of the ball only; 1.0 is the old outline."""

    def test_the_forefoot_shortens_behind_the_ball_stays(self):
        foot = synth_foot()
        full = G.outline(foot, G.Params())
        short = G.outline(foot, G.Params(toe_len=0.7))
        tip0, tip1 = max(p[0] for p in full), max(p[0] for p in short)
        self.assertLess(tip1, tip0 - 0.3 * (tip0 - foot.ball_u) + 0.004)
        self.assertGreater(tip1, foot.ball_u)
        self.assertAlmostEqual(min(p[0] for p in full), min(p[0] for p in short), places=3)  # the heel stays
        self.assertEqual(len(full), len(short))
        self.assertEqual(len(G.build(foot, G.Params(toe_len=0.7)).verts), len(G.build(foot).verts))


class RoundToeTest(unittest.TestCase):
    """art #199 r12 K: the round toe in plan, the toe box's fullness, the grommets."""

    def test_round_toe_keeps_the_ball_and_rounds_the_front(self):
        box = [(0.0, -0.05), (0.30, -0.05), (0.30, 0.05), (0.0, 0.05)]
        r = G.round_toe(box, 0.06, 2.0, ball_u=0.20)
        self.assertAlmostEqual(max(q[0] for q in r), 0.30, places=6)  # the tip stays
        self.assertAlmostEqual(max(q[1] for q in r) - min(q[1] for q in r), 0.10, places=6)  # the width stays
        front = [q for q in r if q[0] > 0.299]
        self.assertLess(max(abs(q[1]) for q in front), 0.012)  # a round nose, no square corners
        near = [abs(q[1]) for q in r if abs(q[0] - 0.27) < 0.004]
        self.assertTrue(near and max(near) < 0.05 and max(near) > 0.035)  # an ellipse at mid-length
        r2 = G.round_toe(box, 0.20, 2.0, ball_u=0.20)  # never behind the ball
        self.assertEqual(sum(1 for q in r2 if q[0] < 0.2 - 1e-9 and abs(abs(q[1]) - 0.05) < 1e-9), 2)
        self.assertEqual(G.round_toe(box, 0.0, 2.0, ball_u=0.3), G.hull(box + [(0.3, 0.05), (0.3, -0.05)]))

    def test_toe_full_only_ahead_of_the_ball(self):
        f, p = synth_foot(), G.Params(toe_full=0.4)
        self.assertEqual(G.column_full(f.ball_u - 0.05, f, p), p.fullness)
        self.assertAlmostEqual(G.column_full(f.ball_u + 0.01, f, p), 0.4, places=9)
        b, o = (0.2, 0.05), (0.15, 0.01)
        self.assertGreater(G._ring_point(b, o, 0.04, 0.08, 0.3, p, None, 0.0, 0.4)[2],
                           G._ring_point(b, o, 0.04, 0.08, 0.3, p)[2])  # fuller: higher low on the column

    def test_grommets_have_a_hole_and_round_rings(self):
        p = G.Params(eyelet_seg=8)
        sh = G.build(synth_foot(), p)
        eyes = [f for f, part in zip(sh.faces, sh.part) if part == "eyelet"]
        self.assertEqual(len(eyes), 2 * p.eyelets * (3 * 8 + 1))
        self.assertEqual(sum(1 for f in eyes if len(f) == 8), 2 * p.eyelets)  # one hole floor each


class LastTest(unittest.TestCase):
    """art #199 r12 M: the last from the plan's true slices, centred on the lacing's axis; the collar roll."""

    def splayed(self):
        # a plan 30 cm long whose forefoot splays out (+v): its slices' middles move from 0 at the heel to 6 cm
        return [(0.0, -0.04), (0.0, 0.04), (0.30, 0.10), (0.30, 0.02)]

    def test_slice_v_is_the_polygon_crossing(self):
        lo, hi = G.slice_v(self.splayed(), 0.15)
        self.assertAlmostEqual(lo, -0.01)
        self.assertAlmostEqual(hi, 0.07)
        self.assertIsNone(G.slice_v(self.splayed(), 0.5))

    def test_last_narrows_about_each_slice(self):
        out = G.last(self.splayed(), 0.5, 0.0, 0.0)
        lo, hi = G.slice_v(out, 0.15)
        self.assertAlmostEqual(hi - lo, 0.04, places=6)
        self.assertAlmostEqual(0.5 * (lo + hi), 0.03, places=6)

    def test_slim_is_a_no_op_on_sparse_hull_points(self):
        # the bug last() fixes: on a hull whose points lie over 1 cm apart in u each point is its own middle
        hexa = [(0.0, 0.0), (0.1, -0.03), (0.2, -0.02), (0.3, 0.05), (0.22, 0.09), (0.12, 0.06)]
        self.assertEqual(G.slim(hexa, 0.5), hexa)
        lo, hi = G.slice_v(G.last(hexa, 0.5, 0.0, 0.0), 0.15)
        lo0, hi0 = G.slice_v(hexa, 0.15)
        self.assertLess(hi - lo, 0.75 * (hi0 - lo0))

    def test_straight_centres_the_forefoot_on_the_axis(self):
        out = G.last(self.splayed(), 1.0, 0.0, 0.0, straight=1.0)
        lo, hi = G.slice_v(out, 0.25)
        self.assertAlmostEqual(0.5 * (lo + hi), 0.0, places=6)
        self.assertAlmostEqual(hi - lo, 0.08, places=6)

    def test_roll_radius_eases_out_at_the_slot(self):
        self.assertAlmostEqual(G.roll_radius(0.0, 0.1, 0.006, 0.03), 0.006)
        self.assertAlmostEqual(G.roll_radius(0.1, 0.1, 0.006, 0.03), 0.0)

    def test_roll_and_quarter_step_on_a_foot(self):
        foot = synth_foot()
        base = G.build(foot, G.Params())
        rolled = G.build(foot, G.Params(roll_r=0.006, roll_seg=6))
        self.assertGreater(rolled.tris, base.tris)
        self.assertLess(rolled.tris - base.tris, 400)
        stepped = G.build(foot, G.Params(quarter_step=0.002))
        self.assertEqual(stepped.tris, base.tris)
        # the step pushes the quarters out: some upper vertex farther from the axis than in the base
        self.assertGreater(max(abs(q[1]) for q in stepped.verts), max(abs(q[1]) for q in base.verts) - 1e-9)


class StayLeanTest(unittest.TestCase):
    """art #199 r12 T: the stays lean in straight toward the rim (stay_lean), the roll's line smoothed (roll_smooth)."""

    def test_weight_on_the_stays_only(self):
        p = G.Params(stay_lean=0.6, stay_ease=0.02)
        rear, front = 0.10, 0.16
        self.assertAlmostEqual(G.stay_weight(0.13, rear, front, p), 0.6)
        self.assertEqual(G.stay_weight(0.07, rear, front, p), 0.0)  # the collar
        self.assertEqual(G.stay_weight(0.19, rear, front, p), 0.0)  # the toe box
        self.assertEqual(G.stay_weight(0.13, rear, front, G.Params()), 0.0)

    def test_lean_tilts_the_rim_face(self):
        p = G.Params()
        b, o = (0.0, 0.0), (0.0, -0.06)
        def slope(lean):  # the surface's rise over its run just under the rim
            a = G._ring_point(b, o, 0.03, 0.11, 0.95, p, lean=lean)
            c = G._ring_point(b, o, 0.03, 0.11, 1.0, p, lean=lean)
            return (c[2] - a[2]) / abs(c[1] - a[1])
        self.assertLess(slope(0.0), 0.25)  # the round shoulder: nearly flat at the rim, the eyelets face up
        self.assertGreater(slope(0.6), 0.5)
        self.assertGreater(slope(1.0), slope(0.6))
        for lean in (0.0, 0.6, 1.0):  # the join and the rim stay put
            self.assertAlmostEqual(G._ring_point(b, o, 0.03, 0.11, 0.0, p, lean=lean)[2], 0.03)
            self.assertAlmostEqual(G._ring_point(b, o, 0.03, 0.11, 1.0, p, lean=lean)[2], 0.11)

    def test_build_keeps_the_mesh(self):
        foot = synth_foot()
        a, b = G.build(foot, G.Params()), G.build(foot, G.Params(stay_lean=0.6, roll_r=0.007, roll_smooth=6))
        c = G.build(foot, G.Params(roll_r=0.007))
        self.assertEqual(len(b.faces), len(c.faces))
        self.assertGreater(len(c.faces), len(a.faces))

    def test_smooth_roll_calms_a_zigzag_and_keeps_the_ends(self):
        fr = [((0.01 * i, 0.003 * (i % 2), 0.1 + 0.004 * (i % 2)), (0.0, 1.0, 0.0), 0.007) for i in range(12)]
        sm = G.smooth_roll(fr, 6)
        self.assertEqual(sm[0][0], fr[0][0])
        self.assertEqual(sm[-1][0], fr[-1][0])
        mid = [abs(sm[i][0][1] - sm[i + 1][0][1]) for i in range(3, 8)]
        self.assertLess(max(mid), 0.001)  # the plan zigzag calmed
        self.assertEqual([q[0][2] for q in sm], [q[0][2] for q in fr])  # the heights kept
        self.assertEqual(G.smooth_roll(fr, 0), [(tuple(c), tuple(o), r) for c, o, r in fr])
