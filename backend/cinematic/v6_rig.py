"""Versioned, authorable vector layers bound to arbitrary 2D bone hierarchies."""
from __future__ import annotations

from collections import defaultdict
from math import atan2, ceil, cos, degrees, floor, hypot, pi, radians, remainder, sin, sqrt, tau
from typing import Annotated, Literal

from PIL import Image, ImageDraw
from pydantic import Field, model_validator

from animation_rig import Bone, Rig, Skeleton2D, Transform2D, two_bone_ik

from .v6_schema import Color, Contract, EntityId, Label, Unit, distinct
from .v6_world import EXPRESSIVE_ACTIONS

Coordinate = Annotated[float, Field(ge=-4096, le=4096)]
Point = tuple[Coordinate, Coordinate]
Angle = Annotated[float, Field(ge=-360, le=360)]
Curve = tuple[Coordinate, Coordinate, Coordinate, Coordinate, Coordinate, Coordinate]
ShotId = Annotated[str, Field(pattern=r'^[a-z][a-z0-9_-]{0,39}/[a-z][a-z0-9_-]{0,39}$')]
Channel = Literal['blink', 'gaze_x', 'gaze_y', 'brow', 'smile', 'frown', 'listen', 'breath',
                  'mouth_open', 'mouth_round', 'mouth_spread', 'settle', 'reaction']
ScaleDelta = Annotated[float, Field(ge=-1, le=3)]


class Joint(Contract):
    id: EntityId
    parent: EntityId | None = None
    offset: Point = (0, 0)
    angle: Angle = 0
    limits: tuple[Angle, Angle] = (-180, 180)

    @model_validator(mode='after')
    def check_limits(self):
        if not self.limits[0] <= self.angle <= self.limits[1]:
            raise ValueError(f'{self.id}: sudut bind harus berada dalam batas joint.')
        return self


class Shape(Contract):
    """Paths comprise straight endpoints and cubic control/control/endpoint triples."""
    path: list[Point | Curve] = Field(min_length=2, max_length=80)
    fill: Color | None = None
    stroke: Color | None = None
    width: float = Field(default=1, gt=0, le=50)
    closed: bool = True

    @model_validator(mode='after')
    def check_shape(self):
        if len(self.path[0]) != 2 or not (self.fill or self.stroke):
            raise ValueError('Path memerlukan titik awal dan fill atau stroke.')
        if self.fill and not self.closed:
            raise ValueError('Path fill harus tertutup.')
        return self


class Deform(Contract):
    pivot: Point = (0, 0)
    shift: Point = (0, 0)
    scale: tuple[ScaleDelta, ScaleDelta] = (0, 0)


class Activation(Contract):
    channel: Channel
    threshold: Unit = .08
    invert: bool = False


class Layer(Contract):
    id: EntityId
    joint: EntityId
    z: int = Field(default=0, ge=-1024, le=1024)
    shapes: list[Shape] = Field(min_length=1, max_length=96)
    mask: list[Shape] = Field(default_factory=list, max_length=12)
    joint_overlap: EntityId | None = None
    performance: dict[Channel, Deform] = Field(default_factory=dict)
    visible_when: Activation | None = None

    @model_validator(mode='after')
    def validate_mask(self):
        if any(shape.fill is None for shape in self.mask):
            raise ValueError('Mask layer perlu path fill tertutup.')
        return self


class View(Contract):
    layers: list[Layer] = Field(min_length=2, max_length=64)


class Chain(Contract):
    upper: EntityId
    lower: EntityId
    end: EntityId
    bend: Literal[-1, 1] = 1


class Socket(Contract):
    joint: EntityId
    offset: Point = (0, 0)


class Gait(Contract):
    feet: dict[EntityId, Unit] = Field(min_length=2, max_length=8)
    stride: float = Field(ge=2, le=500)
    lift: float = Field(ge=0, le=100)
    crouch: float = Field(ge=0, le=100)
    bounce: float = Field(default=0, ge=0, le=30)
    support: float = Field(default=.61, ge=.35, le=.85)


class Grounding(Contract):
    """One-time leg bindings; step size and clearance are derived from the kit."""
    feet: dict[EntityId, Unit] = Field(min_length=2, max_length=8)
    counter_swing: dict[EntityId, Angle] = Field(default_factory=dict, max_length=12)


class Keyframe(Contract):
    at: Unit
    angles: dict[EntityId, Angle] = Field(default_factory=dict, max_length=48)
    targets: dict[EntityId, Point] = Field(default_factory=dict, max_length=8)


class Motion(Contract):
    keys: list[Keyframe] = Field(min_length=2, max_length=48)
    period: float | None = Field(default=None, ge=.15, le=30)

    @model_validator(mode='after')
    def ordered(self):
        first, last = self.keys[0], self.keys[-1]
        if first.at != 0 or last.at != 1 or any(a.at >= b.at for a, b in zip(self.keys, self.keys[1:])):
            raise ValueError('Keyframe harus naik dari 0 ke 1.')
        if any(row.angles.keys() != first.angles.keys() or row.targets.keys() != first.targets.keys()
               for row in self.keys[1:]):
            raise ValueError('Semua keyframe dalam clip harus mendeklarasikan kanal yang sama.')
        if self.period is not None and (first.angles != last.angles or first.targets != last.targets):
            raise ValueError('Clip loop harus kembali ke pose awal.')
        return self


class Kit(Contract):
    version: Literal[1] = 1
    anatomy: Label
    units: float = Field(ge=10, le=1024, description='Skala nominal tinggi karakter dari pivot root.')
    stage_height: float = Field(default=.64, ge=.15, le=.82)
    joints: list[Joint] = Field(min_length=2, max_length=48)
    chains: dict[EntityId, Chain] = Field(default_factory=dict, max_length=8)
    hands: dict[Literal['left', 'right'], Socket] = Field(default_factory=dict)
    views: dict[EntityId, View] = Field(min_length=1, max_length=8)
    default_view: EntityId
    travel_view: EntityId | None = None
    forward: Literal['left', 'right'] | None = None
    camera_focus: Socket | None = None
    shot_views: dict[ShotId, EntityId] = Field(default_factory=dict, max_length=160)
    motions: dict[EntityId, Motion] = Field(default_factory=dict, max_length=32)
    gaits: dict[Literal['walk', 'run', 'move'], Gait] = Field(default_factory=dict)
    grounding: Grounding | None = None
    acting_joints: dict[Channel, dict[EntityId, Angle]] = Field(default_factory=dict, max_length=12)

    @model_validator(mode='after')
    def references(self):
        names = [joint.id for joint in self.joints]
        distinct(names, 'ID joint')
        joints = {joint.id: joint for joint in self.joints}
        if self.default_view not in self.views or sum(joint.parent is None for joint in self.joints) != 1:
            raise ValueError('Kit memerlukan satu root dan default view yang tersedia.')
        if not set(self.shot_views.values()) <= self.views.keys():
            raise ValueError('Pilihan view per shot merujuk view yang tidak tersedia.')
        if self.travel_view is not None and self.travel_view not in self.views:
            raise ValueError('View perjalanan tidak tersedia pada kit.')
        if any(socket.joint not in joints for socket in self.hands.values()):
            raise ValueError('Socket tangan harus terikat ke joint yang tersedia.')
        if self.camera_focus is not None and self.camera_focus.joint not in joints:
            raise ValueError('Fokus kamera harus terikat ke joint yang tersedia.')
        skeleton(self)
        for identity, chain in self.chains.items():
            if (not {chain.upper, chain.lower, chain.end} <= joints.keys()
                    or joints[chain.lower].parent != chain.upper or joints[chain.end].parent != chain.lower
                    or not all(hypot(*joints[bone].offset) > .01 for bone in (chain.lower, chain.end))):
                raise ValueError(f'{identity}: IK memerlukan dua tulang bersambung dengan panjang tetap.')
        for identity, gait in self.gaits.items():
            if not gait.feet.keys() <= self.chains.keys():
                raise ValueError(f'{identity}: gait merujuk rantai kaki yang tidak tersedia.')
        if self.grounding is not None:
            if not (self.grounding.feet.keys() <= self.chains.keys()
                    and self.grounding.counter_swing.keys() <= joints.keys()):
                raise ValueError('Grounding merujuk rantai kaki atau joint yang tidak tersedia.')
            distinct([self.chains[name].end for name in self.grounding.feet], 'Ujung kaki grounding')
        if any(not bindings.keys() <= joints.keys() for bindings in self.acting_joints.values()):
            raise ValueError('Acting merujuk joint yang tidak tersedia.')
        for name, view in self.views.items():
            layers = {layer.id: layer for layer in view.layers}
            distinct([layer.id for layer in view.layers], 'ID layer')
            for layer in view.layers:
                if layer.joint not in joints or (layer.joint_overlap is not None
                        and (layer.joint_overlap not in layers or layer.joint_overlap == layer.id
                             or layers[layer.joint_overlap].joint != joints[layer.joint].parent)):
                    raise ValueError(f'{name}/{layer.id}: referensi joint atau overlap tidak valid.')
        if sum(len(shape.path) for view in self.views.values() for layer in view.layers
               for shape in (*layer.shapes, *layer.mask)) > 24000:
            raise ValueError('Kit melampaui anggaran path.')
        for name, motion in self.motions.items():
            for key in motion.keys:
                if not (key.angles.keys() <= joints.keys() and key.targets.keys() <= self.chains.keys()):
                    raise ValueError(f'{name}: motion merujuk joint atau rantai yang tidak ada.')
        return self


def skeleton(kit):
    bones = {joint.id: Bone(joint.id, joint.parent) for joint in kit.joints}
    return Skeleton2D(Rig(kit.anatomy, bones), {joint.id: tuple(map(radians, joint.limits)) for joint in kit.joints})


def smooth(t):
    return t*t*(3-2*t)


def _motion_at(motion, phase):
    for first, last in zip(motion.keys, motion.keys[1:]):
        if phase <= last.at:
            u = smooth((phase-first.at)/(last.at-first.at))
            angles = {key: angle + u * degrees(remainder(radians(last.angles[key]-angle), tau))
                      for key, angle in first.angles.items()}
            targets = {key: tuple(a+u*(b-a) for a, b in zip(point, last.targets[key], strict=True))
                       for key, point in first.targets.items()}
            return angles, targets
    raise ValueError('Fase motion di luar rentang.')


def _flatten(shape):
    points = [shape.path[0]]
    for segment in shape.path[1:]:
        if len(segment) == 2:
            points.append(segment)
            continue
        a, b = points[-1]
        c, d, e, f, x, y = segment
        for i in range(1, 13):
            t = i/12
            s = 1-t
            points.append((s**3*a+3*s*s*t*c+3*s*t*t*e+t**3*x,
                           s**3*b+3*s*s*t*d+3*s*t*t*f+t**3*y))
    return points


class CharacterRig:
    def __init__(self, kit):
        self.kit = kit
        self.skeleton = skeleton(kit)
        self.joints = {joint.id: joint for joint in kit.joints}
        self.bind = {joint.id: Transform2D(*joint.offset, radians(joint.angle)) for joint in kit.joints}
        self.root = next(joint.id for joint in kit.joints if joint.parent is None)
        self.rest_world = self.skeleton.forward(self.bind)
        self.reaches = {name: sum(hypot(self.bind[joint].x, self.bind[joint].y)
                                  for joint in (chain.lower, chain.end)) for name, chain in kit.chains.items()}
        self.gaits = dict(kit.gaits)
        if kit.grounding is not None:
            reach = min(self.reaches[name] for name in kit.grounding.feet)
            for kind, stride, lift, support in (
                ('walk', .72, .15, .66), ('run', 1.02, .24, .47), ('move', .60, .12, .72),
            ):
                if kind not in self.gaits:
                    self.gaits[kind] = Gait(
                        feet=kit.grounding.feet, stride=max(2., min(500., reach*stride)),
                        lift=min(100., reach*lift), crouch=min(100., reach*.026),
                        bounce=min(30., reach*.035), support=support,
                    )
        self.views = {name: [
            (layer, [(shape, _flatten(shape)) for shape in layer.shapes],
             [(shape, _flatten(shape)) for shape in layer.mask])
            for layer in sorted(view.layers, key=lambda layer: (layer.z, layer.id))
        ] for name, view in kit.views.items()}
        self.performance_channels = {
            name: ({channel for layer in view.layers for channel in layer.performance}
                   | {layer.visible_when.channel for layer in view.layers if layer.visible_when is not None})
            for name, view in kit.views.items()
        }

    def shot_view(self, shot, scene, actor):
        chosen = self.kit.shot_views.get(f'{shot["scene"]}/{shot["id"]}')
        if chosen is not None:
            return chosen
        offset = shot['offset']
        if (self.kit.travel_view is not None and shot['framing'] in {'wide', 'establishing'}
                and any(move['actor'] == actor and move['start'] < offset+shot['frames'] and move['end'] > offset
                        for move in scene['moves'])):
            return self.kit.travel_view
        return self.kit.default_view

    def world(self, angles, targets=None, weight=1, *, drop=0., foot_angles=None):
        local = {name: Transform2D(pose.x, pose.y, pose.angle+radians(angles.get(name, 0)))
                 for name, pose in self.bind.items()}
        root = local[self.root]
        local[self.root] = Transform2D(root.x, root.y+drop, root.angle)
        for identity, target in sorted((targets or {}).items()):
            chain = self.kit.chains[identity]
            world = self.skeleton.forward(local)
            upper, lower = self.bind[chain.lower], self.bind[chain.end]
            origin = (world[chain.upper].x, world[chain.upper].y)
            joint, end = two_bone_ik(origin, target, hypot(upper.x, upper.y), hypot(lower.x, lower.y), chain.bend)
            upper_world = atan2(joint[1]-origin[1], joint[0]-origin[0])-atan2(upper.y, upper.x)
            lower_world = atan2(end[1]-joint[1], end[0]-joint[0])-atan2(lower.y, lower.x)
            parent = self.joints[chain.upper].parent
            for bone, angle in ((chain.upper, upper_world-(world[parent].angle if parent else 0)),
                                (chain.lower, lower_world-upper_world)):
                pose = local[bone]
                local[bone] = Transform2D(pose.x, pose.y, pose.angle + weight*remainder(angle-pose.angle, tau))
        world = self.skeleton.forward(local)
        if foot_angles:
            for end, angle in foot_angles.items():
                current = local[end]
                parent = world[self.joints[end].parent]
                local[end] = Transform2D(current.x, current.y, remainder(angle-parent.angle, tau))
            world = self.skeleton.forward(local)
        return world

    def channels(self, name):
        motion = self.kit.motions[name]
        keys = set(motion.keys[0].angles)
        for identity in motion.keys[0].targets:
            chain = self.kit.chains[identity]
            keys.update((chain.upper, chain.lower))
        return keys

    def _gait_pose(self, gait, dx, dy, progress):
        distance = hypot(dx, dy)
        if distance < .01:
            return {}, {}, 0., (), 0.
        reach = min(self.reaches[name] for name in gait.feet)
        stride = min(gait.stride,.77*reach) if distance > 1.35*reach else gait.stride
        steps = max(1, ceil(distance/stride))
        pace = progress*steps
        envelope = smooth(min(1., progress*steps*6, (1-progress)*steps*6))
        drop = envelope*(gait.crouch + gait.bounce*(1-cos(2*pace*tau))*.5)
        feet, angles = {}, {}
        supporting = []
        for name, phase in gait.feet.items():
            cycle = floor(pace+phase)
            begins = (cycle-phase)/steps
            releases = begins+gait.support/steps
            lands = begins+1/steps

            def contact(begin):
                if begin <= 0:
                    return 0.
                if begin+gait.support/steps >= 1:
                    return 1.
                return begin + gait.support/(2*steps)

            destination, lift, roll = contact(begins), 0., 0.
            if progress > releases:
                start = max(0., releases)
                swing = min(1., (progress-start)/(min(1., lands)-start))
                destination += (min(1., contact(lands))-destination)*smooth(swing)
                lift = gait.lift*sin(pi*swing)**2*envelope
                roll = radians(8)*sin(tau*swing)*envelope
            else:
                supporting.append(name)
            chain = self.kit.chains[name]
            end = chain.end
            rest = self.rest_world[end]
            relative = destination-progress
            x, y = rest.x+dx*relative, rest.y+dy*relative-lift
            feet[name] = (x, y)
            angles[end] = rest.angle+roll
            # Lower the pelvis only as much as the extended leg requires.
            # This lets the supporting knee straighten between weight shifts.
            hip = self.rest_world[chain.upper]
            reach = self.reaches[name]
            vertical = sqrt(max(0., reach**2-(x-hip.x)**2))
            drop = max(drop, min(.22*reach, y-hip.y-vertical))
        return feet, angles, drop, supporting, sin(pace*tau)*envelope

    def motions_at(self, frame, fps, posture, cues, travel=None, acting=None):
        angles, targets = {}, {}
        idle = self.kit.motions.get(posture) or self.kit.motions.get('idle')
        if idle:
            phase = (frame/fps/idle.period) % 1 if idle.period else 0
            angles, targets = _motion_at(idle, phase)
        for name, start, end in cues:
            motion = self.kit.motions[name]
            if not start <= frame < end:
                continue
            phase = (frame-start)/(end-start)
            window = min(1., phase*8) if name in {'sit', 'stand', 'sleep', 'wake'} else min(1., phase*8, (1-phase)*8)
            sampled = (frame-start)/fps/motion.period % 1 if motion.period else phase
            motion_angles, motion_targets = _motion_at(motion, sampled)
            for joint, angle in motion_angles.items():
                origin = angles.get(joint, 0.)
                angles[joint] = origin + smooth(window)*degrees(remainder(radians(angle-origin), tau))
            if motion_targets:
                # Blend IK targets from the current FK tip, not from (0, 0).
                current = self.world(angles, targets)
                for identity, (x, y) in motion_targets.items():
                    tip = current[self.kit.chains[identity].end]
                    weight = smooth(window)
                    targets[identity] = (tip.x+(x-tip.x)*weight, tip.y+(y-tip.y)*weight)
        if acting:
            for channel, bindings in self.kit.acting_joints.items():
                amount = acting.get(channel,0.)
                for joint, amplitude in bindings.items():
                    angles[joint] = angles.get(joint,0.)+amplitude*amount
        if travel is None:
            return self.world(angles, targets)
        kind, dx, dy, progress = travel
        feet, ends, drop, _, swing = self._gait_pose(self.gaits[kind], dx, dy, progress)
        if self.kit.grounding is not None:
            for joint, amplitude in self.kit.grounding.counter_swing.items():
                angles[joint] = angles.get(joint, 0.)+amplitude*swing
        return self.world(angles, {**targets, **feet}, drop=drop, foot_angles=ends)

    @staticmethod
    def _poly(draw, shape, points, transform, origin, scale, mask=False, face=(), facing=1):
        x, y = origin
        for control, value in face:
            px, py = control.pivot
            dx, dy = control.shift
            sx, sy = (max(.03, 1+delta*value) for delta in control.scale)
            points = [(px+(a-px)*sx+dx*value, py+(b-py)*sy+dy*value) for a,b in points]
        path = [(x+a*scale*facing, y+b*scale) for a, b in map(transform.point, points)]
        if shape.fill:
            draw.polygon(path, fill=255 if mask else shape.fill)
        if shape.stroke and not mask:
            draw.line(path + [path[0]] if shape.closed else path, fill=shape.stroke,
                      width=max(1, round(scale*shape.width)), joint='curve')

    def draw(self, stage, view, world, origin, scale, performance=None, *, facing=1):
        draw = ImageDraw.Draw(stage)
        performance = performance or {}
        for layer, paths, masks in self.views[view]:
            if layer.visible_when is not None:
                switch = layer.visible_when
                active = performance.get(switch.channel,0) > switch.threshold
                if active == switch.invert:
                    continue
            transform = world[layer.joint]
            face = [(control, performance[channel]) for channel, control in sorted(layer.performance.items())
                    if performance.get(channel)]
            if not masks:
                for shape, points in paths:
                    self._poly(draw, shape, points, transform, origin, scale, face=face, facing=facing)
                continue
            overlay = Image.new('RGBA', stage.size)
            mask = Image.new('L', stage.size)
            fill, clip = ImageDraw.Draw(overlay), ImageDraw.Draw(mask)
            for shape, points in paths:
                self._poly(fill, shape, points, transform, origin, scale, face=face, facing=facing)
            for shape, points in masks:
                self._poly(clip, shape, points, transform, origin, scale, mask=True, face=face, facing=facing)
            stage.paste(overlay, (0, 0), Image.composite(overlay.getchannel('A'), Image.new('L', stage.size), mask))

    def validate_overlaps(self):
        """Check filled overlap at the declared pivot in the bind pose for every view."""
        world = self.world({})
        for view, layers in self.views.items():
            check = Image.new('RGBA', (256, 256))
            self.draw(check, view, world, (128, 180), 80/self.kit.units)
            if check.getbbox() is None:
                raise ValueError(f'{view}: tidak ada artwork yang terlihat di sekitar root.')
            mapped = {layer.id: (layer, paths, masks) for layer, paths, masks in layers}
            for layer, _, _ in layers:
                if layer.joint_overlap is None:
                    continue
                pivot = world[layer.joint]
                images = []
                for identity in (layer.id, layer.joint_overlap):
                    source, paths, masks = mapped[identity]
                    image = Image.new('L', (9, 9))
                    pos = (4-pivot.x, 4-pivot.y)
                    for shape, points in paths:
                        self._poly(ImageDraw.Draw(image), shape, points, world[source.joint], pos, 1, mask=True)
                    if masks:
                        mask = Image.new('L', image.size)
                        for shape, points in masks:
                            self._poly(ImageDraw.Draw(mask), shape, points, world[source.joint], pos, 1, mask=True)
                        image = Image.composite(image, Image.new('L', image.size), mask)
                    images.append(image)
                if (not all(image.getpixel((4, 4)) for image in images)
                        or sum(bool(a and b) for a, b in zip(images[0].getdata(), images[1].getdata())) < 9):
                    raise ValueError(f'{view}/{layer.id}: tidak ada overlap fill yang cukup pada pivot.')


def prepare_cast(story, plan, kits):
    active_actors = {actor for scene in plan['scenes'] for actor in scene['snapshots'][0]['actors']}
    actors = {actor.id: actor for actor in story.characters}
    rigs = {}
    for identity in sorted(active_actors):
        if identity not in kits:
            raise ValueError(f'{identity}: unggah kit karakter untuk pratinjau rig.')
        if kits[identity].anatomy.casefold() != actors[identity].anatomy.casefold():
            raise ValueError(f'{identity}: anatomi kit harus sama dengan Character Bible.')
        rigs[identity] = CharacterRig(kits[identity])
        rigs[identity].validate_overlaps()
    missing = []
    cues = defaultdict(lambda: defaultdict(list))
    for scene in plan['scenes']:
        for action in scene.get('cues', []):
            identity, kind = action['actor'], action['kind']
            rig = rigs[identity]
            if kind not in rig.kit.motions:
                gaze_rig = all('gaze_x' in channels for channels in rig.performance_channels.values())
                face = all('smile' in channels for channels in rig.performance_channels.values())
                procedural = (kind in {'idle','stop'} or (kind == 'look' and gaze_rig)
                              or (kind in EXPRESSIVE_ACTIONS and face))
                if kind not in rig.gaits and not procedural:
                    missing.append({"scene": scene['id'], "actor": identity, "action": action['id'],
                                    "kind": kind, "start": scene['start']+action['start'],
                                    "end": scene['start']+action['end'], "reason": "missing_motion"})
                continue
            for previous, begin, end in cues[scene['id']][identity]:
                if (action['start'] < end and begin < action['end']
                        and rig.channels(previous) & rig.channels(kind)):
                    raise ValueError(f"{scene['id']}/{action['id']}: clip menggunakan joint yang sama.")
            cues[scene['id']][identity].append((kind, action['start'], action['end']))
        for snap in scene['snapshots']:
            for prop, state in snap['props'].items():
                actor, hand = state['holder'], state['hand']
                if actor and hand not in rigs[actor].kit.hands:
                    finding = dict(scene=scene['id'], actor=actor, prop=prop, kind='attachment',
                                   start=scene['start']+snap['frame'], reason='missing_hand_socket')
                    if snap['frame'] < scene['frames'] and not any(
                        item.get('prop') == prop and item['scene'] == scene['id']
                        and item['actor'] == actor and item.get('hand') == hand for item in missing
                    ):
                        missing.append(dict(finding, hand=hand))
    return rigs, cues, missing
