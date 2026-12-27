"""Stage travel and contact inspection share the renderer's motion clock."""
from math import hypot

from .v6_rig import smooth
from .v6_world import sample


def stage_point(position):
    x, y = position
    return .13 + .74*x, .66 + .24*y


def stage_scale(size, kit):
    return min(size)*kit.stage_height/kit.units


def travel_at(move, frame, size, kit):
    ox, oy = stage_point(move['origin'])
    px, py = stage_point(move['destination'])
    scale = stage_scale(size, kit)
    phase = smooth((frame-move['start'])/(move['end']-move['start']))
    return move['kind'], (px-ox)*size[0]/scale, (py-oy)*size[1]/scale, phase


def inspect_contacts(plan, rigs, cues, size, check_cancel):
    """Check actual solved supports instead of assuming an IK request planted a foot."""
    findings, inspected, worst = [], 0, 0.
    fps = plan['fps']
    for scene in plan['scenes']:
        for move in scene['moves']:
            check_cancel()
            actor, kind = move['actor'], move['kind']
            rig = rigs[actor]
            first, end = move['start'], move['end']
            _, dx, dy, _ = travel_at(move, first, size, rig.kit)
            scale = stage_scale(size, rig.kit)
            if hypot(dx, dy)*scale < .75:
                continue
            finding = dict(scene=scene['id'], actor=actor, kind=kind,
                           start=scene['start']+first, end=scene['start']+end)
            if kind not in rig.gaits:
                if kind in {'walk', 'run'}:
                    findings.append(dict(finding, reason='ground_contact_not_configured'))
                continue
            if end-first < 3:
                findings.append(dict(finding, reason='time_for_steps_too_short'))
                continue
            peak, count = 0., 0
            step = max(1, (end-first)//180)
            for frame in range(first, end, step):
                check_cancel()
                travel = travel_at(move, frame, size, rig.kit)
                targets, _, _, planted, _ = rig._gait_pose(rig.gaits[kind], *travel[1:])
                if not planted:
                    continue
                snapshot, _ = sample(scene, frame)
                world = rig.motions_at(frame, fps, snapshot['actors'][actor]['pose'],
                                       cues[scene['id']][actor], travel)
                for foot in planted:
                    joint = world[rig.kit.chains[foot].end]
                    x, y = targets[foot]
                    peak = max(peak, hypot(joint.x-x, joint.y-y)*scale)
                    count += 1
            worst = max(worst, peak)
            inspected += count
            if peak > 1.5 or not count:
                findings.append(dict(finding, reason='ground_contact_failed', max_error_px=round(peak, 3)))
    return findings, dict(samples=inspected, max_error_px=round(worst, 3), tolerance_px=1.5)
