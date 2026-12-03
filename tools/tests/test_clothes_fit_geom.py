"""The clothes fit's pure maths (tools/blender/clothes_fit_geom.py; art #196 clothes step 2, C1)."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "blender"))
import clothes_fit_geom as F  # noqa: E402


def rot_z(a, t=(0.0, 0.0, 0.0)):
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0.0, t[0]], [s, c, 0.0, t[1]], [0.0, 0.0, 1.0, t[2]]]


class Swing(unittest.TestCase):
    def test_arm_down(self):
        axis, ang = F.swing((1, 0, 0), (1, 0, -1))
        self.assertAlmostEqual(ang, math.pi / 4)
        self.assertAlmostEqual(axis[1], 1.0)  # about +y: +x turns toward -z

    def test_parallel_and_opposite(self):
        self.assertEqual(F.swing((0, 0, 2), (0, 0, 1))[1], 0.0)
        with self.assertRaises(ValueError):
            F.swing((1, 0, 0), (-1, 0, 0))


class FitDistance(unittest.TestCase):
    def test_loose_comes_in_but_stays_loose(self):
        self.assertAlmostEqual(F.fit_distance(0.04, 0.01, 0.25, 0.005), 0.0175)

    def test_inside_goes_out(self):
        self.assertEqual(F.fit_distance(-0.02, 0.01, 0.25, 0.005), 0.005)
        self.assertEqual(F.fit_distance(0.007, 0.01, 0.25, 0.005), 0.007)

    def test_monotone(self):
        xs = [i / 1000 for i in range(-30, 80)]
        ys = [F.fit_distance(x, 0.01, 0.3, 0.004) for x in xs]
        self.assertEqual(ys, sorted(ys))

    def test_bad(self):
        with self.assertRaises(ValueError):
            F.fit_distance(0.0, 0.01, 1.5, 0.0)
        with self.assertRaises(ValueError):
            F.fit_distance(0.0, 0.01, 0.5, 0.02)


class Smooth(unittest.TestCase):
    def test_spike_spreads_and_mask(self):
        nb = [[1], [0, 2], [1]]
        out = F.smooth([[0.0], [3.0], [0.0]], nb, 1, 0.5)
        self.assertEqual([round(v[0], 6) for v in out], [1.5, 1.5, 1.5])
        held = F.smooth([[0.0], [3.0], [0.0]], nb, 5, 0.5, mask=[0.0, 1.0, 0.0])
        self.assertEqual(held[0], [0.0])

    def test_lonely_vertex_kept(self):
        self.assertEqual(F.smooth([[2.0, 1.0]], [[]], 3, 1.0), [[2.0, 1.0]])

    def test_bad_alpha(self):
        with self.assertRaises(ValueError):
            F.smooth([[0.0]], [[]], 1, 1.5)


class Weights(unittest.TestCase):
    def test_limit(self):
        row = F.limit({"a": 0.5, "b": 0.2, "c": 0.1, "d": 0.1, "e": 0.1, "f": 0.0})
        self.assertEqual(len(row), 4)
        self.assertAlmostEqual(sum(row.values()), 1.0)
        self.assertEqual(F.limit({"a": 0.0}), {})


class Skinning(unittest.TestCase):
    def test_invert(self):
        m = rot_z(0.7, (0.1, -0.2, 0.3))
        p = (0.3, 0.4, 0.5)
        q = F.apply(F.invert(m), F.apply(m, p))
        for a, b in zip(p, q):
            self.assertAlmostEqual(a, b)
        with self.assertRaises(ValueError):
            F.invert([[0.0] * 4 for _ in range(3)])

    def test_unskin_round_trip(self):
        mats = {"a": rot_z(0.3), "b": rot_z(-0.5, (0.0, 0.1, 0.0))}
        row = {"a": 0.25, "b": 0.75}
        rest = (0.2, -0.1, 0.4)
        posed = F.apply(F.blend(row, mats), rest)
        for x, y in zip(rest, F.unskin(posed, row, mats)):
            self.assertAlmostEqual(x, y)

    def test_no_weight_is_identity(self):
        self.assertEqual(F.unskin((1.0, 2.0, 3.0), {}, {}), (1.0, 2.0, 3.0))


class Covered(unittest.TestCase):
    def test_erode(self):
        faces = [[0, 1], [1, 2], [2, 3]]
        nbrs = [[1], [0, 2], [1]]
        cov = [True, True, True, True]
        self.assertEqual(F.covered_faces(faces, cov, nbrs, erode=0), [True, True, True])
        self.assertEqual(F.covered_faces(faces, cov, nbrs, erode=1), [True, True, True])
        cov[0] = False
        self.assertEqual(F.covered_faces(faces, cov, nbrs, erode=1), [False, False, True])

    def test_fill_pinholes(self):
        # a strip 0-1-2-3-4-5: vertex 2 uncovered between covered ones is a pinhole; 4 beside the uncovered 5 is
        # the cover's rim, not a hole
        nbrs = [[1], [0, 2], [1, 3], [2, 4], [3, 5], [4]]
        cov = [True, True, False, True, False, False]
        self.assertEqual(F.fill_pinholes(cov, [True] * 6, nbrs), [True, True, True, True, False, False])
        # outside the zone a pinhole stays; a vertex without neighbours stays
        self.assertEqual(F.fill_pinholes(cov, [True, True, False, True, True, True], nbrs), cov)
        self.assertEqual(F.fill_pinholes([False], [True], [[]]), [False])
        # two adjacent holes: neither has all neighbours covered, so both stay
        self.assertEqual(F.fill_pinholes([True, False, False, True], [True] * 4, [[1], [0, 2], [1, 3], [2]]),
                         [True, False, False, True])

    def test_frame_max(self):
        r = F.frame_max([(0, 0.0), (5, 0.002), (3, 0.004)])
        self.assertEqual((r["max_count"], r["max_depth_m"], r["worst_frame"]), (5, 0.004, 1))
        self.assertEqual(F.frame_max([])["frames"], 0)


class TieSide(unittest.TestCase):  # M2i: the side of a point whose nearest cloth point is on an edge
    def test_one_face_is_the_plain_side(self):
        self.assertEqual(F.tie_side((0, 0, 0.002), 0.002, [(0, 0, 1)]), 0.002)
        self.assertEqual(F.tie_side((0, 0, -0.002), 0.002, [(0, 0, 1)]), -0.002)

    def test_a_crease_gives_one_answer_whichever_face_is_picked(self):
        # a sharp ridge along y (a seam): faces tilted 60 degrees each way, normals 120 degrees apart; a point over
        # the edge, inside the normals' wedge (so the edge is its nearest point), but near face a's normal
        a, b = F.unit((-0.866, 0, 0.5)), F.unit((0.866, 0, 0.5))
        u = tuple(0.001 * (x + 0.2 * y) for x, y in zip(a, b))
        d = math.sqrt(sum(x * x for x in u))
        self.assertGreater(F.dot(u, a), 0)  # face a alone says outside, face b alone inside: the flip M2h saw
        self.assertLess(F.dot(u, b), 0)
        self.assertEqual(F.tie_side(u, d, [a, b]), d)
        self.assertEqual(F.tie_side(u, d, [b, a]), d)
        self.assertEqual(F.tie_side(tuple(-x for x in u), d, [b, a]), -d)

    def test_under_a_hem_lip_reads_inside(self):  # M2j: the proof's measure under a turn-up's lip
        # the leg's inner wall (normal +x, out) meets the lip's bottom (normal -z) at the edge x = 0.05, z = 0; skin
        # inside the leg and just under the lip: the lip's face alone reads it 5 mm outside (a poke), both read inside
        u = (-0.010, 0.0, -0.005)
        d = math.sqrt(sum(x * x for x in u))
        self.assertGreater(F.dot(u, (0, 0, -1)), 0)
        self.assertEqual(F.tie_side(u, d, [(1, 0, 0), (0, 0, -1)]), -d)
        self.assertEqual(F.tie_side(u, d, [(0, 0, -1), (1, 0, 0)]), -d)

    def test_pseudo_normal_weights(self):
        self.assertEqual(F.pseudo_normal([(1, 0, 0), (0, 1, 0)]), (1, 1, 0))
        self.assertEqual(F.pseudo_normal([(1, 0, 0), (0, 1, 0)], [2.0, 1.0]), (2, 1, 0))

    def test_level_and_empty(self):
        self.assertEqual(F.tie_side((1, 0, 0), 1.0, [(0, 0, 1)]), 0.0)
        with self.assertRaises(ValueError):
            F.tie_side((0, 0, 1), 1.0, [])


class Facing(unittest.TestCase):
    def test_inner_sleeve_takes_the_arm(self):
        # the torso's side faces +x (outward), nearer; the arm's inner side faces -x, like the sleeve's inner side
        cands = [(0.02, (1.0, 0.0, 0.0), 7), (0.03, (-1.0, 0.0, 0.0), 9)]
        self.assertEqual(F.pick_facing(cands, (-1.0, 0.0, 0.0)), 9)
        self.assertEqual(F.pick_facing(cands, (1.0, 0.0, 0.0)), 7)

    def test_none_and_bad(self):
        self.assertIsNone(F.pick_facing([(0.01, (0.0, 0.0, 1.0), 1)], (0.0, 0.0, -1.0)))
        # E1: a degenerate body face (zero normal) is skipped; a cloth vertex without a normal picks nothing
        self.assertEqual(F.pick_facing([(0.001, (0.0, 0.0, 0.0), 3), (0.02, (0.0, 0.0, 1.0), 4)], (0.0, 0.0, 1.0)), 4)
        self.assertIsNone(F.pick_facing([(0.01, (0.0, 0.0, 1.0), 1)], (0.0, 0.0, 0.0)))
        self.assertIsNone(F.pick_facing([], (0.0, 0.0, 1.0)))
        with self.assertRaises(ValueError):
            F.pick_facing([], (0.0, 0.0, 1.0), 2.0)


class Rigid(unittest.TestCase):
    def test_foot_and_toes_only(self):
        r = F.rigid({"LeftFoot": 0.3, "LeftToes": 0.1, "LeftLowerLeg": 0.6}, ("LeftFoot", "LeftToes"), "LeftFoot")
        self.assertAlmostEqual(r["LeftFoot"], 0.75)
        self.assertAlmostEqual(r["LeftToes"], 0.25)
        self.assertNotIn("LeftLowerLeg", r)

    def test_default_and_bad(self):
        self.assertEqual(F.rigid({"LeftLowerLeg": 1.0}, ("LeftFoot",), "LeftFoot"), {"LeftFoot": 1.0})
        with self.assertRaises(ValueError):
            F.rigid({}, ("LeftFoot",), "LeftToes")


class Hug(unittest.TestCase):
    def test_ramp(self):
        self.assertEqual(F.hug_weight(0.0), 0.0)
        self.assertEqual(F.hug_weight(-0.02), 0.0)
        self.assertEqual(F.hug_weight(0.02), 1.0)
        self.assertTrue(0.0 < F.hug_weight(0.006) < 1.0)
        self.assertLess(F.hug_weight(0.005), F.hug_weight(0.007))
        with self.assertRaises(ValueError):
            F.hug_weight(0.01, 0.01, 0.01)


class Shoe(unittest.TestCase):
    def test_top_skips_the_sole(self):
        # the sole's open edge at 0.01 m is no top; the opening's lowest point 0.11 m less the margin
        self.assertAlmostEqual(F.shoe_top([0.01, 0.12, 0.11, 0.13], 0.01), 0.10)
        self.assertIsNone(F.shoe_top([0.0, 0.02]))
        self.assertIsNone(F.shoe_top([]))
        with self.assertRaises(ValueError):
            F.shoe_top([0.1], -0.01)

    def test_in_shoe(self):
        self.assertTrue(F.in_shoe(1.0, 0.05, 0.10))
        self.assertFalse(F.in_shoe(1.0, 0.12, 0.10))   # the ankle above the top shows
        self.assertFalse(F.in_shoe(0.3, 0.05, 0.10))   # mostly shin
        self.assertFalse(F.in_shoe(1.0, 0.05, None))   # no shoe
        self.assertTrue(F.in_shoe(1.0, 0.12, 0.10, under=True))   # a toe under the toe box, above the top's low point
        self.assertFalse(F.in_shoe(0.3, 0.05, 0.10, under=True))
        self.assertTrue(F.in_shoe(1.0, 0.12, 0.10, toes_weight=0.9))  # a toe through the toe box's coarse faces
        self.assertFalse(F.in_shoe(1.0, 0.05, None, toes_weight=0.9))  # no shoe: the bare toes show
        self.assertTrue(F.in_shoe(1.0, 0.05, None, toes_weight=0.9, shoe=True))  # a shoe without a top found
        self.assertTrue(F.in_shoe(1.0, 0.12, 0.08, rim=0.126))   # by the heel: under the rim's high point
        self.assertFalse(F.in_shoe(1.0, 0.12, 0.08, rim=0.085))  # the ankle over the side's low rim shows
        self.assertFalse(F.in_shoe(0.3, 0.05, 0.10, rim=0.12))   # mostly shin

    def test_through_shoe(self):
        self.assertTrue(F.through_shoe(0.016, 0.03))    # the foot's side 16 mm through the shoe's side
        self.assertFalse(F.through_shoe(-0.004, 0.03))  # inside the shoe
        self.assertFalse(F.through_shoe(0.0005, 0.03))  # within the tolerance
        self.assertFalse(F.through_shoe(0.008, 0.005))  # by the rim: the ankle over the opening
        self.assertFalse(F.through_shoe(0.05, 0.03))    # far off the shoe: no foot of this shoe

    def test_zip_targets(self):  # r12 O: the back's V slit, its sides not mirrored
        a = [(0.0065, 0.105, 0.999), (0.0062, 0.099, 1.022)]
        b = [(0.0065, 0.105, 0.999), (0.0, 0.095, 1.010), (-0.002, 0.091, 1.020)]
        ta, tb = F.zip_targets(a, b)
        self.assertEqual(ta[0], (0.0065, 0.105, 0.999))   # the apex stays
        self.assertAlmostEqual(tb[1][0], 0.5 * (0.0 + (0.0065 + (0.0062 - 0.0065) * 11 / 23)))
        self.assertAlmostEqual(ta[1][0], 0.5 * (0.0062 - 0.002))  # over the other side's top: its end
        self.assertEqual([p[2] for p in tb], [q[2] for q in b])  # heights kept
        with self.assertRaises(ValueError):
            F.zip_targets([], b)

    def test_beside_shoe(self):
        self.assertTrue(F.beside_shoe(0.045, 0.06, 0.041, 0.07))    # r12 n2: the splayed forefoot 45 mm out
        self.assertTrue(F.beside_shoe(0.016, 0.03, 0.04, 0.07))     # what through_shoe cuts too
        self.assertFalse(F.beside_shoe(-0.004, 0.03, 0.04, 0.07))   # inside the shoe
        self.assertFalse(F.beside_shoe(0.0015, 0.03, 0.04, 0.07))   # within the tolerance
        self.assertFalse(F.beside_shoe(0.02, 0.005, 0.04, 0.07))    # by the rim: the ankle over the opening
        self.assertFalse(F.beside_shoe(0.02, 0.03, 0.068, 0.07))    # within margin under the rim: the collar's
        self.assertFalse(F.beside_shoe(0.02, 0.03, 0.09, 0.07))     # over the rim: the ankle shows

    def test_local_rim(self):
        self.assertAlmostEqual(F.local_rim([0.13, 0.125, 0.14], 0.004), 0.121)
        self.assertIsNone(F.local_rim([]))  # the toe box: no opening above
        with self.assertRaises(ValueError):
            F.local_rim([0.1], -0.001)

    def test_sure_faces_skip_the_erosion(self):
        faces = [[0, 1], [1, 2], [2, 3]]
        nbrs = [[1], [0, 2], [1]]
        cov = [False, True, True, True]
        self.assertEqual(F.covered_faces(faces, cov, nbrs, erode=1), [False, False, True])
        sure = [False, True, True, False]
        self.assertEqual(F.covered_faces(faces, cov, nbrs, erode=1, vert_sure=sure), [False, True, True])
        self.assertEqual(F.covered_faces(faces, [False] * 4, nbrs, erode=1, vert_sure=sure), [False, True, False])


class UnderCloth(unittest.TestCase):
    def test_hidden_for_certain(self):
        self.assertTrue(F.under_cloth(-0.005, 0.15, "UpperChest"))    # the upper back, 15 cm from the collar
        self.assertFalse(F.under_cloth(0.002, 0.15, "UpperChest"))    # outside the cloth at rest
        self.assertFalse(F.under_cloth(-0.005, 0.05, "Chest"))        # by an opening
        self.assertFalse(F.under_cloth(-0.005, 0.15, "RightHand"))    # leaves the cuff when the wrist bends
        self.assertFalse(F.under_cloth(-0.005, 0.15, "Neck"))         # the neck over the collar
        # the skin under a strap's base: 5 cm from the collar, cut on a Shoulder bone only with its own limit
        self.assertFalse(F.under_cloth(-0.005, 0.05, "LeftShoulder"))
        self.assertTrue(F.under_cloth(-0.005, 0.05, "LeftShoulder", away_shoulder=0.04))
        self.assertFalse(F.under_cloth(-0.005, 0.03, "RightShoulder", away_shoulder=0.04))
        self.assertFalse(F.under_cloth(-0.005, 0.05, "Chest", away_shoulder=0.04))

    def test_shoe_face(self):
        self.assertTrue(F.shoe_face([True, False, False], [True, True, True]))    # half through the shoe's side
        self.assertFalse(F.shoe_face([False, False, False], [True, True, True]))  # inside the shoe: kept
        self.assertFalse(F.shoe_face([True, False, False], [True, True, False]))  # reaches over the rim
        with self.assertRaises(ValueError):
            F.shoe_face([True], [True, True])


class ExposedSkin(unittest.TestCase):
    def test_the_neck_over_the_collar(self):
        self.assertTrue(F.exposed_skin(0.079, 1.337, 0.83, 1.126))   # the neck 79 mm over the collar's top roll
        self.assertTrue(F.exposed_skin(0.066, 1.256, 0.38, 1.100))   # in a jump, the collar lower
        self.assertFalse(F.exposed_skin(0.015, 1.337, 0.83, 1.126))  # shallow: a real crossing at the collar
        self.assertFalse(F.exposed_skin(0.022, 1.170, 0.05, 1.126))  # the upper back between the straps: sideways
        self.assertFalse(F.exposed_skin(0.030, 0.740, 0.60, 1.126))  # the crotch: below the chest
        with self.assertRaises(ValueError):
            F.exposed_skin(0.05, 1.39, 0.8, 1.13, deep=-0.01)


class RestPoke(unittest.TestCase):
    def test_counts_outside_away_from_openings(self):
        self.assertEqual(F.rest_poke([-5.0, 0.5, 2.0, 3.0], [False, False, False, True]), 1)
        self.assertEqual(F.rest_poke([], []), 0)
        with self.assertRaises(ValueError):
            F.rest_poke([1.0], [])


class LongEdges(unittest.TestCase):
    def test_split_only_the_long(self):
        self.assertEqual(F.long_edges([0.01, 0.05, 0.04, 0.081], 0.04), [1, 3])
        self.assertEqual(F.long_edges([], 0.04), [])
        with self.assertRaises(ValueError):
            F.long_edges([0.1], 0.0)


class FirstExit(unittest.TestCase):
    def test_the_first_leaving_face(self):
        self.assertEqual(F.first_exit([(0.02, 0.9)]), 0)               # out through the near side
        self.assertEqual(F.first_exit([(0.01, -0.5), (0.03, 0.7)]), 1)  # an entering face first (a fold), then out
        self.assertIsNone(F.first_exit([(0.01, -0.2)]))
        self.assertIsNone(F.first_exit([]))


class DeepExit(unittest.TestCase):
    def test_short_way_out_only(self):
        self.assertTrue(F.deep_exit(0.015, 0.025))    # the elbow: 15 mm to the back, 25 mm out the front
        self.assertTrue(F.deep_exit(0.005, 0.035))    # a forearm crossed at a slant
        self.assertFalse(F.deep_exit(0.002, 0.04))    # past twice the depth and the slack
        self.assertFalse(F.deep_exit(0.002, 0.08))    # a collar fold: across the whole neck
        self.assertFalse(F.deep_exit(0.04, 0.06))     # never past 5 cm


class BoundaryVerts(unittest.TestCase):
    def test_open_edges(self):
        self.assertEqual(F.boundary_verts([[0, 1, 2], [0, 2, 3]]), {0, 1, 2, 3})  # a quad of two triangles: its rim
        tet = [[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]]
        self.assertEqual(F.boundary_verts(tet), set())  # closed
        self.assertEqual(F.boundary_verts(tet[:3]), {0, 2, 3})  # the missing face's rim


class AnkleKept(unittest.TestCase):  # E1b: the collar's shards
    def test_open_skin_just_over_the_rim_is_kept(self):
        self.assertTrue(F.ankle_kept(0.10, 0.09, 0.02))
        self.assertTrue(F.ankle_kept(0.09, 0.09, 0.02))  # on the rim itself

    def test_under_the_rim_or_far_over_it_is_left_to_the_other_rules(self):
        self.assertFalse(F.ankle_kept(0.08, 0.09, 0.02))
        self.assertFalse(F.ankle_kept(0.14, 0.09, 0.02))

    def test_no_rim_near_or_off(self):
        self.assertFalse(F.ankle_kept(0.10, None, 0.02))
        self.assertFalse(F.ankle_kept(0.10, 0.09, 0.08))
        self.assertFalse(F.ankle_kept(0.10, 0.09, 0.02, keep=0.0))


class AnkleRide(unittest.TestCase):  # E1b: the skin under the collar rides with the shoe
    def test_under_the_rim_all_over_the_band_none(self):
        self.assertEqual(F.ankle_ride(0.08, 0.09), 1.0)
        self.assertEqual(F.ankle_ride(0.085, 0.09), 1.0)
        self.assertEqual(F.ankle_ride(0.115, 0.09), 0.0)
        self.assertAlmostEqual(F.ankle_ride(0.1, 0.09), 0.5)

    def test_no_band_refused(self):
        with self.assertRaises(ValueError):
            F.ankle_ride(0.1, 0.09, band=0.0)


class RimPlane(unittest.TestCase):  # E1c: the collar's clean cut
    def test_a_tilted_rim_gives_its_tilt_lowered_under_every_point(self):
        rim = [(math.cos(t), math.sin(t), 0.09 + 0.1 * math.sin(t) + (0.004 if i % 2 else 0.0))
               for i, t in enumerate(k * math.tau / 16 for k in range(16))]
        a, b, c = F.rim_plane(rim, below=0.012)
        self.assertAlmostEqual(a, 0.0, places=6)
        self.assertAlmostEqual(b, 0.1, places=6)
        gaps = [p[2] - F.plane_z((a, b, c), p[0], p[1]) for p in rim]
        self.assertAlmostEqual(min(gaps), 0.012, places=9)

    def test_too_few_points_refused(self):
        with self.assertRaises(ValueError):
            F.rim_plane([(0, 0, 0), (1, 0, 0)])


class CollarClamp(unittest.TestCase):  # E1d, E1e: the ankle shrunk inside the shoe's inner wall
    def test_under_the_rim_inside_the_outline(self):
        self.assertAlmostEqual(F.collar_clamp(0.06, 0.05, 0.07, 0.08), 0.047)

    def test_inside_stays(self):
        self.assertEqual(F.collar_clamp(0.04, 0.05, 0.07, 0.08), 0.04)

    def test_eases_out_over_the_band(self):
        self.assertAlmostEqual(F.collar_clamp(0.06, 0.05, 0.095, 0.08), 0.06)
        mid = F.collar_clamp(0.06, 0.05, 0.085, 0.08)
        self.assertTrue(0.047 < mid < 0.06)

    def test_band_positive(self):
        with self.assertRaises(ValueError):
            F.collar_clamp(0.06, 0.05, 0.07, 0.08, band=0.0)


class OutsideShell(unittest.TestCase):  # E1c: the collar's outer-shell probe
    def test_outside_only_with_no_hit_out(self):
        self.assertTrue(F.outside_shell(0))
        self.assertFalse(F.outside_shell(1))
        self.assertFalse(F.outside_shell(2))


class MixRows(unittest.TestCase):  # E1e: the ankle skin takes the shoe's weights
    def test_all_theirs_at_one(self):
        r = F.mix_rows({"LeftLowerLeg": 1.0}, {"LeftFoot": 1.0}, 1.0)
        self.assertEqual(r, {"LeftFoot": 1.0})

    def test_own_at_zero(self):
        r = F.mix_rows({"LeftLowerLeg": 0.7, "LeftFoot": 0.3}, {"LeftFoot": 1.0}, 0.0)
        self.assertAlmostEqual(r["LeftLowerLeg"], 0.7)
        self.assertAlmostEqual(r["LeftFoot"], 0.3)

    def test_blend_sums_to_one_and_limits(self):
        r = F.mix_rows({"a": 0.5, "b": 0.3, "c": 0.2}, {"d": 0.6, "e": 0.4}, 0.5)
        self.assertEqual(len(r), 4)
        self.assertAlmostEqual(sum(r.values()), 1.0)
        self.assertNotIn("c", r)

    def test_share_in_range(self):
        with self.assertRaises(ValueError):
            F.mix_rows({"a": 1.0}, {"b": 1.0}, 1.5)


class SeatWeight(unittest.TestCase):  # E1f: the seat re-laid on the body
    A = dict(z_lo=0.70, z_hi=0.94, y0=-0.02)

    def test_full_inside_the_zone(self):
        self.assertAlmostEqual(F.seat_weight(0.08, 0.84, 0.01, **self.A), 1.0)

    def test_none_in_front_above_below_or_bridging(self):
        self.assertEqual(F.seat_weight(-0.05, 0.84, 0.01, **self.A), 0.0)  # in front of the side seams
        self.assertEqual(F.seat_weight(0.08, 0.95, 0.01, **self.A), 0.0)  # the waistband
        self.assertEqual(F.seat_weight(0.08, 0.69, 0.01, **self.A), 0.0)  # under the seat
        self.assertEqual(F.seat_weight(0.08, 0.84, 0.10, **self.A), 0.0)  # the crotch's bridge

    def test_the_borders_ease_out_without_a_step(self):
        ws = [F.seat_weight(0.08, 0.94 - i * 0.001, 0.01, **self.A) for i in range(41)]
        self.assertTrue(all(b >= a for a, b in zip(ws, ws[1:])))
        self.assertLess(max(b - a for a, b in zip(ws, ws[1:])), 0.06)
        self.assertAlmostEqual(F.seat_weight(0.08, 0.925, 0.01, **self.A), 0.5)

    def test_y1_bounds_the_front_zone(self):  # E1g: the chameleon's front, y0 < y < y1
        a = dict(z_lo=0.70, z_hi=0.94, y0=-1.0, y1=-0.03)
        self.assertAlmostEqual(F.seat_weight(-0.10, 0.84, 0.01, **a), 1.0)
        self.assertEqual(F.seat_weight(0.0, 0.84, 0.01, **a), 0.0)
        self.assertAlmostEqual(F.seat_weight(-0.045, 0.84, 0.01, **a), 0.5)


class SpikeOut(unittest.TestCase):  # E1g: the hips' spikes
    def test_out_along_the_normal_only(self):
        self.assertTrue(F.spike_out((0.0, 0.02, 0.0), (0.0, 1.0, 0.0), 0.015))
        self.assertFalse(F.spike_out((0.0, 0.01, 0.0), (0.0, 1.0, 0.0), 0.015))
        self.assertFalse(F.spike_out((0.03, 0.0, 0.0), (0.0, 1.0, 0.0), 0.015))  # sideways: a corner, not a spike
        self.assertFalse(F.spike_out((0.0, -0.03, 0.0), (0.0, 1.0, 0.0), 0.015))  # a dent


class NearRings(unittest.TestCase):  # E1g: the seat's relax only near its open edges
    NB = [[1], [0, 2], [1, 3], [2, 4], [3]]  # a strip of five vertices

    def test_rings_out_from_the_seeds(self):
        self.assertEqual(F.near_rings([0], self.NB, 2), [1.0, 1.0, 1.0, 0.0, 0.0])
        self.assertEqual(F.near_rings([2], self.NB, 1), [0.0, 1.0, 1.0, 1.0, 0.0])

    def test_no_rings_or_no_seeds(self):
        self.assertEqual(F.near_rings([4], self.NB, 0), [0.0, 0.0, 0.0, 0.0, 1.0])
        self.assertEqual(F.near_rings([], self.NB, 3), [0.0] * 5)



class HemRest(unittest.TestCase):
    """E1j3: the trousers' turn-up lowered onto the shoe's collar."""

    def test_hem_drop(self):
        self.assertAlmostEqual(F.hem_drop(0.15, 0.13, 0.004), 0.024)
        self.assertEqual(F.hem_drop(0.12, 0.13, 0.004), 0.0)  # never up
        self.assertEqual(F.hem_drop(0.30, 0.13, 0.004), 0.04)  # at most 4 cm

    def test_hem_drops_per_angle(self):
        hem = [0.15, 0.15, None, 0.13, 0.13, 0.13, 0.13, 0.15]
        top = [0.13, 0.13, 0.13, 0.13, None, 0.13, 0.13, 0.13]
        raw = F.hem_drops(hem, top, 0.004, passes=0)
        self.assertEqual(len(raw), 8)
        self.assertAlmostEqual(raw[0], 0.024)
        self.assertAlmostEqual(raw[2], raw[1])  # a missing bin takes its neighbour's
        self.assertAlmostEqual(raw[4], 0.004)
        sm = F.hem_drops(hem, top, 0.004)
        self.assertAlmostEqual(sum(sm), sum(raw))  # smoothing round the circle keeps the total
        self.assertLess(max(sm), max(raw) + 1e-12)
        self.assertEqual(F.hem_drops([None] * 4, [0.1] * 4, 0.004), [0.0] * 4)

    def test_hem_shift(self):
        self.assertEqual(F.hem_shift(0.15, 0.15, 0.02), 0.02)
        self.assertEqual(F.hem_shift(0.15 + 0.07, 0.15, 0.02), 0.02)  # the turn-up moves whole
        self.assertAlmostEqual(F.hem_shift(0.15 + 0.07 + 0.075, 0.15, 0.02), 0.01)
        self.assertEqual(F.hem_shift(0.15 + 0.3, 0.15, 0.02), 0.0)
        with self.assertRaises(ValueError):
            F.hem_shift(0.1, 0.1, 0.01, ease=0)

    def test_axis_dist(self):
        head, tail = (0.1, 0.0, 0.5), (0.1, 0.1, 0.1)  # leaning: the axis's y grows downward
        self.assertAlmostEqual(F.axis_dist(head, tail, (0.1, 0.0, 0.5)), 0.0)
        self.assertAlmostEqual(F.axis_dist(head, tail, (0.1, 0.1, 0.1)), 0.0)
        self.assertAlmostEqual(F.axis_dist(head, tail, (0.13, 0.05, 0.3)), 0.03)  # at its own height
        self.assertAlmostEqual(F.axis_dist(head, tail, (0.1, 0.15, 0.0)), 0.025)  # extended under the tail
        self.assertAlmostEqual(F.axis_dist((0, 0, 0.2), (0.1, 0, 0.2), (0.03, 0.04, 0.2)), 0.05)  # level: from head

    def test_soft_flat(self):
        self.assertEqual(F.soft_flat(-0.02, 1.0), 0.0)
        self.assertAlmostEqual(F.soft_flat(0.03, 0.5), 0.015)
        self.assertAlmostEqual(F.soft_flat(0.0, 1.0), 0.0025)  # the ramp's middle: (soft)^2 / (4 soft)
        self.assertAlmostEqual(F.soft_flat(0.01, 1.0), 0.01)  # meets k * ahead at +soft
        e = 1e-6  # no crease: the slope is continuous at both ends of the ramp
        self.assertAlmostEqual((F.soft_flat(0.01 + e, 1.0) - F.soft_flat(0.01 - e, 1.0)) / (2 * e), 1.0, places=3)
        self.assertAlmostEqual((F.soft_flat(-0.01 + e, 1.0) - F.soft_flat(-0.01 - e, 1.0)) / (2 * e), 0.0, places=3)
        self.assertEqual(F.soft_flat(0.02, 1.0, soft=0), 0.02)

    def test_near_ankle(self):
        self.assertTrue(F.near_ankle(0.12, 0.05, 0.08, 0.2))
        self.assertFalse(F.near_ankle(0.07, 0.05, 0.08, 0.2))  # under the rim's lowest point: the reach decides
        self.assertFalse(F.near_ankle(0.21, 0.05, 0.08, 0.2))  # over the region's top
        self.assertFalse(F.near_ankle(0.12, 0.09, 0.08, 0.2))  # too far from the axis
        self.assertTrue(F.near_ankle(0.12, 0.09, 0.08, 0.2, radius=0.1))


class SkinFollow(unittest.TestCase):  # M2d: the skin under the garment moves with it and stays inside it
    def test_share_none_by_an_opening_all_far_from_it(self):
        self.assertEqual(F.follow_share(0.01, 0.015, 0.035), 0.0)
        self.assertEqual(F.follow_share(0.05, 0.015, 0.035), 1.0)
        self.assertAlmostEqual(F.follow_share(0.025, 0.015, 0.035), 0.5)

    def test_share_needs_a_span(self):
        with self.assertRaises(ValueError):
            F.follow_share(0.02, 0.03, 0.03)

    def test_pull_only_what_pokes_or_lies_too_near(self):
        self.assertAlmostEqual(F.pull_in(0.0068, 0.004, 1.0), 0.0108)
        self.assertAlmostEqual(F.pull_in(-0.002, 0.004, 0.5), 0.001)
        self.assertEqual(F.pull_in(-0.01, 0.004, 1.0), 0.0)

    def test_no_pull_for_skin_far_outside(self):
        self.assertEqual(F.pull_in(0.02, 0.004, 1.0), 0.0)

    def test_blend_rows_by_nearness(self):
        r = F.blend_rows([{"LeftUpperLeg": 1.0}, {"Hips": 1.0}], [3.0, 1.0])
        self.assertAlmostEqual(r["LeftUpperLeg"], 0.75)
        self.assertAlmostEqual(r["Hips"], 0.25)
        self.assertEqual(F.blend_rows([{"a": 1.0}], [0.0]), {})
        with self.assertRaises(ValueError):
            F.blend_rows([{"a": 1.0}], [1.0, 2.0])



class BeyondEdge(unittest.TestCase):
    """art #199 r4: a body vertex past the cloth's border is no hidden skin (the neck above the straps)."""

    def test_under_the_face(self):
        self.assertFalse(F.beyond_edge((0.0, 0.0, -0.004), (0.0, 0.0, 1.0), 0.02))  # 4 mm under, straight below

    def test_past_the_edge(self):
        # r3's worst neck vertex: 62 mm from the strap's top edge, 41 mm of it across the face's normal
        self.assertTrue(F.beyond_edge((0.041, -0.007, 0.050), (0.0, 0.0, 1.0), 0.02))

    def test_unnormalised_normal_and_off(self):
        self.assertFalse(F.beyond_edge((0.01, 0.0, 0.0), (0.0, 0.0, 2.0), 0.02))
        self.assertFalse(F.beyond_edge((0.05, 0.0, 0.0), (0.0, 0.0, 0.0), 0.02))


class ZipStripAndTuck(unittest.TestCase):
    """art #199 r12 AA: the zipped slit's closing strip and the tucked top's depth."""

    def test_strip_uses_every_point_once_as_a_rung(self):
        tris = F.zip_strip([0.0, 0.01, 0.02, 0.027], [0.0, 0.026])
        self.assertEqual(len(tris), 3)  # the apex triangle, then one per rung left on the long side
        used = {c for t in tris for c in t}
        self.assertEqual(used, {("a", 0), ("a", 1), ("a", 2), ("a", 3), ("b", 1)})

    def test_strip_alternates_by_height(self):
        tris = F.zip_strip([0.0, 0.01, 0.03], [0.0, 0.02, 0.04])
        self.assertEqual(tris, [(("a", 0), ("a", 1), ("b", 1)), (("a", 1), ("a", 2), ("b", 1)),
                                (("a", 2), ("b", 2), ("b", 1))])

    def test_strip_needs_two_points_a_side(self):
        self.assertEqual(F.zip_strip([0.0], [0.0, 0.01]), [])

    def test_tuck(self):
        self.assertIsNone(F.tuck_depth(0.004, 0.008, 0.003, 0.0015))  # 4 mm under: fine
        self.assertAlmostEqual(F.tuck_depth(0.0078, 0.008, 0.003, 0.0015), 0.005)
        self.assertAlmostEqual(F.tuck_depth(0.0030, 0.0035, 0.003, 0.0015), 0.0015)  # the skin's floor
        self.assertAlmostEqual(F.tuck_depth(0.0010, 0.0012, 0.003, 0.0015), 0.0010)  # never nearer than it was


if __name__ == "__main__":
    unittest.main()
