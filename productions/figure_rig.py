"""Orthographic figure construction for vector productions. Positive Z faces the camera."""
from dataclasses import dataclass
from math import acos, dist, hypot, sin, pi, sqrt


@dataclass(frozen=True)
class ArmPose:
    elbow: tuple[float, float]
    elbow_z: float
    wrist_z: float
    flexion: float


@dataclass(frozen=True)
class ArmRig:
    upper: float
    lower: float

    def solve(self, shoulder, wrist, rest_elbow, rest_wrist, *, lift=0., pole=None, depth=0., arc=0.):
        """Lift a hand out of the table plane without changing the bone lengths.

        At rest both links project towards the viewer. During a reach, intersect
        the two bone spheres and select a point on their circle with a pole.
        Unlike a signed planar bend this also works when the forearm crosses
        the upper arm in projection. Pole and depth are relative to the shoulder.
        """
        def projected_depth(length, start, end):
            span = dist(start, end)
            if span > length:
                raise ValueError(f'Projected limb {span:.2f} exceeds bone length {length}')
            return sqrt(length**2 - span**2)

        if not 0 <= lift <= 1 or (lift and pole is None):
            raise ValueError('A reach requires a pole and a weight in [0, 1]')
        sx, sy = shoulder
        ez = projected_depth(self.upper, shoulder, rest_elbow)
        wz = ez + projected_depth(self.lower, rest_elbow, rest_wrist)
        wz += lift * (depth - wz) + arc * sin(pi * lift)
        delta = (wrist[0]-sx, wrist[1]-sy, wz)
        span = hypot(*delta)
        if not abs(self.upper-self.lower) < span < self.upper+self.lower:
            raise ValueError('Wrist is outside the reachable arm volume')
        axis = tuple(x / span for x in delta)
        guide = (rest_elbow[0]-sx, rest_elbow[1]-sy, ez)
        if lift:
            guide = tuple(a + lift*(b-a) for a, b in zip(guide, pole, strict=True))
        axial = sum(a*b for a, b in zip(guide, axis))
        radial = tuple(a - axial*b for a, b in zip(guide, axis))
        if hypot(*radial) < 1e-6:
            raise ValueError('Elbow pole is parallel to the reach')
        along = (self.upper**2 - self.lower**2 + span**2) / (2*span)
        radius = sqrt(max(0., self.upper**2 - along**2))
        x, y, z = (along*a + radius*b/hypot(*radial) for a, b in zip(axis, radial))
        angle = acos((span**2 - self.upper**2 - self.lower**2) / (2*self.upper*self.lower))
        return ArmPose((sx+x, sy+y), z, wz, angle)
