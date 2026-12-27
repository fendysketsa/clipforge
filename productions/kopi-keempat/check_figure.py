"""Regression tests for the vector rig. Run with python3 check_figure.py."""
from dataclasses import replace
from math import atan2, cos, dist, pi, radians, sin
import sys
import unittest
from unittest.mock import patch

import cairo
import numpy as np

from actors import HAIR, INK, arm, art, blend_fingers, eye, face, hair, phone_prop, scarf_front
from character_model import HARUN_FACE, NISA_FACE
from delivery import anatomy_issues, elbow_artifact, silhouette
from insert import basket
from natural import ARM, Transform2D, scratch_cue, scratch_head, solve_arm
from performance import Pose
from story import H
from village import context


def rasterize(draw, width, height, origin=(0, 0)):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    old = art.C
    try:
        context(surface).translate(*origin)
        draw()
    finally:
        art.C = old
    surface.flush()
    return surface


class FigureTests(unittest.TestCase):
    def draw_harun_arm(self, shoulder, elbow, wrist, *, height=230):
        pose = Pose(wrist, atan2(wrist[1]-elbow[1], wrist[0]-elbow[0]))
        return rasterize(lambda: arm(True, shoulder, pose, elbow), 320, height)

    def assert_skin_strip(self, surface, columns, center_row):
        pixels = surface.get_data()
        stride = surface.get_stride()
        for x in columns:
            y = center_row(x)
            for row in range(y-4, y+5):
                offset = row*stride + x*4
                pixel = int.from_bytes(pixels[offset:offset+4], byteorder=sys.byteorder)
                self.assertEqual(pixel >> 24, 255, (x, row))
                self.assertGreater((pixel >> 8) & 255, 130, (x, row))
                self.assertGreater(pixel & 255, 85, (x, row))

    def test_reach_tracks_translated_and_rotated_heads(self):
        hair = silhouette(HAIR)
        for onset, angle in ((3., -.18), (9., 0.), (41., .14)):
            cue = scratch_cue(onset)
            start = Pose((60., 540.), -.02, grip=1.)
            previous = None
            pulls = []
            curls = []
            for i in range(201):
                t = cue.preparation + (cue.recovery-cue.preparation)*i/200
                head = Transform2D(-6. + .05*i, 230. + .03*i, angle)
                pose, target = scratch_head(t, cue, head, start)
                shoulder = (-98., 407.-13*pose.scratch)
                chain = solve_arm(shoulder, pose)
                elbow = (*chain.elbow, chain.elbow_z)
                self.assertAlmostEqual(dist((*shoulder, 0.), elbow), ARM.upper)
                self.assertAlmostEqual(dist(elbow, (*pose.wrist, chain.wrist_z)), ARM.lower)
                if previous:
                    self.assertLess(dist(previous, chain.elbow), 12)
                previous = chain.elbow
                if cue.contact <= t <= cue.execution:
                    self.assertLess(chain.elbow[0], shoulder[0])
                    self.assertEqual(pose.grip, 0.)
                    hand = Transform2D(*pose.wrist, pose.angle)
                    pads = [hand.point(digit[-1]) for digit in blend_fingers(True, pose)[:2]]
                    self.assertLess(dist(pads[1], target), .01)
                    self.assertTrue(all(hair.in_fill(*head.inverse_point(pt)) for pt in pads))
                    # Discard numerical noise from the inverse transform on a held pad.
                    pulls.append(round(head.inverse_point(pads[1])[1], 6))
                    curls.append((pose.index_curl, pose.scratch_curl))
                    rest = blend_fingers(True, replace(pose, index_curl=0., scratch_curl=0.))
                    for finger, original in zip(blend_fingers(True, pose)[:2], rest[:2]):
                        for k in (1, 2):
                            self.assertAlmostEqual(dist(*finger[k:k+2]), dist(*original[k:k+2]))
            first, second = zip(*curls)
            self.assertLess(first.index(max(first)), second.index(max(second)))
            self.assertEqual(sum(a < b > c for a, b, c in zip(pulls, pulls[1:], pulls[2:])), 2)
            self.assertEqual(pose, start)

    def test_forearm_covers_sleeve_in_projection(self):
        # Fold the arm over the sleeve. The inner strip of the forearm
        # must remain skin coloured across the overlap, without cuff ink.
        surface = self.draw_harun_arm((140, 122), (40, 156), (224, 92))
        self.assert_skin_strip(surface, range(85, 161), lambda x: round(156 - (x-40)*64/184))

    def test_supported_elbow_has_no_transverse_outline(self):
        surface = self.draw_harun_arm((72, 407), (72, 541), (247, 541), height=600)
        self.assert_skin_strip(surface, range(60, 102), lambda x: 541)

    def test_elbow_has_no_transverse_outline_when_crossing_edge_on(self):
        ex, ey = 60, 95
        for degrees in (179.99, 180.0, 180.01):
            with self.subTest(degrees=degrees):
                bend = radians(degrees)
                shoulder = (ex - 134*cos(bend), ey - 134*sin(bend))
                surface = self.draw_harun_arm(shoulder, (ex, ey), (245, ey))
                self.assert_skin_strip(surface, range(ex-12, ex+30), lambda x: ey)

    def test_overreach_does_not_stretch_bones(self):
        with self.assertRaises(ValueError):
            ARM.solve((0., 0.), (600., 0.), (0., 100.), (100., 100.))
        with self.assertRaises(ValueError):
            ARM.solve((0., 0.), (100., 0.), (0., 250.), (100., 100.))

    def test_qc_rejects_old_seam_and_folded_arm(self):
        head = Transform2D(0., 233.)
        cue = scratch_cue(4.)
        pose, target = scratch_head(cue.contact, cue, head, Pose((60., 540.), -.02, grip=1.))
        shoulder = (-102., 394.)
        chain = solve_arm(shoulder, pose)
        take = dict(actor=H, head=(head.x, head.y, head.angle), body=head,
                    neck=((-39, 44), (39, 58)), jaw=0., turn=0., down=0.,
                    shoulder=shoulder, elbow=chain.elbow, chain=chain, pose=pose, scratch_target=target)
        self.assertEqual(list(anatomy_issues(take)), [])
        self.assertIn('exposed_neck_seam', anatomy_issues(dict(take, neck=((-40, 105), (40, 105)))))
        issues = list(anatomy_issues(dict(take, elbow=(-41., 408.))))
        self.assertIn('collapsed_arm', issues)
        self.assertIn('bone_length', issues)
        self.assertIn('scratch_alignment', issues)
        self.assertIn('missed_hair', anatomy_issues(dict(take, pose=replace(pose, wrist=(0., 300.)))))
        self.assertIn('wrist_bend', anatomy_issues(dict(take, pose=replace(pose, angle=.5))))

    def test_render_preflight_rejects_ink_over_healthy_elbow(self):
        take = dict(actor=H, shoulder=(72, 407), elbow=(72, 541),
                    pose=Pose((247, 541), 0), body=None)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 96, 96)
        self.assertFalse(elbow_artifact(take, surface))

        def arm_with_seam(man, shoulder, pose, joint, *, body):
            arm(man, shoulder, pose, joint, body=body)
            x, y = joint
            art.line(INK, 3, (x, y-10), (x, y+10))

        with patch('delivery.arm', arm_with_seam):
            self.assertTrue(elbow_artifact(take, surface))
        self.assertFalse(elbow_artifact(take, surface))


class ImageTests(unittest.TestCase):
    def pixels(self, draw, width, height, origin):
        surface = rasterize(draw, width, height, origin)
        return np.frombuffer(surface.get_data(), np.uint8).reshape(height, width, 4).copy()

    def test_hair_detail_stays_inside_ink_outline(self):
        size = (280, 320, (140, 155))
        outline = self.pixels(lambda: art.shape(INK, *HAIR, edge=INK, w=3.3), *size)
        for pressure in (0, .5, 1):
            rendered = self.pixels(lambda: hair(pressure), *size)
            self.assertFalse(np.any((rendered[:, :, 3] > 4) & (outline[:, :, 3] == 0)))

    def test_face_model_changes_silhouette_and_skin_without_changing_wardrobe(self):
        self.assertNotEqual(HARUN_FACE.contour(0), NISA_FACE.contour(0))
        for model in (HARUN_FACE, NISA_FACE):
            self.assertEqual(model.contour(0)[:4], model.contour(1)[:4])
            self.assertNotEqual(model.contour(0)[4:6], model.contour(1)[4:6])
        model = replace(NISA_FACE, skin=("#652f20", "#b57450", "#e0a878"),
                        eyelid_arch=19, iris="#495036")
        size = (320, 390, (150, 145))
        original = self.pixels(lambda: face(False, .5, .2, .1, .3, 0, 0, 0, 0), *size)
        altered = self.pixels(lambda: face(False, .5, .2, .1, .3, 0, 0, 0, 0, model=model), *size)
        self.assertFalse(np.array_equal(original[140:205, 140:204], altered[140:205, 140:204]))
        np.testing.assert_array_equal(original[255:], altered[255:])

    def test_scarf_cover_tracks_the_shoulder_without_covering_forearm(self):
        joint = (68, 177)
        pose = Pose((239, 147), -.18)
        size = (280, 250, (0, 0))
        for shoulder in ((106, 65), (60, 61)):
            with self.subTest(shoulder=shoulder):
                original = self.pixels(lambda: arm(False, shoulder, pose, joint), *size)
                covered = self.pixels(lambda: arm(
                    False, shoulder, pose, joint,
                    shoulder_cover=lambda: art.box(0, 0, 280, 250, "#26746f")), *size)
                x, y = shoulder
                self.assertFalse(np.array_equal(original[y, x], covered[y, x]))
                np.testing.assert_array_equal(original[138:187, 135:248], covered[138:187, 135:248])

    def test_scarf_details_follow_mesh(self):
        shift = 24

        def translate(path):
            return [tuple(value+shift if i%2 == 0 else value for i, value in enumerate(segment))
                    for segment in path]

        size = (360, 400, (170, 140))
        original = self.pixels(lambda: scarf_front(None), *size)
        deformed = self.pixels(lambda: scarf_front(translate), *size)
        np.testing.assert_array_equal(original[:, :-shift], deformed[:, shift:])

    def test_artwork_changes_continuously_at_former_thresholds(self):
        draws = (
            ('eyelid', lambda b: eye(0, 0, 1, b, .32, .28, .12, 0, True),
             (.90,), (80, 62, (40, 34))),
            ('mouth', lambda j: face(False, j, .24, 0, .32, .25, 0, .3, 0),
             (.09, .36), (75, 55, (3, -38))),
            ('teeth', lambda v: face(False, .72, v, 0, .32, .25, 0, .3, 0),
             (.62,), (75, 55, (3, -38))),
            ('phone shadow', lambda d: phone_prop(Pose((0, 0), 0, device=(146, 550), depth=d, roll=pi/2)),
             (.60,), (240, 120, (-45, -480))),
            ('cat ears', lambda t: basket(t, natural=True),
             (2, 2.52), (370, 150, (-460, -160))),
        )
        for name, draw, thresholds, size in draws:
            for value in thresholds:
                with self.subTest(artwork=name, threshold=value):
                    before = self.pixels(lambda: draw(value-.0001), *size).astype(np.int16)
                    after = self.pixels(lambda: draw(value+.0001), *size)
                    changed = np.max(np.abs(after-before), axis=2) > 24
                    self.assertLess(np.count_nonzero(changed), 10)


if __name__ == '__main__':
    unittest.main()
