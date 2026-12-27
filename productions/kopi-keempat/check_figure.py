"""Regression tests for the vector rig. Run with python3 check_figure.py."""
from dataclasses import replace
from math import atan2, cos, dist, radians, sin
import sys
import unittest

import cairo

from actors import arm, art, blend_fingers, HAIR
from delivery import anatomy_issues, silhouette
from natural import ARM, Transform2D, scratch_cue, scratch_head, solve_arm
from performance import Pose
from story import H


class FigureTests(unittest.TestCase):
    def draw_harun_arm(self, shoulder, elbow, wrist, *, height=230):
        original = art.C
        self.addCleanup(setattr, art, 'C', original)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, height)
        art.C = cairo.Context(surface)
        pose = Pose(wrist, atan2(wrist[1]-elbow[1], wrist[0]-elbow[0]))
        arm(True, shoulder, pose, elbow)
        surface.flush()
        return surface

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


if __name__ == '__main__':
    unittest.main()
