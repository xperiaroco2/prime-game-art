"""The dungarees' shell top, panels and straps: pure maths (tools/blender/clothes_shell.py; art #196, C1f)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import clothes_shell as H  # noqa: E402


class Regions(unittest.TestCase):
    def test_arm_beyond_the_seam_above_the_armpit(self):
        self.assertEqual(H.region(0.3, 1.27, 0.165, 1.18), H.LEFT)
        self.assertEqual(H.region(-0.3, 1.27, 0.165, 1.18), H.RIGHT)
        self.assertEqual(H.region(0.1, 1.27, 0.165, 1.18), H.TORSO)
        self.assertEqual(H.region(0.17, 1.0, 0.165, 1.18), H.TORSO)  # the hip below the armpit


class Uvs(unittest.TestCase):
    def test_torso_front_centre_mid_island_and_v_by_height(self):
        u, v = H.torso_uv(0.0, -0.1, 1.2, 0.02, 0.0, 0.5, 0.1, 2.0, 1.35)
        self.assertAlmostEqual(u, 0.25)
        self.assertAlmostEqual(v, 0.1 + 0.15 * 2.0)
        ub, _ = H.torso_uv(0.0, 0.2, 1.2, 0.02, 0.0, 0.5, 0.1, 2.0, 1.35)
        self.assertTrue(ub < 1e-9 or ub > 0.5 - 1e-9)  # the back centre is the seam

    def test_arm_v_up_from_the_cuff_both_sides(self):
        for sgn in (1, -1):
            _, v = H.arm_uv(sgn * 0.5, 0.07, 1.3, 0.625, 0.068, 1.277, 0.6, 0.2, 0.0, 2.0)
            self.assertAlmostEqual(v, 0.125 * 2.0)
        u_top, _ = H.arm_uv(0.5, 0.068, 1.32, 0.625, 0.068, 1.277, 0.6, 0.2, 0.0, 2.0)
        self.assertAlmostEqual(u_top, 0.7)  # the top of the arm in the island's middle

    def test_unwrap_keeps_a_face_whole_across_the_seam(self):
        self.assertEqual(H.unwrap([0.1, 0.12, 0.11], 0.0, 0.5), [0.1, 0.12, 0.11])
        us = H.unwrap([0.49, 0.01, 0.495], 0.0, 0.5)
        self.assertAlmostEqual(us[1], 0.51)
        self.assertLess(max(us) - min(us), 0.05)


class Stripes(unittest.TestCase):
    def test_white_first_then_navy_even_widths(self):
        p = 0.04
        self.assertEqual(H.stripe_cover(0.005, 0.005, p, 0.5), 0.0)  # white at the edge
        self.assertEqual(H.stripe_cover(0.025, 0.025, p, 0.5), 1.0)
        self.assertAlmostEqual(H.stripe_cover(0.0, p, p, 0.5), 0.5)
        self.assertAlmostEqual(H.stripe_cover(0.0, 10 * p, p, 0.5), 0.5)

    def test_box_filter_at_an_edge(self):
        self.assertAlmostEqual(H.stripe_cover(0.019, 0.021, 0.04, 0.5), 0.5)
        self.assertAlmostEqual(H.stripe_cover(0.021, 0.019, 0.04, 0.5), 0.5)  # either order


class Offsets(unittest.TestCase):
    def test_clearance_inside_the_bib_never_below_the_floor(self):
        self.assertEqual(H.clearance(0.006, None, 0.003, 0.002), 0.006)
        self.assertAlmostEqual(H.clearance(0.006, 0.007, 0.003, 0.002), 0.004)
        self.assertEqual(H.clearance(0.006, 0.003, 0.003, 0.002), 0.002)
        self.assertEqual(H.clearance(0.006, 0.05, 0.003, 0.002), 0.006)

    def test_taper_to_the_hem(self):
        self.assertEqual(H.taper(1.1, 0.95, 1.02, 0.002, 0.006), 0.006)
        self.assertEqual(H.taper(0.9, 0.95, 1.02, 0.002, 0.006), 0.002)
        self.assertAlmostEqual(H.taper(0.985, 0.95, 1.02, 0.002, 0.006), 0.004)


class Panels(unittest.TestCase):
    ARGS = dict(z_waist=1.0, bib_hw=0.105, bib_top=1.195, back_y=0.03, z_apex=1.12, back_hw_waist=0.12,
                back_hw_apex=0.03)

    def test_trousers_bib_and_back_kept_the_rest_goes(self):
        k = lambda x, y, z: H.keep_face(x, y, z, **self.ARGS)
        self.assertTrue(k(0.2, 0.0, 0.9))  # the trousers
        self.assertTrue(k(0.05, -0.08, 1.15))  # the bib
        self.assertFalse(k(0.15, -0.08, 1.15))  # beside the bib: the old top
        self.assertFalse(k(0.05, -0.06, 1.25))  # above the bib
        self.assertTrue(k(0.1, 0.12, 1.01))  # the back panel at the waist
        self.assertFalse(k(0.1, 0.12, 1.10))  # outside the V
        self.assertTrue(k(0.0, 0.12, 1.11))
        self.assertFalse(k(0.0, 0.12, 1.13))  # above the apex
        self.assertFalse(k(0.17, 0.01, 1.05))  # the side above the waistband

    def test_back_halfwidth_narrows(self):
        self.assertEqual(H.back_halfwidth(0.95, 1.0, 1.12, 0.12, 0.03), 0.12)
        self.assertAlmostEqual(H.back_halfwidth(1.06, 1.0, 1.12, 0.12, 0.03), 0.075)
        self.assertEqual(H.back_halfwidth(1.2, 1.0, 1.12, 0.12, 0.03), 0.0)


class Straps(unittest.TestCase):
    def test_strap_x_piecewise_and_held(self):
        ts, xs = [-1.5, 0.5, 2.2], [0.085, 0.1, 0.015]
        self.assertEqual(H.strap_x(-2.0, ts, xs), 0.085)
        self.assertAlmostEqual(H.strap_x(-0.5, ts, xs), 0.0925)
        self.assertAlmostEqual(H.strap_x(1.35, ts, xs), 0.0575)
        self.assertEqual(H.strap_x(3.0, ts, xs), 0.015)


class Neck(unittest.TestCase):
    def test_neck_plane_up_and_through_both_points(self):
        co, no = H.neck_plane(-0.06, 1.33, 0.09, 1.36)
        self.assertAlmostEqual(math.hypot(*no), 1.0)
        self.assertGreater(no[2], 0.9)
        self.assertAlmostEqual(H.plane_side((0.0, 0.09, 1.36), co, no), 0.0)
        self.assertGreater(H.plane_side((0.0, 0.0, 1.40), co, no), 0.0)  # the neck above: cut away
        self.assertLess(H.plane_side((0.1, 0.0, 1.30), co, no), 0.0)  # the shoulder below: kept


class Finish(unittest.TestCase):
    def test_lat_us_lips_then_an_even_flat_top(self):
        self.assertEqual(H.lat_us(5, 0.1), [0.0, 0.1, 0.5, 0.9, 1.0])
        with self.assertRaises(ValueError):
            H.lat_us(3, 0.1)

    def test_stitch_mask_two_dashed_columns(self):
        m = H.stitch_mask(41, 8, [0.2, 0.8], 3, 2)
        on = {x for row in m for x, v in enumerate(row) if v}
        self.assertEqual(on, {8, 32})
        self.assertEqual([m[r][8] for r in range(8)], [True, True, True, False, False, True, True, True])

    def test_seam_wrap_takes_the_other_side(self):
        pairs = H.seam_wrap_cols(18, 20, 120, 123)
        self.assertEqual(pairs[:2], [(18, 118), (19, 119)])
        self.assertEqual(pairs[2:], [(120, 20), (121, 21), (122, 22)])

    def test_buckle_ring_closed_with_its_sizes(self):
        t, s, n = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
        vs, qs = H.buckle_ring((0.1, -0.05, 1.16), t, s, n, 0.0215, 0.011, 0.004, 0.0005, 0.0035, 0.003)
        self.assertEqual((len(vs), len(qs)), (32, 32))
        xs = [v[0] for v in vs]
        self.assertAlmostEqual(max(xs) - min(xs), 0.043)
        ys = [v[1] for v in vs]
        self.assertAlmostEqual(min(ys), -0.05 - 0.0035)  # out along n
        edges = {}
        for q in qs:
            for a, b in zip(q, q[1:] + q[:1]):
                edges[frozenset((a, b))] = edges.get(frozenset((a, b)), 0) + 1
        self.assertEqual(set(edges.values()), {2})  # a closed ring: each edge in two quads

    def test_button_dome_on_top(self):
        t, s, n = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
        vs, fs = H.button((0.0, 0.0, 0.0), t, s, n, 0.0065, 0.0005, 0.003, 0.001, 10)
        self.assertEqual((len(vs), len(fs)), (21, 20))
        self.assertAlmostEqual(vs[-1][1], -0.004)
        self.assertEqual(sum(len(f) - 2 for f in fs), 30)

    def test_button_rings_from_shuffled_faces(self):  # art #199 r12 O: the side buttons rebuilt in place
        t, s, n = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
        vs, fs = H.button((0.0, 0.0, 0.0), t, s, n, 0.0065, 0.0005, 0.002, 0.0028, 24, 3)
        perm = list(range(len(vs)))
        perm = perm[37:] + perm[:37]  # the indices moved, as the denim stage's deletes move them
        top, rings = H.button_rings([[perm[i] for i in f] for f in fs])
        self.assertEqual(top, perm[len(vs) - 1])
        self.assertEqual([len(r) for r in rings], [24] * 5)
        back = {p: i for i, p in enumerate(perm)}
        for k, ring in enumerate(rings):  # ring k from the base up, its vertices in turning order, one start for all
            self.assertEqual({back[v] // 24 for v in ring}, {k})
            steps = {(back[b] - back[a]) % 24 for a, b in zip(ring, ring[1:] + ring[:1])}
            self.assertEqual(len(steps), 1)
            self.assertIn(steps.pop(), (1, 23))
        self.assertEqual(len({back[r[0]] % 24 for r in rings}), 1)
        self.assertIsNone(H.button_rings([[0, 1, 2], [2, 3, 0]]))

    def test_button_round_dome(self):  # art #199 r12 N: more sides and a round cap, the top still at z1 + dome
        t, s, n = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
        vs, fs = H.button((0.0, 0.0, 0.0), t, s, n, 0.0065, 0.0005, 0.002, 0.0028, 24, 3)
        self.assertEqual((len(vs), len(fs)), (24 * 5 + 1, 24 * 5))
        self.assertAlmostEqual(min(v[1] for v in vs), -0.0048)
        # each ring of the cap lies on the quarter ellipse (radius 0.85 r, height dome) over z1
        for k in range(2, 5):
            ring = vs[k * 24:(k + 1) * 24]
            rr, z = math.hypot(ring[0][0], ring[0][2]), -ring[0][1] - 0.002
            self.assertAlmostEqual((rr / (0.85 * 0.0065)) ** 2 + (z / 0.0028) ** 2, 1.0)
        edges = {}
        for f in fs:
            for a, b in zip(f, f[1:] + f[:1]):
                edges[frozenset((a, b))] = edges.get(frozenset((a, b)), 0) + 1
        self.assertEqual(sorted(set(edges.values())), [1, 2])  # open only underneath
        self.assertEqual(sum(1 for c in edges.values() if c == 1), 24)

    def test_round_rect_corners(self):
        pts = H.round_rect(0.02, 0.01, 0.002, 4)
        self.assertEqual(len(pts), 16)
        self.assertAlmostEqual(max(p[0] for p in pts), 0.02)
        self.assertAlmostEqual(max(p[1] for p in pts), 0.01)
        self.assertAlmostEqual(min(p[0] for p in pts), -0.02)

    def test_buckle_wire_closed_tube(self):  # art #199 r12 N: the slider a round steel wire
        t, s, n = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
        vs, qs = H.buckle_wire((0.1, -0.05, 1.16), t, s, n, 0.0215, 0.011, 0.0035, 0.0005, 0.0035, 8, 4)
        self.assertEqual((len(vs), len(qs)), (8 * 16, 8 * 16))
        xs = [v[0] for v in vs]
        self.assertAlmostEqual(max(xs) - min(xs), 0.043)
        ys = [v[1] for v in vs]
        self.assertAlmostEqual(min(ys), -0.05 - 0.0035)
        self.assertAlmostEqual(max(ys), -0.05 - 0.0005)
        edges = {}
        for q in qs:
            for a, b in zip(q, q[1:] + q[:1]):
                edges[frozenset((a, b))] = edges.get(frozenset((a, b)), 0) + 1
        self.assertEqual(set(edges.values()), {2})  # closed: each edge in two quads



class Openings(unittest.TestCase):
    def test_edge_loops_split_runs_longest_first(self):
        edges = [(0, 1), (1, 2), (2, 0), (5, 6), (6, 7), (7, 8), (8, 5), (10, 11)]
        self.assertEqual(H.edge_loops(edges), [[5, 6, 7, 8], [0, 1, 2], [10, 11]])
        self.assertEqual(H.edge_loops([]), [])

    def test_the_collar_not_the_hole_beside_it(self):
        neck = (0.0, 0.02, 1.40)
        loops = [((0.0, 0.01, 1.35), 0.62),  # the collar
                 ((0.09, 0.03, 1.30), 0.20),  # a hidden-face hole under the strap, near the neck
                 ((0.0, -0.1, 1.10), 0.90),  # the bib's hole: long, but far
                 ((0.0, 0.0, 0.95), 1.80)]  # the tucked hem
        self.assertEqual(H.pick_openings(loops, neck, 0.15), [0])

    def test_both_layers_of_a_hem_and_none_when_far(self):
        ankle = (0.1, 0.0, 0.08)
        loops = [((0.1, 0.0, 0.15), 0.40), ((0.1, 0.0, 0.16), 0.36), ((0.1, -0.05, 0.2), 0.05)]
        self.assertEqual(H.pick_openings(loops, ankle, 0.3), [0, 1])
        self.assertEqual(H.pick_openings(loops, (0.0, 0.0, 1.4), 0.15), [])

    def test_every_piece_has_its_joints(self):
        self.assertEqual(H.OPENINGS["top"], ("Neck", "LeftHand", "RightHand"))
        for joints in H.OPENINGS.values():
            for jn in joints:
                self.assertIn(jn, H.OPENING_REACH)



class Follow(unittest.TestCase):
    def test_share_blends_and_normalises(self):
        own, panel = {"Chest": 1.0}, {"Chest": 0.5, "Spine": 0.5}
        self.assertEqual(H.follow_row(own, panel, 0.0), {"Chest": 1.0})
        self.assertEqual(H.follow_row(own, panel, 1.0), {"Chest": 0.5, "Spine": 0.5})
        half = H.follow_row(own, panel, 0.5)
        self.assertAlmostEqual(half["Chest"], 0.75)
        self.assertAlmostEqual(half["Spine"], 0.25)
        self.assertEqual(H.follow_row(own, panel, 2.0), H.follow_row(own, panel, 1.0))  # clamped

    def test_four_bones_at_most(self):
        own = {"A": 0.3, "B": 0.3, "C": 0.2, "D": 0.2}
        panel = {"E": 0.9, "A": 0.1}
        row = H.follow_row(own, panel, 0.5)
        self.assertEqual(len(row), 4)
        self.assertAlmostEqual(sum(row.values()), 1.0)
        self.assertIn("E", row)

class WaistBand(unittest.TestCase):
    """C1i: the band the built waistband replaces, the top pulled in under the panels, the strip's lats."""

    def band(self, x, y, z):
        return H.in_waist_band(x, y, z, 1.0, 0.04, 0.105, 0.03, 0.12)

    def test_band_is_the_sides_below_the_waist_only(self):
        self.assertTrue(self.band(0.14, 0.0, 0.98))  # the hip's side
        self.assertTrue(self.band(0.11, -0.05, 0.99))  # the front just beside the bib
        self.assertTrue(self.band(0.13, 0.08, 0.97))  # the back beside the panel
        self.assertFalse(self.band(0.05, -0.08, 0.98))  # under the bib
        self.assertFalse(self.band(0.05, 0.09, 0.98))  # under the back panel
        self.assertFalse(self.band(0.14, 0.0, 1.01))  # above the waistband line
        self.assertFalse(self.band(0.14, 0.0, 0.95))  # the trousers below the band

    def test_under_offset_pulls_in_by_share_never_out(self):
        self.assertAlmostEqual(H.under_offset(0.006, 1.0, 0.0015), 0.0015)
        self.assertAlmostEqual(H.under_offset(0.006, 0.0, 0.0015), 0.006)
        self.assertAlmostEqual(H.under_offset(0.006, 0.4, 0.0015), 0.0042)
        self.assertAlmostEqual(H.under_offset(0.001, 1.0, 0.0015), 0.001)
        self.assertAlmostEqual(H.under_offset(0.006, 3.0, 0.0015), 0.0015)

    def test_band_lats_lip_flat_ledge(self):
        lats = H.band_lats(0.038, 0.003, 0.004, 3)
        self.assertEqual(lats, [(0.0, -0.003), (0.0, 0.0), (0.019, 0.0), (0.038, 0.0), (0.038, -0.004)])
        with self.assertRaises(ValueError):
            H.band_lats(0.038, 0.003, 0.004, 1)

    def test_band_offset_runs_low_to_high(self):
        self.assertAlmostEqual(H.band_offset(0.0, 0.015, 0.009), 0.015)
        self.assertAlmostEqual(H.band_offset(1.0, 0.015, 0.009), 0.009)
        self.assertAlmostEqual(H.band_offset(0.5, 0.015, 0.009), 0.012)
        self.assertAlmostEqual(H.band_offset(2.0, 0.015, 0.009), 0.009)

    def test_blend_rows_weights_by_nearness(self):
        row = H.blend_rows([({"Hips": 1.0}, 0.01), ({"Spine": 1.0}, 0.03)])
        self.assertAlmostEqual(row["Hips"], 0.75)
        self.assertAlmostEqual(row["Spine"], 0.25)
        self.assertEqual(H.blend_rows([]), {})
        many = H.blend_rows([({b: 1.0}, 0.01 * (i + 1)) for i, b in enumerate("ABCDEF")])
        self.assertEqual(sorted(many), ["A", "B", "C", "D"])
        self.assertAlmostEqual(sum(many.values()), 1.0)

    def test_inward_flap_only_at_the_edges_turned_in(self):
        def flap(x, y, z, nx, ny, hw=0.12):
            return H.inward_flap(x, y, z, nx, ny, 0.968, 1.10, 0.015, 0.105, 0.03, hw, 0.025)
        self.assertTrue(flap(0.10, -0.05, 1.03, -1.0, 0.0))  # the bib's side edge, facing in
        self.assertFalse(flap(0.10, -0.05, 1.03, 1.0, 0.0))  # the same edge facing out
        self.assertFalse(flap(0.03, -0.08, 1.03, 0.0, 1.0))  # the bib's middle, whatever it faces
        self.assertFalse(flap(0.10, -0.05, 1.12, -1.0, 0.0))  # above the zone
        self.assertTrue(flap(0.11, 0.06, 0.99, -1.0, 0.0))  # the back panel's edge at the waist
        self.assertFalse(flap(0.04, 0.09, 1.08, 0.0, -1.0, hw=0.08))  # inside the narrowing V


class EdgePeel(unittest.TestCase):
    """C1j: the tracked panel point's face and the panels' edge peel."""

    def test_min_altitude_triangle_and_quad(self):
        self.assertAlmostEqual(H.min_altitude([0.03, 0.04, 0.05], 0.0006), 0.024)
        self.assertAlmostEqual(H.min_altitude([0.02, 0.01, 0.02, 0.01], 0.0002), 0.01)
        self.assertEqual(H.min_altitude([], 0.0), 0.0)

    def test_track_face_skips_a_sliver_and_a_folded_face(self):
        # the chameleon's r26 case: a 36.5 / 40.0 / 3.7 mm triangle of 19.3 mm2 (its altitude about 1 mm)
        self.assertFalse(H.track_face_ok([0.03647, 0.03999, 0.00366], 19.273e-6, [0.17, 0.99, 0.19]))
        # the axolotl's: a broad face wound against most of its neighbours
        self.assertFalse(H.track_face_ok([0.0399, 0.0314, 0.0134], 182.9e-6, [0.999, -0.42, 0.887, -0.696, -0.963,
                                                                              -0.964, -0.978, -0.941]))
        self.assertTrue(H.track_face_ok([0.01, 0.01, 0.0141], 50e-6, [0.99, 0.95, 0.9]))
        self.assertTrue(H.track_face_ok([0.01, 0.01, 0.0141], 50e-6, []))

    def test_near_panel_edge_both_sides_of_the_cut(self):
        def near(x, y, z, hw=0.12):
            return H.near_panel_edge(x, y, z, 0.96, 1.2, 0.105, 0.03, hw, 0.02)
        self.assertTrue(near(0.095, -0.06, 1.05))
        self.assertTrue(near(-0.115, -0.06, 1.05))
        self.assertFalse(near(0.05, -0.08, 1.05))  # the bib's middle
        self.assertFalse(near(0.095, -0.06, 1.25))  # above the zone
        self.assertTrue(near(0.11, 0.06, 1.0))  # the back panel's edge
        self.assertFalse(near(0.02, 0.09, 1.05, hw=0.08))  # inside the narrowing V
        self.assertFalse(near(0.11, 0.01, 1.0))  # the hip between the panels: left alone

    def test_edge_defect_only_on_an_open_edge(self):
        self.assertFalse(H.edge_defect(False, -0.9, 0.0001, 1e-7, -1.0))  # inside the cloth: never (no hole)
        self.assertTrue(H.edge_defect(True, -0.3, 0.004, 20e-6, 0.9))  # turned in
        self.assertTrue(H.edge_defect(True, 0.8, 0.0005, 20e-6, 0.9))  # a sliver
        self.assertTrue(H.edge_defect(True, 0.8, 0.004, 1e-6, 0.9))  # a crumb
        self.assertTrue(H.edge_defect(True, 0.8, 0.004, 20e-6, -0.5))  # folded back
        self.assertFalse(H.edge_defect(True, 0.8, 0.004, 20e-6, 0.9))  # a clean edge face


    def test_shirt_texel_is_light_and_grey(self):
        self.assertTrue(H.shirt_texel(0.92, 0.93, 0.95))  # the shirt's white
        self.assertFalse(H.shirt_texel(0.15, 0.2, 0.35))  # denim
        self.assertFalse(H.shirt_texel(0.9, 0.55, 0.2))  # orange top-stitching
        self.assertFalse(H.shirt_texel(0.0, 0.0, 0.0))

    def test_cleared_by_face_centres_not_vertices(self):
        # a strip of trouser faces just under the waist line beside the bib: their top vertices lie on z = 1.0 and on
        # the outer side of the bib's x-plane, but their centres are below the waist; a clearing cut killed those
        # vertices and so the faces (the second review's major); the face test keeps them
        under = [-0.016, -0.016, -0.016]  # centres' sides of the plane z = 1.0 (the trousers)
        above = [0.012, 0.03]
        self.assertEqual(H.cleared(under + above, [True] * 5, True), [False, False, False, True, True])
        self.assertEqual(H.cleared(under + above, [True] * 5, False), [True, True, True, False, False])
        self.assertEqual(H.cleared(under + above, [True] * 5, None), [False] * 5)
        self.assertEqual(H.cleared([0.02, 0.02], [False, True], True), [False, True])  # only the picked faces
        self.assertEqual(H.cleared([1e-8, -1e-8], [True, True], True), [False, False])  # on the plane: kept
        # and the garment's pick: the trousers' faces under the waist stay beside the bib and the back panel
        for x, y in ((0.13, -0.08), (-0.2, 0.0), (0.15, 0.09)):
            self.assertTrue(H.keep_face(x, y, 0.9999, 1.0, 0.105, 1.2, 0.03, 1.15, 0.12, 0.05))
            self.assertFalse(H.keep_face(x, y, 1.0001, 1.0, 0.105, 1.2, 0.03, 1.15, 0.12, 0.05))

    def test_flood_peels_only_from_an_open_edge(self):
        nbrs = [[1], [0, 2], [1, 3], [2], [5], [4]]  # a chain 0-1-2-3 and a pair 4-5
        self.assertEqual(H.flood([0], nbrs, {0, 1, 3}), {0, 1})  # 3 is not reached past 2
        self.assertEqual(H.flood([], nbrs, {4, 5}), set())  # light faces inside the cloth: no hole
        self.assertEqual(H.flood([2], nbrs, {0, 1}), set())  # a seed that is not allowed

    def test_opening_dist_of_no_openings_is_infinite(self):
        self.assertEqual(H.opening_dist(None), math.inf)
        self.assertFalse(H.opening_dist(None) < 0.04)
        self.assertEqual(H.opening_dist(0.02), 0.02)

    def test_point_at_z_on_the_band_column(self):
        col = [(0.1, 0.0, 1.00), (0.11, 0.0, 1.02), (0.12, 0.01, 1.04)]
        x, y, z = H.point_at_z(col, 1.03)
        self.assertAlmostEqual(x, 0.115)
        self.assertAlmostEqual(y, 0.005)
        self.assertAlmostEqual(z, 1.03)
        self.assertEqual(H.point_at_z(col, 0.9), col[0])
        self.assertEqual(H.point_at_z(col, 1.1), col[-1])

    def test_band_bridge_lifts_the_groove_only(self):
        # r12 P: a row round the back, r = 0.10 - 0.5 x^2, with a 13 mm groove at the centre line
        xs = [0.0, 0.004, 0.008, 0.012, 0.016, 0.020, 0.024, 0.028, 0.032]
        rs = [0.10 - 0.5 * x * x for x in xs]
        dented = [r - (0.013 if x < 0.006 else 0.0) for x, r in zip(xs, rs)]
        out = H.band_bridge(xs, dented, 0.012)
        for x, r, o in zip(xs, rs, out):
            self.assertAlmostEqual(o, r, places=6, msg=x)
        bulged = [r + 0.002 if x < 0.006 else r for x, r in zip(xs, rs)]
        for b, o in zip(bulged, H.band_bridge(xs, bulged, 0.012)):    # never in
            self.assertAlmostEqual(o, b, places=9)
        self.assertEqual(H.band_bridge(xs, dented, 0.0), dented)        # off
        self.assertEqual(H.band_bridge(xs[:2], dented[:2], 0.012), dented[:2])   # nothing to fit

    def test_rib_weight(self):
        # r12 Q: the collar rib: full near the rim, a ramp at its lower edge, nothing past it or when off
        self.assertEqual(H.rib_weight(0.0, 0.012, 0.004), 1.0)
        self.assertEqual(H.rib_weight(0.008, 0.012, 0.004), 1.0)
        self.assertAlmostEqual(H.rib_weight(0.010, 0.012, 0.004), 0.5)
        self.assertEqual(H.rib_weight(0.012, 0.012, 0.004), 0.0)
        self.assertEqual(H.rib_weight(0.0, 0.0, 0.004), 0.0)

    def test_band_weight(self):
        # r12 X: the collar's and cuffs' bands: full raise in the band, a ramp under its edge, nothing past it or off
        self.assertEqual(H.band_weight(0.0, 0.016, 0.003), 1.0)
        self.assertEqual(H.band_weight(-0.016, 0.016, 0.003), 1.0)
        self.assertAlmostEqual(H.band_weight(-0.0175, 0.016, 0.003), 0.5)
        self.assertEqual(H.band_weight(-0.020, 0.016, 0.003), 0.0)
        self.assertEqual(H.band_weight(-0.017, 0.016, 0.0), 0.0)
        self.assertEqual(H.band_weight(0.0, 0.0, 0.003), 0.0)

    def test_band_v(self):
        # the rim at the patch's start, the band's edge at its end, the lip (inside the rim) and beyond clamped
        lo, hi = H.COLLAR_V
        self.assertAlmostEqual(H.band_v(0.0, 0.016, lo, hi), lo)
        self.assertAlmostEqual(H.band_v(-0.008, 0.016, lo, hi), (lo + hi) / 2)
        self.assertAlmostEqual(H.band_v(-0.03, 0.016, lo, hi), hi)
        self.assertAlmostEqual(H.band_v(0.002, 0.016, lo, hi), lo)

    def test_band_face(self):
        # art #199 r12 AB: inside one band, the face takes it as is
        w = {1: 0.016, 2: 0.025}
        self.assertEqual(H.band_face([2, 2, 2], [0.0, 0.01, 0.02], w), (2, [0.0, 0.01, 0.02]))
        # ab7's pentagon on the right cuff: three vertices on the 2.5 cm line, one 1.25 cm in, one 2.81 cm out
        # (unlabelled): the cuff's patch, the outer vertex at the band's edge
        self.assertEqual(H.band_face([2, 2, 0, 2, 2], [0.0125, 0.025, -1.0, 0.025, 0.025], w),
                         (2, [0.0125, 0.025, 0.025, 0.025, 0.025]))
        # a face just outside the band touches its edge only with vertices on the line: it keeps the stripes
        self.assertIsNone(H.band_face([2, 2, 0], [0.025, 0.0245, -1.0], w))
        # the collar's narrower band uses its own width
        self.assertIsNone(H.band_face([1, 1, 0], [0.016, 0.0135, -1.0], w))
        self.assertEqual(H.band_face([1, 0, 0], [0.004, -1.0, -1.0], w), (1, [0.004, 0.016, 0.016]))
        # no band, two bands, or a vertex with no distance: the stripes
        self.assertIsNone(H.band_face([0, 0, 0], [-1.0, -1.0, -1.0], w))
        self.assertIsNone(H.band_face([1, 2, 2], [0.01, 0.01, 0.01], w))
        self.assertIsNone(H.band_face([2, 2, 2], [0.01, -1.0, 0.01], w))

    def test_band_patches_clear_of_the_stripes(self):
        # the collar's patch lies under the torso's first stripe row (v0 0.06), the cuffs' over a sleeve's shoulder
        # end (0.01 + ~0.45 m * 1.29 per m)
        self.assertLess(H.COLLAR_V[1] + 0.008, 0.06)
        self.assertGreater(H.CUFF_V[0] - 0.008, 0.01 + 0.5 * 1.29)

    def test_navy_start(self):
        # period 22 mm, 45.5 % navy: white 12 mm, then navy; the next navy start at or after d
        self.assertAlmostEqual(H.navy_start(0.0, 0.022, 0.455), 0.01199, places=4)
        self.assertAlmostEqual(H.navy_start(0.0119, 0.022, 0.455), 0.01199, places=4)
        self.assertAlmostEqual(H.navy_start(0.0125, 0.022, 0.455), 0.03399, places=4)
        self.assertGreater(H.stripe_cover(H.navy_start(0.02, 0.022, 0.455) + 1e-4,
                                          H.navy_start(0.02, 0.022, 0.455) + 2e-4, 0.022, 0.455), 0.99)

    def test_rib_shade(self):
        self.assertAlmostEqual(H.rib_shade(0, 4, 0.08), 1.0)
        self.assertAlmostEqual(H.rib_shade(2, 4, 0.08), 0.92)
        self.assertEqual(H.rib_shade(3, 0, 0.08), 1.0)
        self.assertEqual(H.rib_shade(3, 4, 0.0), 1.0)

    def test_band_lows_smooth_and_stay_out(self):
        # r12 Q: a wavy lower edge (wrinkles under it): the envelope then the rounds; the old setting kept
        wavy = [0.010 + (0.003 if i % 3 == 0 else 0.0) for i in range(30)]
        out = H.band_lows(wavy, "12,2")
        mid = out[4:-4]
        self.assertLess(max(mid) - min(mid), 0.0002)                       # smooth: no more station waves
        self.assertGreaterEqual(min(mid), 0.013 - 1e-9)                   # out: never under a bump
        import clothes_strap as S
        self.assertEqual(H.band_lows(wavy, "3,0"), S.smooth_open(wavy, 3))   # the old rounds
        self.assertEqual(len(out), 30)
        self.assertAlmostEqual(out[0], 0.013, places=9)                      # ends: the envelope's, kept
        self.assertAlmostEqual(out[-1], 0.013, places=9)

    def test_band_widen_reaches_the_width_on_its_sides(self):
        xs, nxs = [0.02, 0.06, 0.09, 0.105, 0.09], [0.05, 0.3, 0.8, 1.0, 0.8]
        out = H.band_widen(xs, nxs, 0.12)
        self.assertAlmostEqual(max(out), 0.12, places=6)
        self.assertAlmostEqual(out[3], 0.12, places=6)        # the side-facing point takes it
        self.assertLess(out[0] - xs[0], 0.0003)               # the front-facing one barely moves
        self.assertTrue(all(o >= x for o, x in zip(out, xs)))
        self.assertEqual(H.band_widen(xs, nxs, 0.10), xs)     # already that wide: unchanged
        self.assertEqual(H.band_widen([], [], 0.12), [])
        self.assertGreater(H.band_widen([-0.105], [-1.0], 0.12)[0], 0.1199)  # |x| on the other side

    def test_band_end_stays_inside_the_panel(self):
        self.assertEqual(H.band_end(0.01, None), (0.01, False))
        off, on = H.band_end(0.01, 0.006)
        self.assertAlmostEqual(off, 0.004)
        self.assertFalse(on)
        self.assertEqual(H.band_end(0.003, 0.02), (0.003, False))
        off, on = H.band_end(0.01, 0.0021)  # the panel at the body: the floor, counted
        self.assertAlmostEqual(off, 0.0005)
        self.assertTrue(on)


class BodyPlanes(unittest.TestCase):  # E1b: the cut planes from a body's own bones
    def test_the_reference_body_gets_the_defaults_but_the_cuff(self):
        pl = H.body_planes(1.028, 1.339, 0.041, (0.152, 0.065, 1.277), 0.644)
        self.assertAlmostEqual(pl["cuff_x"], 0.609)
        self.assertAlmostEqual(pl["seam_x"], 0.165)
        self.assertAlmostEqual(pl["arm_z"], 1.18)
        self.assertAlmostEqual(pl["waist"], 1.0)
        self.assertEqual(pl["arm_axis"], (0.065, 1.277))
        for a, b in zip(pl["neck"], (-0.06, 1.335, 0.09, 1.365)):
            self.assertAlmostEqual(a, b)

    def test_a_smaller_body_moves_every_plane_with_its_bones(self):  # D3's B13
        pl = H.body_planes(0.980, 1.274, 0.041, (0.129, 0.041, 1.216), 0.598)
        self.assertAlmostEqual(pl["cuff_x"], 0.563)
        self.assertAlmostEqual(pl["seam_x"], 0.142)
        self.assertAlmostEqual(pl["z_scale"], 0.294 / 0.311)
        self.assertAlmostEqual(pl["waist"], 0.980 - 0.028 * 0.294 / 0.311)
        self.assertLess(pl["arm_z"], 1.216)  # the sleeve's seam still under the arm's axis
        self.assertLess(pl["bib"][1], pl["neck"][1])
        self.assertEqual(pl["arm_axis"], (0.041, 1.216))

    def test_waist_z_sets_the_waist_alone(self):  # M2c: the m2 dungarees' band under B13's bones' waist
        pl = H.body_planes(0.980, 1.274, 0.041, (0.129, 0.041, 1.216), 0.598)
        low = H.body_planes(0.980, 1.274, 0.041, (0.129, 0.041, 1.216), 0.598, waist_z=0.93)
        self.assertAlmostEqual(low["waist"], 0.93)
        for k in pl:
            if k != "waist":
                self.assertEqual(low[k], pl[k])

    def test_a_neck_under_the_chest_is_refused(self):
        with self.assertRaises(ValueError):
            H.body_planes(1.3, 1.2, 0.04, (0.15, 0.06, 1.27), 0.64)




class M2gHelpers(unittest.TestCase):  # M2g: the bib side's striped walls, the turn-ups' cut
    def test_face_samples_count_and_inside(self):
        tri = [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)]
        c = (1 / 3, 1 / 3)
        pts = H.face_samples(c, tri)
        self.assertEqual(len(pts), 10)
        self.assertEqual(len(H.face_samples((0.5, 0.5), [(0, 0), (1, 0), (1, 1), (0, 1)])), 13)
        for x, y in pts:  # all inside the triangle
            self.assertGreaterEqual(x, -1e-9)
            self.assertGreaterEqual(y, -1e-9)
            self.assertLessEqual(x + y, 1 + 1e-9)

    def test_face_samples_catch_a_stripe(self):
        # a white band 0.55 < v < 0.75 of a unit quad: the old 5 samples (centre, corners at 0.7) miss it
        quad = [(0, 0), (1, 0), (1, 1), (0, 1)]
        old = [(0.5, 0.5)] + [(0.5 + 0.7 * (x - 0.5), 0.5 + 0.7 * (y - 0.5)) for x, y in quad]
        self.assertFalse(any(0.55 < y < 0.75 for _x, y in old))
        self.assertTrue(any(0.55 < y < 0.75 for _x, y in H.face_samples((0.5, 0.5), quad)))

    def test_cut_ramp(self):
        self.assertEqual(H.cut_ramp(0.150, 0.163, 0.002), 1.0)
        self.assertEqual(H.cut_ramp(0.170, 0.163, 0.002), 0.0)
        self.assertAlmostEqual(H.cut_ramp(0.163, 0.163, 0.002), 0.5)
        self.assertAlmostEqual(H.cut_ramp(0.1625, 0.163, 0.002), 0.75)


class M2hHelpers(unittest.TestCase):  # M2h: the turn-ups' relax
    def test_relax_weight(self):
        self.assertEqual(H.relax_weight(0.10, 0.20, 0.03), 1.0)
        self.assertEqual(H.relax_weight(0.20, 0.20, 0.03), 0.0)
        self.assertEqual(H.relax_weight(0.25, 0.20, 0.03), 0.0)
        self.assertAlmostEqual(H.relax_weight(0.185, 0.20, 0.03), 0.5)
        self.assertTrue(0.0 < H.relax_weight(0.19, 0.20, 0.03) < 0.5)

    def test_outward_only_never_comes_in(self):  # M2i
        self.assertEqual(H.outward_only(0.060, 0.065), 0.065)
        self.assertEqual(H.outward_only(0.070, 0.065), 0.070)

    def test_loop_nbrs_stay_on_the_loop(self):
        edges = [(0, 1), (1, 2), (2, 0), (2, 7), (7, 8)]  # a hem loop 0-1-2 and an open run up the leg 2-7-8
        got = H.loop_nbrs(edges, {0, 1, 2})
        self.assertEqual({k: sorted(v) for k, v in got.items()}, {0: [1, 2], 1: [0, 2], 2: [0, 1]})
        self.assertEqual(H.loop_nbrs([], {4}), {4: []})


class CuffRing(unittest.TestCase):
    """M2j: the built cuff's cross-section and the per-angle smoothing."""

    def test_profile_is_a_closed_rolled_band(self):
        pts = H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118)
        self.assertEqual(len(pts), 10)
        for r, z in pts:
            self.assertTrue(0.035 - 1e-9 <= r <= 0.060 + 1e-9, (r, z))
            self.assertTrue(0.118 - 1e-9 <= z <= 0.165 + 1e-9, (r, z))
        self.assertAlmostEqual(max(z for _r, z in pts), 0.165 - 0.007 * (1 - math.sin(math.radians(60))))  # the roll
        self.assertAlmostEqual(min(z for _r, z in pts), 0.118)
        self.assertAlmostEqual(pts[0][0], 0.046)  # starts on the inner wall under the roll
        self.assertAlmostEqual(pts[3][0], 0.060)  # the roll ends on the outer wall
        outer = [z for r, z in pts if abs(r - 0.060) < 1e-9]
        self.assertEqual(len(outer), 2)  # the outer wall is straight (one radius) down to its round
        self.assertAlmostEqual(pts[-2][0], 0.035 + 0.004 - 0.004 * math.cos(math.radians(45)))
        self.assertAlmostEqual(pts[-1][0], 0.035)  # the narrowed opening

    def test_profile_refuses_crossed_walls_and_a_flat_cuff(self):
        with self.assertRaises(ValueError):
            H.cuff_profile(0.05, 0.055, 0.03, 0.165, 0.12)
        with self.assertRaises(ValueError):
            H.cuff_profile(0.06, 0.04, 0.03, 0.165, 0.155)

    def test_profile_soft_roll(self):
        """art #199 r12 W: the outer wall's bulge and crease: two more points, the ends kept."""
        flat = H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118)
        got = H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118, folds=(0.002, 0.001))
        self.assertEqual(len(got), 12)
        self.assertEqual(got[:4], flat[:4])
        self.assertEqual(got[6:], flat[4:])
        self.assertAlmostEqual(got[4][0], 0.062)  # the bulge out, a third of the way down
        self.assertAlmostEqual(got[5][0], 0.059)  # the crease in, two thirds down
        self.assertTrue(got[3][1] > got[4][1] > got[5][1] > got[6][1])
        self.assertEqual(H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118, folds=(0.0, 0.0)), flat)

    def test_two_rolls(self):
        """art #199 r12 Z: folds (bulge, crease, bulge2): 13 points, out, in, out down the outer wall."""
        got = H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118, folds=(0.003, 0.0025, 0.002))
        self.assertEqual(len(got), 13)
        r = [p[0] for p in got[4:7]]
        self.assertAlmostEqual(r[0], 0.063)
        self.assertAlmostEqual(r[1], 0.0575)
        self.assertAlmostEqual(r[2], 0.062)
        z = [p[1] for p in got[3:8]]
        self.assertEqual(z, sorted(z, reverse=True))  # going down
        self.assertEqual(len(H.cuff_profile(0.060, 0.046, 0.035, 0.165, 0.118, folds=(0.003, 0.0025, 0.0))), 13)

    def test_fold_wave_floor(self):
        import math as m_
        ws = [H.fold_wave(2 * m_.pi * k / 96, 1.0, 0.2) for k in range(96)]
        self.assertGreaterEqual(min(ws), 0.2 - 1e-9)
        self.assertLessEqual(max(ws), 1.0 + 1e-9)
        self.assertLess(min(ws), 0.3)
        self.assertAlmostEqual(H.fold_wave(1.1), H.fold_wave(1.1, 1.0, 0.45))  # the old default

    def test_fold_wave_bounds_and_mirror(self):
        import math as m_
        ws = [H.fold_wave(2 * m_.pi * k / 48) for k in range(48)]
        self.assertTrue(all(0.45 - 1e-9 <= w <= 1.0 + 1e-9 for w in ws))
        self.assertGreater(max(ws) - min(ws), 0.2)  # it varies round the leg
        self.assertAlmostEqual(H.fold_wave(0.7, -1.0), H.fold_wave(-0.7, 1.0))  # the right leg mirrors the left

    def test_circ_smooth_wraps_and_keeps_a_constant(self):
        self.assertEqual(H.circ_smooth([0.05] * 6), [0.05] * 6)
        got = H.circ_smooth([1.0, 0.0, 0.0, 0.0], 1)
        self.assertEqual(got, [0.5, 0.25, 0.0, 0.25])  # the spike spreads to both sides across the loop's seam


class PlainDenim(unittest.TestCase):
    """E1h: the plain denim patch's mirrored repeat, cylinder coordinates and boxes."""

    def test_mirror_tile_turns_every_other_copy(self):
        got = [H.mirror_tile(i, 3) for i in range(8)]
        self.assertEqual(got, [(0, False), (1, False), (2, False), (2, True), (1, True), (0, True),
                               (0, False), (1, False)])

    def test_mirror_tile_neighbours_differ_by_at_most_one_texel(self):
        idx = [H.mirror_tile(i, 5)[0] for i in range(30)]
        self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(idx, idx[1:])))

    def test_cyl_coords_arc_from_the_reference_and_height(self):
        s, t = H.cyl_coords(0.2, 0.015, 0.9, 0.015, 0.0, 0.2)  # the left side, a quarter turn from the front
        self.assertAlmostEqual(s, 0.2 * math.pi / 2)
        self.assertAlmostEqual(t, 0.9)
        s0, _ = H.cyl_coords(0.0, -0.185, 0.9, 0.015, 0.0, 0.2)
        self.assertAlmostEqual(s0, 0.0)

    def test_cyl_coords_wrap_round_the_back(self):
        a_ref = math.pi * 0.95
        s1, _ = H.cyl_coords(0.01, 0.2, 1.0, 0.0, a_ref, 0.1)
        s2, _ = H.cyl_coords(-0.01, 0.2, 1.0, 0.0, a_ref, 0.1)
        self.assertLess(abs(s1 - s2), 0.03)  # both sides of the back centre stay together

    def test_in_box_mirrored_in_x(self):
        box = (0.1, 0.2, -0.1, 0.1, 0.8, 1.0)
        self.assertTrue(H.in_box(0.15, 0.0, 0.9, box))
        self.assertTrue(H.in_box(-0.15, 0.0, 0.9, box))
        self.assertFalse(H.in_box(0.05, 0.0, 0.9, box))
        self.assertFalse(H.in_box(0.15, 0.0, 1.1, box))


class FlatBib(unittest.TestCase):  # E1i: her bib a flat, stiff panel over the chest
    def test_chain_row_by_height(self):
        knots = [(1.10, "UpperChest"), (0.95, "Hips"), (1.00, "Spine"), (1.05, "Chest")]
        self.assertEqual(H.chain_row(0.90, knots), {"Hips": 1.0})
        self.assertEqual(H.chain_row(1.20, knots), {"UpperChest": 1.0})
        mid = H.chain_row(1.075, knots)
        self.assertAlmostEqual(mid["Chest"], 0.5)
        self.assertAlmostEqual(mid["UpperChest"], 0.5)
        for z in (0.93, 0.97, 1.0, 1.02, 1.06, 1.09, 1.15):
            self.assertAlmostEqual(sum(H.chain_row(z, knots).values()), 1.0)
            self.assertLessEqual(len(H.chain_row(z, knots)), 2)
        # monotone: the upper bone's share only grows with height between two knots
        ups = [H.chain_row(1.05 + 0.005 * k, knots).get("UpperChest", 0.0) for k in range(11)]
        self.assertEqual(ups, sorted(ups))
        self.assertEqual(H.chain_row(1.0, []), {})

    def test_hull_bridges_the_dip_under_the_bust(self):
        # (z, y), front at smaller y: waist, belly, under the bust (behind), the bust's apex, the upper chest, the top
        prof = [(0.95, -0.10), (1.00, -0.11), (1.04, -0.09), (1.08, -0.14), (1.10, -0.12), (1.11, -0.11)]
        hull = H.front_hull(prof)
        self.assertEqual(hull[0], (0.95, -0.10))
        self.assertIn((1.08, -0.14), hull)
        self.assertNotIn((1.04, -0.09), hull)
        self.assertNotIn((1.00, -0.11), hull)  # in front of the waist, but behind the taut line to the apex
        for z, y in prof:
            self.assertLessEqual(H.hull_at(hull, z), y + 1e-12)

    def test_hull_of_a_straight_or_concave_profile_keeps_its_points(self):
        line = [(0.0, 0.0), (0.5, -0.05), (1.0, -0.1)]
        self.assertEqual(H.front_hull(line), [(0.0, 0.0), (1.0, -0.1)])
        bulge = [(0.0, 0.0), (0.5, -0.2), (1.0, 0.0)]
        self.assertEqual(H.front_hull(bulge), bulge)

    def test_hull_same_height_keeps_the_front_point(self):
        self.assertEqual(H.front_hull([(0.0, -0.1), (0.0, -0.2), (1.0, 0.0)]), [(0.0, -0.2), (1.0, 0.0)])

    def test_hull_at_interpolates_and_clamps(self):
        hull = [(0.0, 0.0), (1.0, -0.1), (2.0, 0.1)]
        self.assertAlmostEqual(H.hull_at(hull, 0.5), -0.05)
        self.assertAlmostEqual(H.hull_at(hull, 1.5), 0.0)
        self.assertEqual(H.hull_at(hull, -1.0), 0.0)
        self.assertEqual(H.hull_at(hull, 3.0), 0.1)

    def test_ease(self):
        self.assertEqual(H.ease(0.9, 1.0, 0.05), 0.0)
        self.assertEqual(H.ease(1.06, 1.0, 0.05), 1.0)
        self.assertAlmostEqual(H.ease(1.025, 1.0, 0.05), 0.5)
        self.assertEqual(H.ease(1.01, 1.0, 0.0), 1.0)


class PanelFit(unittest.TestCase):  # M2d: the flat back panel's depth
    def test_keeps_the_round_and_drops_a_narrow_fold(self):
        pts = []
        for i in range(-10, 11):
            dx = i * 0.005
            for dz in (-0.01, 0.0, 0.01):
                y = 0.12 - 2.0 * dx * dx + 0.1 * dz
                if abs(dx) < 0.006:
                    y += 0.004  # the fold
                pts.append((dx, dz, y))
        self.assertAlmostEqual(H.panel_fit(pts), 0.12, delta=0.004 / 3)  # two thirds of the fold gone at its middle

    def test_exact_on_a_quadratic(self):
        pts = [(dx * 0.01, dz * 0.01, 0.1 + 0.2 * dx * 0.01 - 3.0 * (dx * 0.01) ** 2 + 0.5 * dz * 0.01)
               for dx in range(-3, 4) for dz in (-1, 0, 1)]
        self.assertAlmostEqual(H.panel_fit(pts), 0.1, places=9)

    def test_mean_when_degenerate(self):
        self.assertAlmostEqual(H.panel_fit([(0.0, 0.0, 0.1), (0.0, 0.0, 0.2)]), 0.15)
        self.assertAlmostEqual(H.panel_fit([(0.0, 0.0, 0.1)] * 8), 0.1)
        with self.assertRaises(ValueError):
            H.panel_fit([])



class JoinRows(unittest.TestCase):
    def test_the_back_run_glued_and_eased_out_in_front(self):
        hits = [None, 0.004, None, None, -0.008, -0.01]
        along = [0.0, 0.01, 0.02, 0.03, 0.04, 0.05]
        out = H.join_rows(hits, along, 0.02)
        self.assertEqual(out[4], (1.0, 4))
        self.assertEqual(out[5], (1.0, 5))
        self.assertEqual(out[3][1], 4)
        self.assertAlmostEqual(out[3][0], 0.5)
        self.assertEqual(out[2], (0.0, None))  # 2 cm in front: eased out
        self.assertEqual(out[1], (0.0, None))  # a stray hit up the strap is not glued

    def test_no_panel_under_the_end(self):
        self.assertEqual(H.join_rows([0.01, None], [0.0, 0.01], 0.03), [(0.0, None), (0.0, None)])


class BackBib(unittest.TestCase):  # M2f: her back bib's grid
    def test_outline(self):
        g = H.back_bib_grid(0.92, 1.15, 1.10, 0.075, 0.10, 0.06, 0.012, cols=6, rows=4)
        nc, nr, pts = g["cols"], g["rows"], g["points"]
        self.assertEqual((nc, nr), (9, 6))
        self.assertEqual(len(g["faces"]), (nc - 1) * (nr - 1))
        # the bottom corners at hw_b, the top corners at hw_t and z_c, the V's tip at x 0, z_v
        self.assertAlmostEqual(pts[0][0], -0.075)
        self.assertAlmostEqual(pts[0][1], 0.92)
        self.assertAlmostEqual(pts[(nr - 1) * nc + nc - 1][0], 0.10)
        self.assertAlmostEqual(pts[(nr - 1) * nc + nc - 1][1], 1.15)
        tip = pts[(nr - 1) * nc + nc // 2]
        self.assertAlmostEqual(tip[0], 0.0)
        self.assertAlmostEqual(tip[1], 1.10)
        # the border's inner line one border in from the side, one border under the top
        self.assertAlmostEqual(pts[1][0], -0.075 + 0.012)
        self.assertAlmostEqual(pts[(nr - 2) * nc + nc // 2][1], 1.10 - 0.012)
        # the lip: the sides and the top edge only
        self.assertTrue(g["edge"][0] and g["edge"][(nr - 1) * nc + 3] and not g["edge"][nc + 3])
        # every row rises; mirrored across
        for r in range(nr - 1):
            for c in range(nc):
                self.assertLess(pts[r * nc + c][1], pts[(r + 1) * nc + c][1])
        for k in range(nc):
            self.assertAlmostEqual(pts[k][0], -pts[nc - 1 - k][0])

    def test_border_uv(self):
        g = H.back_bib_grid(0.92, 1.15, 1.10, 0.075, 0.10, 0.06, 0.012, cols=6, rows=4)
        kinds = g["kind"]
        self.assertEqual(kinds.count("side"), 2 * (g["rows"] - 1))
        self.assertEqual(kinds.count("top"), g["cols"] - 3)
        for k, uv in zip(kinds, g["border_uv"]):
            if k == "inner":
                self.assertIsNone(uv)
            else:
                self.assertEqual(sorted({round(a, 4) for a, _ in uv}), [0.0, 0.012])

    def test_bad(self):
        with self.assertRaises(ValueError):
            H.back_bib_grid(0.92, 1.15, 1.10, 0.075, 0.10, 0.06, 0.012, cols=5)
        with self.assertRaises(ValueError):
            H.back_bib_grid(0.92, 1.05, 1.10, 0.075, 0.10, 0.06, 0.012)



class CrossBack(unittest.TestCase):  # art #199: the back bib's peak under the crossing straps
    def grid(self, **kw):
        return H.back_bib_grid(0.95, 1.136, 1.262, 0.115, 0.1125, 0.1125, 0.012, cols=6, rows=4,
                               border_top=0.04, **kw)

    def test_outline_is_a_peak(self):
        g = self.grid()
        nc, nr, pts = g["cols"], g["rows"], g["points"]
        top = pts[(nr - 1) * nc:]
        mid = top[nc // 2]
        self.assertAlmostEqual(mid[0], 0.0, places=9)
        self.assertAlmostEqual(mid[1], 1.262, places=9)
        self.assertAlmostEqual(top[0][1], 1.136, places=9)  # the corners
        zs = [z for _x, z in top[: nc // 2 + 1]]
        self.assertEqual(zs, sorted(zs))  # rising to the peak

    def test_top_border_is_its_width_across_the_slope(self):
        g = self.grid()
        nc, nr, pts = g["cols"], g["rows"], g["points"]
        slope = math.hypot(0.1125, 0.126) / 0.1125
        c = nc // 2
        self.assertAlmostEqual(pts[(nr - 1) * nc + c][1] - pts[(nr - 2) * nc + c][1], 0.04 * slope, places=9)
        tops = [u for u, k in zip(g["border_uv"], g["kind"]) if k == "top"]
        self.assertEqual(sorted({a for q in tops for a, _s in q}), [0.0, 0.04])
        # along is the length along the slope: the peak's two sides meet at 0, the corner's |along| is the edge's
        alongs = [s for q in tops for _a, s in q]
        self.assertLessEqual(max(abs(s) for s in alongs), 0.1125 * slope + 1e-9)

    def test_refuses_a_peak_under_the_corners(self):
        with self.assertRaises(ValueError):
            H.back_bib_grid(0.95, 1.136, 1.10, 0.115, 0.1125, 0.1125, 0.012, border_top=0.04)

    def test_the_v_is_unchanged_without_border_top(self):
        a = H.back_bib_grid(0.92, 1.15, 1.10, 0.075, 0.10, 0.06, 0.012, cols=6, rows=4)
        b = H.back_bib_grid(0.92, 1.15, 1.10, 0.075, 0.10, 0.06, 0.012, cols=6, rows=4, border_top=0.0)
        self.assertEqual(a, b)


class Widen(unittest.TestCase):  # art #199: the bib and legs to the spec's widths
    def test_factor_is_piecewise_linear_and_held(self):
        ks = [(0.17, 1.27), (0.53, 1.14), (0.78, 1.0)]
        self.assertAlmostEqual(H.widen_factor(0.0, ks), 1.27)
        self.assertAlmostEqual(H.widen_factor(0.9, ks), 1.0)
        self.assertAlmostEqual(H.widen_factor(0.35, ks), 1.205)
        self.assertAlmostEqual(H.widen_factor(0.53, list(reversed(ks))), 1.14)
        self.assertEqual(H.widen_factor(0.5, []), 1.0)

    def test_point_moves_out_from_the_axis(self):
        self.assertEqual(H.widen_point((0.2, 0.1), (0.1, 0.0), 1.5), (0.25, 0.15000000000000002))
        self.assertEqual(H.widen_point((0.1, 0.0), (0.1, 0.0), 2.0), (0.1, 0.0))


class FillRowMisses(unittest.TestCase):  # art #199: the back bib's rays past a narrow waist
    def test_a_miss_takes_its_rows_nearest_hit(self):
        ys = [None, 0.08, 0.07, 0.09, None, None, None, None, None, None]
        self.assertEqual(H.fill_row_misses(ys, 5, 0.2), [0.08, 0.08, 0.07, 0.09, 0.09] + [0.2] * 5)


class SeamUnwrap(unittest.TestCase):  # M2l: a cuff laid on its leg's own axis
    def test_a_face_off_the_seam_kept(self):
        self.assertEqual(H.seam_unwrap([-0.01, 0.0, 0.01], 0.06), [-0.01, 0.0, 0.01])

    def test_a_face_across_the_seam_one_side(self):
        r = 0.06
        half = math.pi * r
        out = H.seam_unwrap([half - 0.005, -half + 0.004, half - 0.002], r)
        self.assertLess(max(out) - min(out), 0.01)
        self.assertAlmostEqual(out[1], half + 0.004)

    def test_leg_axis_coords(self):  # a leg at x 0.12: its outer side 1/4 turn from the inner seam's opposite
        r, cx = 0.06, 0.12
        s, z = H.cyl_coords(cx + r - cx, 0.08, 0.15, 0.08, math.pi / 2, r)
        self.assertAlmostEqual(s, 0.0)
        s, _z = H.cyl_coords(cx - cx, 0.08 - r, 0.15, 0.08, math.pi / 2, r)
        self.assertAlmostEqual(s, -math.pi * r / 2)


class ElbowFill(unittest.TestCase):
    """art #199 r12 Y: the sleeve's hollow at the elbow filled toward the profile's upper hull."""

    def test_hull_bridges_the_hollow(self):
        pts = [(0.0, 0.05), (0.1, 0.04), (0.2, 0.06), (0.1, 0.035)]
        self.assertEqual(H.upper_hull(pts), [(0.0, 0.05), (0.2, 0.06)])
        self.assertAlmostEqual(H.hull_at(H.upper_hull(pts), 0.1), 0.055)

    def test_hull_keeps_a_bulge(self):
        pts = [(0.0, 0.04), (0.1, 0.06), (0.2, 0.04)]
        self.assertEqual(H.upper_hull(pts), pts)
        self.assertAlmostEqual(H.hull_at(H.upper_hull(pts), 0.05), 0.05)

    def test_hull_at_ends_and_empty(self):
        hull = [(0.0, 0.05), (0.2, 0.06)]
        self.assertEqual(H.hull_at(hull, -1.0), 0.05)
        self.assertEqual(H.hull_at(hull, 1.0), 0.06)
        self.assertEqual(H.hull_at([], 0.1), 0.0)

    def test_zone_weight(self):
        self.assertEqual(H.zone_weight(0.05, 0.08, 0.04), 1.0)
        self.assertAlmostEqual(H.zone_weight(-0.10, 0.08, 0.04), 0.5)
        self.assertEqual(H.zone_weight(0.2, 0.08, 0.04), 0.0)
        self.assertEqual(H.zone_weight(0.09, 0.08, 0.0), 0.0)

    def test_fill_step_outward_capped(self):
        self.assertAlmostEqual(H.fill_step(0.040, 0.050, 0.5, 0.008, 1.0), 0.005)
        self.assertAlmostEqual(H.fill_step(0.030, 0.060, 0.5, 0.008, 1.0), 0.008)
        self.assertAlmostEqual(H.fill_step(0.030, 0.060, 0.5, 0.008, 0.5), 0.004)
        self.assertEqual(H.fill_step(0.060, 0.050, 0.5, 0.008, 1.0), 0.0)

    def test_tab_half_rounds_the_end(self):
        self.assertAlmostEqual(H.tab_half(0.0, 0.02, 0.012), 0.008)
        self.assertAlmostEqual(H.tab_half(0.012, 0.02, 0.012), 0.02)
        self.assertAlmostEqual(H.tab_half(0.006, 0.02, 0.012), 0.008 + (0.012 ** 2 - 0.006 ** 2) ** 0.5)
        self.assertEqual(H.tab_half(0.0, 0.02, 0.0), 0.02)
        self.assertAlmostEqual(H.tab_half(0.0, 0.02, 0.05), 0.0)  # clamped to a half round end


if __name__ == "__main__":
    unittest.main()


class SlotNames(unittest.TestCase):
    """art #199: the dressed build's material slots (top, trousers, shoes, hardware)."""
    SLOTS = {"garment": "trousers", "top": "top", "shoes": "shoes", "hardware": "hardware"}

    def test_each_piece_its_slot_and_the_metal_hardware(self):
        got = H.slot_names({"garment": ["Material_0", "buckle_bronze"], "top": ["top_cotton"],
                            "shoes": ["sneaker_canvas"]}, self.SLOTS)
        self.assertEqual(got, {"Material_0": "trousers", "buckle_bronze": "hardware", "top_cotton": "top",
                               "sneaker_canvas": "shoes"})

    def test_refuses_a_piece_with_two_cloth_materials(self):
        with self.assertRaises(ValueError):
            H.slot_names({"garment": ["a", "b"]}, self.SLOTS)

    def test_refuses_a_piece_without_a_slot(self):
        with self.assertRaises(ValueError):
            H.slot_names({"belt": ["a"]}, self.SLOTS)

    def test_refuses_two_materials_to_one_slot(self):
        with self.assertRaises(ValueError):
            H.slot_names({"garment": ["a"], "top": ["b"]}, {"garment": "x", "top": "x"})

    def test_metal_without_a_hardware_slot_refused(self):
        with self.assertRaises(ValueError):
            H.slot_names({"garment": ["a", "buckle_steel"]}, {"garment": "trousers"})

    def test_two_metals_merge_into_hardware(self):
        got = H.slot_names({"garment": ["d", "buckle_bronze", "buckle_bronze.001"]}, self.SLOTS)
        self.assertEqual(set(got.values()), {"trousers", "hardware"})


class BuiltBibs(unittest.TestCase):
    """art #199 r3: the front bib, the diamond patch's seam, the straps' crossing."""

    def test_panel_depth_is_outward_both_sides(self):
        self.assertAlmostEqual(H.panel_depth(1, 0.12), 0.12)
        self.assertAlmostEqual(H.panel_depth(-1, -0.12), 0.12)

    def test_v_seam_meets_the_legs_inner_edge(self):
        # bottom 1.156, corner (0.055, 1.199): k = 0.782; legs' inner edge from 1.1825 down at 0.889 per m
        x = H.v_seam_end(1.156, 1.199, 0.055, 1.1825, 0.889)
        self.assertAlmostEqual(1.156 + 0.043 / 0.055 * x, 1.1825 - 0.889 * x, places=6)
        self.assertLess(x, 0.055)

    def test_v_seam_stops_at_its_corner(self):
        self.assertAlmostEqual(H.v_seam_end(1.10, 1.12, 0.05, 1.30, 0.1), 0.05)

    def test_v_seam_under_the_legs_is_empty(self):
        self.assertEqual(H.v_seam_end(1.20, 1.25, 0.05, 1.18, 0.9), 0.0)

    def test_v_seam_refuses_a_flat_diamond(self):
        with self.assertRaises(ValueError):
            H.v_seam_end(1.2, 1.2, 0.05, 1.3, 0.9)

    def test_cross_weight(self):
        self.assertEqual(H.cross_weight(0.01, 0.03, 0.04), 1.0)
        self.assertEqual(H.cross_weight(-0.08, 0.03, 0.04), 0.0)
        self.assertAlmostEqual(H.cross_weight(0.05, 0.03, 0.04), 0.5)
        self.assertEqual(H.cross_weight(0.05, 0.03, 0.0), 0.0)

    def test_strip_grid_quads_and_stitch_uv(self):
        g = H.strip_grid([(-0.02, 1.18), (0.0, 1.16), (0.02, 1.18)], 0.01)
        self.assertEqual(len(g["points"]), 9)
        self.assertEqual(len(g["faces"]), 4)
        self.assertAlmostEqual(g["border_uv"][0][0], 1e-4)
        self.assertAlmostEqual(g["border_uv"][2][0], 0.01)
        self.assertAlmostEqual(g["border_uv"][-1][1], 2 * math.hypot(0.02, 0.02))
        # at the V's bottom point the strip's across runs vertically, centred on the path
        mid = g["points"][3:6]
        self.assertAlmostEqual(mid[1][0], 0.0)
        self.assertAlmostEqual(mid[0][1] + mid[2][1], 2 * 1.16)
        # r12 A5: mitred: the tip's side points lie on both arms' side lines (half a width off each), so the inner
        # line does not cross itself at the tip (the dark notch under the back patch's V)
        self.assertAlmostEqual(mid[2][1] - 1.16, 0.005 * math.sqrt(2))
        for (px, pz) in (g["points"][2], mid[2], g["points"][8]):
            self.assertAlmostEqual(abs(pz - 1.16 - abs(px)) / math.sqrt(2), 0.005)

    def test_v_seam_path_along_the_patch_edges(self):
        path = H.v_seam_path(1.156, 1.199, 0.055, 0.03, 0.006)
        self.assertEqual(len(path), 13)
        self.assertEqual(path[6], (0.0, 1.156))
        self.assertAlmostEqual(path[0][0], -0.03)
        self.assertAlmostEqual(path[-1][1], 1.156 + 0.043 / 0.055 * 0.03)

    def test_v_seam_path_none_when_its_arms_are_short(self):
        # r12a6: arms of 6.8 mm under a 6 mm strip folded into a dark mark at the tip
        self.assertEqual(H.v_seam_path(1.156, 1.199, 0.055, 0.0068, 0.006), [])
        self.assertTrue(H.v_seam_path(1.156, 1.199, 0.055, 0.0121, 0.006))

    def test_strip_grid_straight_path_is_unchanged(self):
        g = H.strip_grid([(0.0, 1.0), (0.01, 1.0), (0.02, 1.0)], 0.01)
        self.assertEqual([round(z, 6) for _x, z in g["points"][3:6]], [0.995, 1.0, 1.005])

    def test_strip_grid_tip_quads_do_not_fold(self):
        # the back patch's V as the M8 builds it: 6.8 mm arms under a 10 mm strip; unclamped, the left arm's inner
        # side line ran past the centre (x +1.9 mm) and the tip's quads folded over (the dark notch)
        k, xe = 0.78, 0.0068
        g = H.strip_grid([(x, 1.156 + k * abs(x)) for x in (-xe + xe * i / 6 for i in range(13))], 0.010)
        P = g["points"]
        for j in range(6):  # the left arm's points stay left of the centre, the right arm's right of it
            for k_ in range(3):
                self.assertLessEqual(P[j * 3 + k_][0], 1e-12)
                self.assertGreaterEqual(P[(12 - j) * 3 + k_][0], -1e-12)
        for q in g["faces"]:
            p = [P[j] for j in q]
            cr = [(p[(i + 1) % 4][0] - p[i][0]) * (p[(i + 2) % 4][1] - p[(i + 1) % 4][1])
                  - (p[(i + 1) % 4][1] - p[i][1]) * (p[(i + 2) % 4][0] - p[(i + 1) % 4][0]) for i in range(4)]
            self.assertTrue(all(c > -1e-12 for c in cr) or all(c < 1e-12 for c in cr), (q, cr))

    def test_strip_grid_refuses_a_point(self):
        with self.assertRaises(ValueError):
            H.strip_grid([(0.0, 1.0)], 0.01)

    def test_front_bib_outline_is_a_flat_topped_trapezoid(self):
        g = H.back_bib_grid(1.045, 1.241, 1.241, 0.1075, 0.12, 0.12, 0.012)
        top = [p for p, e in zip(g["points"], g["edge"]) if abs(p[1] - 1.241) < 1e-9]
        self.assertEqual(len(top), g["cols"])
        self.assertAlmostEqual(max(abs(p[0]) for p in top), 0.12)
        bottom = g["points"][:g["cols"]]
        self.assertAlmostEqual(max(abs(p[0]) for p in bottom), 0.1075)


class BodyTop(unittest.TestCase):
    """art #199 r11: the body-top's offset directions, relax, cover rule and lip."""

    def test_smooth_dirs_closes_a_crease(self):
        a, b = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
        out = H.smooth_dirs([a, b], [[1], [0]], 3)
        self.assertGreater(sum(x * y for x, y in zip(out[0], out[1])), 0.99)
        for d in out:
            self.assertAlmostEqual(math.sqrt(sum(x * x for x in d)), 1.0)

    def test_smooth_dirs_keeps_a_lone_vertex(self):
        self.assertEqual(H.smooth_dirs([(0.0, 0.0, 1.0)], [[]], 4), [(0.0, 0.0, 1.0)])

    def test_relax_moves_the_free_point_only(self):
        pts = [(0.0, 0.0, 0.0), (1.0, 1.0, 0.0), (2.0, 0.0, 0.0)]
        out = H.relax_points(pts, [[1], [0, 2], [1]], {0, 2}, 1, 0.5)
        self.assertEqual(out[0], pts[0])
        self.assertEqual(out[2], pts[2])
        self.assertAlmostEqual(out[1][1], 0.5)

    def test_under_top(self):
        self.assertTrue(H.under_top(0.0, 0.03, 1e-4, 0.02))
        self.assertFalse(H.under_top(0.0, 0.01, 1e-4, 0.02))   # near an opening: the skin stays
        self.assertFalse(H.under_top(0.002, 0.05, 1e-4, 0.02))  # not of the top's region

    def test_lip_depth(self):
        self.assertAlmostEqual(H.lip_depth(0.006, 0.0012), 0.0048)
        self.assertEqual(H.lip_depth(0.001, 0.0012), 0.0)


class StrapFlare(unittest.TestCase):
    def test_widens_linearly_past_t0(self):
        # r12 G: 4 cm up to t0, then linearly to the back end's 7.5 cm; off without a flare
        t_end = math.radians(100)
        self.assertEqual(H.strap_flare_half(math.radians(20), t_end, 0.02, (40, 0.075)), 0.02)
        self.assertAlmostEqual(H.strap_flare_half(math.radians(70), t_end, 0.02, (40, 0.075)), 0.02 + 0.0175 / 2)
        self.assertAlmostEqual(H.strap_flare_half(t_end, t_end, 0.02, (40, 0.075)), 0.0375)
        self.assertEqual(H.strap_flare_half(t_end, t_end, 0.02, None), 0.02)
        self.assertEqual(H.strap_flare_half(t_end, math.radians(30), 0.02, (40, 0.075)), 0.02)


class StrapCut(unittest.TestCase):
    def test_peak_line(self):
        # r12 H: the back panel's peaked top: z_v at the centre, z_c from x_v out
        self.assertAlmostEqual(H.peak_line_z(0.0, 1.20, 1.243, 0.082), 1.243)
        self.assertAlmostEqual(H.peak_line_z(-0.041, 1.20, 1.243, 0.082), 1.2215)
        self.assertAlmostEqual(H.peak_line_z(0.1, 1.20, 1.243, 0.082), 1.20)

    def test_columns_cut_along_a_slanted_line(self):
        # two columns running straight down z from 1.0 to 0.0 in 5 rows at x 0 and 1; the line z = 0.5 - 0.25 x:
        # column 0 ends at z 0.5, column 1 at 0.25, each re-spread evenly from row 1
        rows, cols = 5, 2
        grid = [(float(c), 0.0, 1.0 - 0.25 * r) for r in range(rows) for c in range(cols)]
        uvs = [(float(c), 1.0 - 0.25 * r) for r in range(rows) for c in range(cols)]
        g, u, n = H.cut_columns(grid, uvs, rows, cols, lambda p: (0.5 - 0.25 * p[0]) - p[2], 1)
        self.assertEqual(n, 2)
        self.assertEqual(g[0], grid[0])   # the rows before `first` stay
        self.assertEqual(g[2], grid[2])   # row `first` stays
        self.assertAlmostEqual(g[8][2], 0.5)
        self.assertAlmostEqual(g[9][2], 0.25)
        self.assertAlmostEqual(g[4][2], 0.75 - 0.25 / 3)   # evenly from 0.75 to 0.5
        self.assertAlmostEqual(u[9][1], 0.25)              # the UVs with them

    def test_a_column_that_never_crosses_stays(self):
        grid = [(0.0, 0.0, 1.0 - 0.1 * r) for r in range(4)]
        uvs = [(0.0, float(r)) for r in range(4)]
        g, u, n = H.cut_columns(grid, uvs, 4, 1, lambda p: -1.0, 0)
        self.assertEqual((g, u, n), (grid, uvs, 0))
