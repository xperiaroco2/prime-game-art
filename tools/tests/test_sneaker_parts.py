"""sneaker_parts (art #199 r12 V): the canvas low-top built from its parts on a synthetic foot with the M8 spec's
traced profile, no Blender: every part there with its own faces, the parts' sizes, the eyelets facing out of the
stays, the opening hugging the ankle with a smooth rim, the normals facing out, the budget."""
import dataclasses
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sneaker_geom as G  # noqa: E402
import sneaker_parts as P  # noqa: E402
import sneaker_profile as SP  # noqa: E402
from test_sneaker_geom import synth_foot  # noqa: E402

SPEC = Path(__file__).resolve().parents[2] / "specs" / "dungarees_m8_dims.toml"


def params(**kw) -> G.Params:
    p = G.Params(profile=SP.load(SPEC), parts=1, last_k=1.08, straight=1.0, toe_round=0.09, toe_round_n=2.0,
                 toe_len=0.7, prof_lace=0.005, tongue_rise=0.008, toe_fade=0.03, around=56, bend=6.0)
    return dataclasses.replace(p, **kw)


def normal(sh, f):
    a, b, c = (sh.verts[i] for i in f[:3])
    return P._unit(P._cross(P._sub(b, a), P._sub(c, a)))


def centre(sh, f):
    return tuple(sum(sh.verts[i][k] for i in f) / len(f) for k in range(3))


class PartsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.foot = synth_foot(1.2)
        cls.p = params()
        cls.sh = G.build(cls.foot, cls.p)

    def test_every_part_is_built(self):
        parts = set(self.sh.part)
        for name in ("sole", "bottom", "upper", "cap", "roll", "lining", "tongue", "eyelet", "lace"):
            self.assertIn(name, parts)
        self.assertEqual(self.sh.info["mode"], "parts")
        self.assertEqual(len(self.sh.faces), len(self.sh.uvs))

    def test_old_shell_unchanged_without_parts(self):
        sh = G.build(self.foot, dataclasses.replace(self.p, parts=0))
        self.assertNotIn("mode", sh.info)
        self.assertGreater(sh.info["rows"], 0)

    def test_sizes(self):
        sh, p, foot = self.sh, self.p, self.foot
        out = G.outline(foot, p)
        L = max(q[0] for q in out) - min(q[0] for q in out)
        self.assertAlmostEqual(sh.info["outline_len_m"], L + 2 * p.sole_out, delta=0.004)
        F = sh.info["fox_top_m"]
        self.assertAlmostEqual(F, P.fox_top(foot, p), places=4)
        self.assertTrue(0.025 < F < 0.05, F)
        # the sole's faces lie between the floor and the foxing's top (plus the spring)
        zs = [sh.verts[i][2] for f, part in zip(sh.faces, sh.part) if part == "sole" for i in f]
        self.assertGreaterEqual(min(zs), -1e-9)
        self.assertLessEqual(max(zs), F + 1e-6)
        # the toe cap sits on the vamp's front, its thickness out
        cap = [sh.verts[i] for f, part in zip(sh.faces, sh.part) if part == "cap" for i in f]
        self.assertGreater(min(q[0] for q in cap), max(q[0] for q in out) - p.cap_t[0] - 0.005)
        # the tongue's top: the lace line's top plus tongue_rise
        tz = max(sh.verts[i][2] for f, part in zip(sh.faces, sh.part) if part == "tongue" for i in f)
        self.assertAlmostEqual(tz, P.tongue_top(foot, p), delta=0.002)

    def test_budget(self):
        self.assertLess(self.sh.tris, 3600)

    def test_eyelets_face_out_of_the_stays(self):
        eys = self.sh.info["eyelets"]
        self.assertEqual(len(eys), 2 * self.p.eyelets)
        rim = self.sh.info["rim"]
        for e in eys:
            n, c = e["n"], e["c"]
            self.assertGreater(n[1] * e["side"], 0.3, e)  # out, to the shoe's side
            self.assertGreater(n[2], 0.0, e)  # and up
            self.assertGreater(c[1] * e["side"], 0.0, e)  # on its own stay
            d = min(math.dist(c, q) for q in rim)
            self.assertTrue(0.004 < d < 0.016, d)  # eyelet_in under the lace edge
        # front to back along each stay
        lat = [e["c"][0] for e in eys if e["side"] > 0]
        self.assertEqual(lat, sorted(lat, reverse=True))

    def test_eyelet_faces_face_out(self):
        for e in self.sh.info["eyelets"]:
            fs = [f for f, part in zip(self.sh.faces, self.sh.part) if part == "eyelet"
                  and math.dist(centre(self.sh, f), e["c"]) < 0.004]
            top = [f for f in fs if math.dist(centre(self.sh, f), e["c"]) > 0.6 * self.p.eyelet_r[1]]
            self.assertTrue(top)
            up = sum(1 for f in top if P._dot(normal(self.sh, f), e["n"]) > 0)
            self.assertGreater(up / len(top), 0.6)

    def test_opening_hugs_the_ankle(self):
        info = self.sh.info
        op = P.opening(self.foot, self.p)
        self.assertLess(info["opening_perimeter_m"], 1.2 * info["ankle_perimeter_m"])
        # the collar round the heel: outside the leg's section by about collar_clear, no closer
        sect = [(q[0], q[1]) for q in op["sect"]]
        h = G.hull(sect)
        for q in op["pts"][op["al"]:op["am"] + 1]:
            d = G.dist_to(h, (q[0], q[1]))
            self.assertTrue(0.3 * self.p.collar_clear <= d <= self.p.collar_clear + 0.012, d)

    def test_rim_is_smooth(self):
        op = P.opening(self.foot, self.p)
        pts = op["pts"][op["kl"]:op["km"] + 1]
        zs = [q[2] for q in pts]
        d2 = [abs(zs[i - 1] - 2 * zs[i] + zs[i + 1]) for i in range(1, len(zs) - 1)]
        self.assertLess(max(d2), 0.004)
        # in plan: no wave (the turn between segments under 35 degrees)
        for a, b, c in zip(pts, pts[1:], pts[2:]):
            t1 = math.atan2(b[1] - a[1], b[0] - a[0])
            t2 = math.atan2(c[1] - b[1], c[0] - b[0])
            turn = abs((t2 - t1 + math.pi) % (2 * math.pi) - math.pi)
            self.assertLess(math.degrees(turn), 35)

    def test_normals_face_out(self):
        sh = self.sh
        cu = sum(q[0] for q in sh.verts) / len(sh.verts)
        for part, ref, sign in (("sole", None, 1), ("bottom", None, 1), ("upper", None, 1), ("cap", None, 1)):
            fs = [f for f, pt in zip(sh.faces, sh.part) if pt == part]
            good = 0
            for f in fs:
                n, c = normal(sh, f), centre(sh, f)
                if part == "bottom":
                    good += n[2] < 0
                elif part == "sole":
                    good += (n[0] * (c[0] - cu) + n[1] * c[1] > 0) or n[2] > 0.9
                else:
                    good += (n[1] * c[1] + n[2] * 0.5 + n[0] * (c[0] - cu)) > 0
            self.assertGreater(good / len(fs), 0.9, part)

    def test_rim_and_heel_reported(self):
        info = self.sh.info
        self.assertEqual(info["heel_rim"], info["rim"][len(info["rim"]) // 2])
        self.assertLess(info["rim_z_min_max"][0], info["rim_z_min_max"][1])


class BowAndFoxingTest(unittest.TestCase):
    """art #199 r12 W: the bow's loops turned toward the toe and tilted out; the foxing's lines by their reach."""

    def test_bow_dir_and_up(self):
        d = P.bow_dir(1.0, 0.0, 0.0)
        self.assertAlmostEqual(d[1], 1.0)
        d = P.bow_dir(-1.0, 55.0, -12.0)
        self.assertGreater(d[0], 0.5)  # toward the toe
        self.assertLess(d[1], 0.0)  # the medial side
        self.assertGreater(d[2], 0.0)  # up, a negative droop
        for sd, tilt in ((1.0, 0.0), (1.0, 40.0), (-1.0, 40.0)):
            dd = P.bow_dir(sd, 55.0, -12.0)
            u = P.bow_up(dd, sd, tilt)
            self.assertAlmostEqual(P._dot(u, dd), 0.0)  # square to the loop
            self.assertGreater(u[2], 0.5)  # still mostly up
            if tilt:
                self.assertGreater(u[1] * sd, 0.2)  # turned toward its own side

    def test_fox_lines_reach(self):
        fox = 36.0
        lines = P.FOX_LINES_MM
        top = [ln for ln in lines if ln[0] < 0][0]
        low = [ln for ln in lines if ln[0] > 0][0]
        self.assertTrue(P.fox_line_mask(fox + top[0], 0.5, fox))  # the top line at the toe
        self.assertTrue(P.fox_line_mask(fox + top[0], 0.02, fox))  # and at the heel
        self.assertTrue(P.fox_line_mask(low[0], 0.02, fox))  # the low line at the heel
        self.assertTrue(P.fox_line_mask(low[0], 0.98, fox))  # both sides of the heel
        self.assertFalse(P.fox_line_mask(low[0], 0.5, fox))  # not round the toe
        self.assertFalse(P.fox_line_mask(low[0], low[2] + 0.02, fox))
        self.assertFalse(P.fox_line_mask(20.0, 0.1, fox))  # white between the lines

    def test_bow_params_build(self):
        sh = G.build(synth_foot(1.2), params(bow=(0.034, 0.017), bow_droop=-12.0, bow_yaw=55.0, bow_tilt=40.0,
                                             bow_lift=0.004))
        self.assertGreater(sh.info["tris_parts"]["laces"], 0)


class SoftBowAndHeelTest(unittest.TestCase):
    """art #199 r12 Z: the bow's loops sag along their length; the heel's back columns round in (heel_deg) and
    swell out (heel_bulge), fading off toward the sides."""

    def test_heel_weight(self):
        self.assertAlmostEqual(P.heel_weight(10, 10, 6), 1.0)
        self.assertAlmostEqual(P.heel_weight(16, 10, 6), 0.0)
        self.assertAlmostEqual(P.heel_weight(4, 10, 6), 0.0)
        self.assertGreater(P.heel_weight(12, 10, 6), P.heel_weight(14, 10, 6))
        self.assertGreater(P.heel_weight(16, 10, 6, 1.5), 0.0)

    def test_col_curve_bulge_swells_out_and_keeps_the_ends(self):
        b, r = (0.0, 0.0, 0.0), (0.02, 0.0, 0.05)  # the rim inward (+x) of the foot
        flat, bul = P.col_curve(b, r, 78.0), P.col_curve(b, r, 78.0, bulge=0.004)
        self.assertEqual(bul[0], flat[0])
        self.assertEqual(bul[-1], flat[-1])
        self.assertTrue(all(q[0] <= f[0] + 1e-12 for q, f in zip(bul, flat)))  # out = away from the rim's side
        off = [f[0] - q[0] for q, f in zip(bul, flat)]
        self.assertGreater(max(off), 0.0016)  # 4/9 of bulge at two thirds up
        self.assertGreater(off.index(max(off)), len(off) // 2)  # swells high, its foot on the sole

    def _bow_low(self, **kw):
        sh = G.build(synth_foot(1.2), params(bow=(0.044, 0.016), bow_droop=20.0, bow_yaw=55.0, bow_tilt=35.0,
                                             bow_seg=14, **kw))
        lace = [i for i, part in enumerate(sh.part) if part == "lace"]
        return min(sh.verts[j][2] for i in lace for j in sh.faces[i]), sh

    def test_bow_sag_lowers_the_loops(self):
        z0, _ = self._bow_low()
        z1, _ = self._bow_low(bow_sag=0.008)
        self.assertLessEqual(z1, z0)

    def test_heel_round_changes_only_the_back(self):
        base = G.build(synth_foot(1.2), params())
        rnd = G.build(synth_foot(1.2), params(heel_deg=55.0, heel_bulge=0.004))
        self.assertEqual(len(base.verts), len(rnd.verts))
        self.assertEqual(base.info["rim"], rnd.info["rim"])  # the opening's rim stays
        moved = [i for i, (a, c) in enumerate(zip(base.verts, rnd.verts)) if math.dist(a, c) > 1e-6]
        self.assertTrue(moved)
        # nothing ahead of the heel's back third moves
        xs = [v[0] for v in base.verts]
        cut = min(xs) + 0.4 * (max(xs) - min(xs))
        self.assertTrue(all(base.verts[i][0] < cut for i in moved))


if __name__ == "__main__":
    unittest.main()
