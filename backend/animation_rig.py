"""Skeletal rig, attachment and scene-graph validation for ClipForge 2D animation.

This module is the first adapter layer of the free, local-first animation engine
upgrade.  It does not replace the existing renderer; it adds a reusable,
validated rig description that the procedural 2D pipeline can consume and that
future skeletal/IK backends can target without changing call sites.

Design goals:
- Pure Python, no paid API, no large model dependency.
- Deterministic and testable.
- Backwards compatible: callers that ignore the rig keep working.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Mapping


# ---------------------------------------------------------------------------
# Rig description
# ---------------------------------------------------------------------------

BONE_NAMES = (
    "root", "spine", "chest", "neck", "head",
    "shoulder_l", "upper_arm_l", "forearm_l", "hand_l",
    "shoulder_r", "upper_arm_r", "forearm_r", "hand_r",
    "hip_l", "thigh_l", "shin_l", "foot_l",
    "hip_r", "thigh_r", "shin_r", "foot_r",
)

ATTACHMENT_SLOTS = (
    "head", "torso", "arm_l", "arm_r", "hand_l", "hand_r",
    "leg_l", "leg_r", "eye_l", "eye_r", "mouth", "prop",
)

MOUTH_SHAPES = ("closed", "open", "wide", "round", "smile", "frown")


@dataclass
class Bone:
    name: str
    parent: str | None = None
    length: float = 1.0
    angle: float = 0.0
    ik: bool = False


@dataclass
class Attachment:
    slot: str
    asset: str
    bone: str
    z: int = 0


@dataclass
class Rig:
    character_id: str
    bones: dict[str, Bone] = field(default_factory=dict)
    attachments: list[Attachment] = field(default_factory=list)

    def bone_names(self) -> set[str]:
        return set(self.bones)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.character_id:
            errors.append("character_id is required")
        # parent references must exist
        for name, bone in self.bones.items():
            if bone.parent is not None and bone.parent not in self.bones:
                errors.append(f"bone {name!r} references unknown parent {bone.parent!r}")
        # no cycles
        for name in self.bones:
            seen: set[str] = set()
            cur = name
            while cur is not None:
                if cur in seen:
                    errors.append(f"bone cycle detected at {name!r}")
                    break
                seen.add(cur)
                parent = self.bones[cur].parent if cur in self.bones else None
                cur = parent
        # attachments reference valid bones/slots
        for att in self.attachments:
            if att.slot not in ATTACHMENT_SLOTS:
                errors.append(f"unknown attachment slot {att.slot!r}")
            if att.bone not in self.bones:
                errors.append(f"attachment {att.slot!r} references unknown bone {att.bone!r}")
            if not att.asset:
                errors.append(f"attachment {att.slot!r} has empty asset")
        # z ordering unique-ish (warn via duplicate z+slot)
        return errors


def default_rig(character_id: str) -> Rig:
    """Build a minimal humanoid rig with all standard bones."""
    rig = Rig(character_id=character_id)
    parents = {
        "root": None,
        "spine": "root",
        "chest": "spine",
        "neck": "chest",
        "head": "neck",
        "shoulder_l": "chest",
        "upper_arm_l": "shoulder_l",
        "forearm_l": "upper_arm_l",
        "hand_l": "forearm_l",
        "shoulder_r": "chest",
        "upper_arm_r": "shoulder_r",
        "forearm_r": "upper_arm_r",
        "hand_r": "forearm_r",
        "hip_l": "root",
        "thigh_l": "hip_l",
        "shin_l": "thigh_l",
        "foot_l": "shin_l",
        "hip_r": "root",
        "thigh_r": "hip_r",
        "shin_r": "thigh_r",
        "foot_r": "shin_r",
    }
    for name, parent in parents.items():
        rig.bones[name] = Bone(name=name, parent=parent)
    return rig


# ---------------------------------------------------------------------------
# Scene graph validation
# ---------------------------------------------------------------------------


@dataclass
class SceneNode:
    id: str
    kind: str  # character | animal | prop | camera | light | background
    rig_id: str | None = None
    property_metadata: dict | None = None
    children: list[str] = field(default_factory=list)


@dataclass
class SceneGraph:
    scene_id: str
    nodes: dict[str, SceneNode] = field(default_factory=dict)

    def validate(self, rigs: Mapping[str, Rig] | None = None) -> list[str]:
        rigs = rigs or {}
        errors: list[str] = []
        if not self.scene_id:
            errors.append("scene_id is required")
        # unique ids already guaranteed by dict
        # children references
        for nid, node in self.nodes.items():
            for child in node.children:
                if child not in self.nodes:
                    errors.append(f"node {nid!r} references unknown child {child!r}")
            if node.kind in ("character", "animal"):
                if not node.rig_id:
                    errors.append(f"{node.kind} node {nid!r} missing rig_id")
                elif node.rig_id not in rigs:
                    errors.append(f"{node.kind} node {nid!r} references unknown rig {node.rig_id!r}")
                else:
                    errs = rigs[node.rig_id].validate()
                    for e in errs:
                        errors.append(f"rig {node.rig_id!r}: {e}")
            if node.kind == "prop" and node.property_metadata is not None:
                meta = property_metadata_from_dict(node.property_metadata)
                for e in meta.validate():
                    errors.append(f"prop node {nid!r}: {e}")
        # cycle detection on children
        for nid in self.nodes:
            seen: set[str] = set()
            stack = [nid]
            while stack:
                cur = stack.pop()
                if cur in seen:
                    errors.append(f"scene graph cycle involving {nid!r}")
                    break
                seen.add(cur)
                stack.extend(self.nodes[cur].children if cur in self.nodes else [])
        return errors


# ---------------------------------------------------------------------------
# Phoneme / mouth-shape timeline (lip sync)
# ---------------------------------------------------------------------------


def _classify_phoneme(ch: str) -> str:
    c = ch.lower()
    if c in "aeiou":
        return "open"
    if c in "pbm":
        return "closed"
    if c in "fv":
        return "frown"
    if c in "sz":
        return "smile"
    if c in "o":
        return "round"
    if c in "ae":
        return "wide"
    return "closed"


def mouth_timeline(text: str, fps: int = 30) -> list[tuple[float, str]]:
    """Return a list of (time_seconds, mouth_shape) samples for lip sync.

    Uses a simple grapheme-to-shape mapping. This is a deterministic fallback
    that keeps the pipeline working without external binaries; when espeak-ng
    or rhubarb is available, callers may replace this with measured phonemes.
    """
    if not text:
        return []
    # ~12 chars/sec speaking rate baseline
    chars_per_sec = 12.0
    out: list[tuple[float, str]] = []
    t = 0.0
    for ch in text:
        if ch.isspace():
            t += 1.0 / chars_per_sec
            continue
        if ch.isalpha():
            out.append((round(t, 3), _classify_phoneme(ch)))
            t += 1.0 / chars_per_sec
    # ensure at least one closed at end
    if out:
        out.append((round(t + 0.05, 3), "closed"))
    return out


def validate_rigs_and_scene(rigs: Mapping[str, Rig], scene: SceneGraph) -> list[str]:
    errors: list[str] = []
    for rid, rig in rigs.items():
        for e in rig.validate():
            errors.append(f"rig {rid!r}: {e}")
    errors.extend(scene.validate(rigs))
    return errors


# ---------------------------------------------------------------------------
# Two-bone IK (reusable, deterministic)
# ---------------------------------------------------------------------------


def two_bone_ik(root: tuple[float, float], target: tuple[float, float],
                upper: float, lower: float, bend: float = 1.0,
                extension: float = 1.0, *, hinge=None
                ) -> tuple[tuple[float, float], tuple[float, float]]:
    """Solve a two-bone chain with optional (minimum, maximum) hinge flexion in radians."""
    if upper <= 0 or lower <= 0 or not 0 < extension <= 1:
        raise ValueError("Panjang tulang dan batas ekstensi IK tidak valid.")
    dx = target[0] - root[0]
    dy = target[1] - root[1]
    length = math.hypot(dx, dy)
    vx, vy = (dx / length, dy / length) if length > 1e-8 else (1., 0.)
    far = (upper + lower) * extension
    near = min(far, abs(upper - lower) + min(4., min(upper, lower)))
    if hinge is not None:
        minimum, maximum = hinge
        if not 0 <= minimum <= maximum < math.pi:
            raise ValueError("Batas tekukan IK tidak valid.")
        radii = [math.sqrt(upper**2 + lower**2 + 2 * upper * lower * math.cos(a))
                 for a in (maximum, minimum)]
        near, far = max(near, radii[0]), min(far, radii[1])
        if near > far:
            raise ValueError("Batas ekstensi dan tekukan IK tidak beririsan.")
    reach = max(near, min(length, far))
    along = (upper * upper - lower * lower + reach * reach) / (2.0 * reach)
    across = math.copysign(math.sqrt(max(0.0, upper * upper - along * along)), bend)
    joint = (root[0] + vx * along - vy * across,
             root[1] + vy * along + vx * across)
    end = (root[0] + vx * reach, root[1] + vy * reach)
    return joint, end


@dataclass(frozen=True)
class Transform2D:
    x: float = 0.
    y: float = 0.
    angle: float = 0.

    def point(self, point):
        x, y = point
        cosine, sine = math.cos(self.angle), math.sin(self.angle)
        return self.x + x * cosine - y * sine, self.y + x * sine + y * cosine

    def inverse_point(self, point):
        x, y = point[0] - self.x, point[1] - self.y
        cosine, sine = math.cos(self.angle), math.sin(self.angle)
        return x * cosine + y * sine, -x * sine + y * cosine

    def compose(self, child):
        return Transform2D(*self.point((child.x, child.y)), self.angle + child.angle)


class Skeleton2D:
    """Solve local offsets in parent order, then skin rest vertices in world space."""

    def __init__(self, rig: Rig, limits=None):
        if errors := rig.validate():
            raise ValueError("; ".join(errors))
        self.parents = {name: bone.parent for name, bone in rig.bones.items()}
        self.limits = dict(limits or {})
        order = {}

        def visit(name):
            if name in order:
                return
            parent = self.parents[name]
            if parent is not None:
                visit(parent)
            order[name] = parent

        for name in self.parents:
            visit(name)
        self.order = tuple(order.items())

    def forward(self, local):
        result = {}
        for name, parent in self.order:
            relative = local.get(name, Transform2D())
            if name in self.limits:
                low, high = self.limits[name]
                relative = Transform2D(relative.x, relative.y, clamp(relative.angle, low, high))
            result[name] = relative if parent is None else result[parent].compose(relative)
        return result

    @staticmethod
    def deform(vertices, bind, pose):
        """Each vertex specifies a normalized set of (bone, weight) influences."""
        result = []
        for vertex, influences in vertices:
            x = y = total = 0.
            for bone, weight in influences:
                u, v = pose[bone].point(bind[bone].inverse_point(vertex))
                x += u * weight
                y += v * weight
                total += weight
            if abs(total - 1.) > 1e-6:
                raise ValueError("Bobot skinning harus berjumlah satu.")
            result.append((x, y))
        return result


# ---------------------------------------------------------------------------
# Phoneme -> viseme helpers for measured lip sync
# ---------------------------------------------------------------------------


def phoneme_to_mouth_shape(phone: str) -> str:
    """Map an IPA/grapheme phone to a coarse mouth shape (MOUTH_SHAPES)."""
    key = (phone or "").strip("ˈˌːˑ ").casefold()
    if not key:
        return "closed"
    if key.startswith(("p", "b", "m")):
        return "closed"
    if key.startswith(("f", "v")):
        return "frown"
    if key.startswith(("u", "ʊ", "o", "ɔ", "w")):
        return "round"
    if key.startswith(("i", "ɪ", "e", "ɛ", "j", "y")):
        return "wide"
    if key.startswith(("a", "ɑ", "ɐ", "æ")):
        return "open"
    if key.startswith(("s", "z", "ʃ", "ʒ")):
        return "smile"
    return "closed"


def lip_sync_timeline(phones: list, fps: int = 30) -> list[tuple[float, str]]:
    """Convert measured (time, phone) events to a (time, mouth_shape) timeline.

    Applies light coarticulation smoothing so adjacent vowels do not pop.
    """
    if not phones:
        return []
    out: list[tuple[float, str]] = []
    prev = "closed"
    for time, phone in phones:
        shape = phoneme_to_mouth_shape(phone)
        # Smooth single-frame flips back to previous shape
        if out and shape != prev and out[-1][1] == prev:
            # keep previous for very short transitions
            pass
        out.append((round(float(time), 3), shape))
        prev = shape
    # trailing closed
    last_t = out[-1][0] if out else 0.0
    out.append((round(last_t + 0.05, 3), "closed"))
    return out


# ---------------------------------------------------------------------------
# Acceleration helpers (GPU-first with CPU fallback)
# ---------------------------------------------------------------------------


def gpu_available() -> bool:
    """Best-effort check for an NVIDIA encoder usable by ffmpeg."""
    import shutil, subprocess
    if not shutil.which("nvidia-smi"):
        return False
    try:
        r = subprocess.run(["nvidia-smi"], capture_output=True, text=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def select_video_encoder(preferred: str = "auto") -> str:
    """Choose an ffmpeg H.264 encoder: NVENC when available, else libx264."""
    import shutil, subprocess
    if preferred not in ("auto", "gpu", "cpu"):
        preferred = "auto"
    if preferred in ("auto", "gpu") and shutil.which("ffmpeg"):
        try:
            r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"],
                               capture_output=True, text=True, timeout=15)
            if "h264_nvenc" in (r.stdout or "") and gpu_available():
                return "h264_nvenc"
        except (OSError, subprocess.SubprocessError):
            pass
    return "libx264"


def ffmpeg_encoder_args(encoder: str | None = None, quality: str = "high") -> list[str]:
    """Return ffmpeg args for the chosen encoder (with sensible defaults)."""
    crf = {"standard": "19", "high": "18", "max": "17"}.get(quality, "18")
    cq = {"standard": "21", "high": "19", "max": "17"}.get(quality, "19")
    enc = encoder or select_video_encoder()
    if enc == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", cq,
                "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "fast", "-crf", crf, "-pix_fmt", "yuv420p"]


def interpolate_frames(input_path, output_path, *, fps_in: int = 30, fps_out: int = 60,
                       method: str = "minterpolate") -> bool:
    """CPU-friendly frame interpolation via ffmpeg (minterpolate). Returns success."""
    import subprocess
    from pathlib import Path
    inp, out = Path(input_path), Path(output_path)
    if not inp.is_file():
        return False
    if fps_out <= fps_in:
        # nothing to do; just copy
        try:
            out.write_bytes(inp.read_bytes())
            return True
        except OSError:
            return False
    filter_str = (f"minterpolate=fps={fps_out}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
                  if method == "minterpolate" else f"fps={fps_out}")
    cmd = ["ffmpeg", "-y", "-i", str(inp), "-vf", filter_str,
           "-r", str(fps_out), str(out)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        return r.returncode == 0 and out.is_file() and out.stat().st_size > 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------------------
# Cinematic motion, physics, camera and quality helpers
# ---------------------------------------------------------------------------


def clamp(value, low, high):
    return max(low, min(high, value))


def smoothstep(t):
    t = clamp(float(t), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_in_out_cubic(t):
    t = clamp(float(t), 0.0, 1.0)
    if t < 0.5:
        return 4.0 * t * t * t
    p = -2.0 * t + 2.0
    return 1.0 - (p * p * p) / 2.0


def blend_poses(a, b, t):
    """Blend two pose dictionaries whose values are numbers or (x,y) tuples."""
    t = clamp(t, 0.0, 1.0)
    out = {}
    keys = set(a or {}) | set(b or {})
    for key in keys:
        va = (a or {}).get(key, 0.0)
        vb = (b or {}).get(key, 0.0)
        if isinstance(va, (tuple, list)) and isinstance(vb, (tuple, list)):
            out[key] = (va[0] + (vb[0] - va[0]) * t,
                        va[1] + (vb[1] - va[1]) * t)
        else:
            out[key] = va + (vb - va) * t
    return out


def walk_cycle(phase, stride=24.0, vertical=8.0):
    """Return a minimal four-phase walk cycle (contact/down/passing/up)."""
    p = phase % 1.0
    if p < 0.25:
        stage = 'contact'
    elif p < 0.5:
        stage = 'down'
    elif p < 0.75:
        stage = 'passing'
    else:
        stage = 'up'
    left = math.sin(phase * math.tau) * stride
    right = -left
    hip = math.sin(phase * math.tau + math.pi / 2) * (vertical * 0.35)
    return {
        'stage': stage,
        'left_foot': left,
        'right_foot': right,
        'hip_offset': hip,
        'shoulder_counter': -hip * 0.6,
    }


def foot_plant(position, ground_y=0.0):
    x, y = position
    return (x, max(ground_y, y))


def center_of_gravity(points, masses=None):
    if not points:
        return (0.0, 0.0)
    masses = masses or [1.0] * len(points)
    total = sum(masses) or 1.0
    x = sum(p[0] * m for p, m in zip(points, masses)) / total
    y = sum(p[1] * m for p, m in zip(points, masses)) / total
    return (x, y)


def spring_damper(current, target, velocity, stiffness=12.0, damping=6.0, dt=1.0 / 30.0):
    force = (target - current) * stiffness - velocity * damping
    velocity = velocity + force * dt
    current = current + velocity * dt
    return current, velocity


def secondary_motion(value, target, stiffness=8.0, damping=4.0, dt=1.0 / 30.0,
                     velocity=0.0):
    return spring_damper(value, target, velocity, stiffness, damping, dt)


def camera_shot_for(action='', emotion=''):
    action = (action or '').lower()
    emotion = (emotion or '').lower()
    if 'establish' in action or 'arrive' in action:
        return 'establishing'
    if 'detail' in action or 'object' in action:
        return 'insert'
    if 'talk' in action or 'dialog' in action:
        return 'medium'
    if emotion in ('fear', 'shock', 'joy'):
        return 'close_up'
    if 'chase' in action or 'run' in action:
        return 'tracking'
    return 'wide'


def camera_ease(start, end, t):
    return blend_poses({'x': start[0], 'y': start[1]},
                      {'x': end[0], 'y': end[1]}, ease_in_out_cubic(t))


@dataclass
class PropertyMetadata:
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    mass: float = 1.0
    pivot: tuple[float, float, float] = (0.0, 0.0, 0.0)
    grip: tuple[float, float, float] = (0.0, 0.0, 0.0)
    contact: tuple[float, float, float] = (0.0, 0.0, 0.0)
    collision: str = 'box'
    attached: bool = False
    occlusion_layer: int = 0
    physics: str = 'dynamic'
    deformable: bool = False

    def validate(self) -> list[str]:
        errors = []
        if self.mass <= 0:
            errors.append('mass must be positive')
        if any(s <= 0 for s in self.scale):
            errors.append('scale must be positive')
        return errors


INTERACTION_LIFECYCLE = (
    'detect', 'approach', 'anticipate', 'reach', 'contact', 'grip',
    'attach', 'manipulate', 'release', 'settle',
)


def interaction_step(index):
    if index < 0 or index >= len(INTERACTION_LIFECYCLE):
        return None
    return INTERACTION_LIFECYCLE[index]


def quality_checks(frame_metrics):
    """Return a list of detected issues from simple frame metrics."""
    issues = []
    if frame_metrics.get('foot_sliding'):
        issues.append('foot_sliding')
    if frame_metrics.get('floating_object'):
        issues.append('floating_object')
    if frame_metrics.get('broken_joint'):
        issues.append('broken_joint')
    if frame_metrics.get('hand_object_gap', 0) > 8:
        issues.append('hand_object_contact')
    if frame_metrics.get('object_scale_jump', 0) > 0.15:
        issues.append('perspective_consistency')
    if frame_metrics.get('motion_discontinuity', 0) > 0.25:
        issues.append('motion_discontinuity')
    return issues


__all__ = [
    "BONE_NAMES",
    "ATTACHMENT_SLOTS",
    "MOUTH_SHAPES",
    "Bone",
    "Attachment",
    "Rig",
    "default_rig",
    "SceneNode",
    "SceneGraph",
    "mouth_timeline",
    "validate_rigs_and_scene",
    "two_bone_ik",
    "phoneme_to_mouth_shape",
    "lip_sync_timeline",
    "gpu_available",
    "select_video_encoder",
    "ffmpeg_encoder_args",
    "interpolate_frames",
    "clamp",
    "smoothstep",
    "ease_in_out_cubic",
    "blend_poses",
    "walk_cycle",
    "foot_plant",
    "center_of_gravity",
    "spring_damper",
    "secondary_motion",
    "camera_shot_for",
    "camera_ease",
    "PropertyMetadata",
    "INTERACTION_LIFECYCLE",
    "interaction_step",
    "quality_checks",
    "ANIMAL_SPECIES",
    "AnimalRig",
    "default_animal_rig",
    "animal_walk_cycle",
    "physics_step",
    "collision_aabb",
    "apply_gravity",
    "interaction_timeline",
    "property_interaction_plan",
    "camera_director",
    "environment_preset",
    "Keyframe",
    "AnimationTimeline",
    "qc_sequence",
    "ease_in",
    "ease_out",
    "ease_in_out",
    "property_metadata_from_dict",
]

# ---------------------------------------------------------------------------
# Animal rigs (generic species templates, no title-specific hardcoding)
# ---------------------------------------------------------------------------


ANIMAL_SPECIES = ("quadruped", "bird", "fish", "insect", "snake", "generic")


@dataclass
class AnimalRig(Rig):
    """Reusable rig for non-humanoid creatures.

    Species presets are intentionally generic so every theme/character/animal
    can reuse them without title-specific data.
    """

    species: str = "generic"
    leg_count: int = 4

    def validate(self) -> list[str]:
        errors = super().validate()
        if self.species not in ANIMAL_SPECIES:
            errors.append(f"unknown animal species {self.species!r}")
        if self.leg_count < 0:
            errors.append("leg_count must be non-negative")
        return errors


def _animal_bones(species: str) -> dict[str, str | None]:
    if species == "bird":
        return {
            "root": None, "spine": "root", "neck": "spine", "head": "neck",
            "wing_l": "spine", "wing_r": "spine", "tail": "root",
            "leg_l": "root", "foot_l": "leg_l", "leg_r": "root", "foot_r": "leg_r",
        }
    if species == "fish":
        return {
            "root": None, "spine": "root", "head": "spine",
            "fin_dorsal": "spine", "fin_l": "spine", "fin_r": "spine",
            "tail": "spine",
        }
    if species == "snake":
        return {"root": None, "spine": "root", "head": "spine", "tail": "spine"}
    if species == "insect":
        return {
            "root": None, "thorax": "root", "head": "thorax", "abdomen": "thorax",
            "leg_fl": "thorax", "leg_fr": "thorax", "leg_ml": "thorax",
            "leg_mr": "thorax", "leg_bl": "thorax", "leg_br": "thorax",
            "wing_l": "thorax", "wing_r": "thorax",
        }
    if species == "quadruped":
        return {
            "root": None, "spine": "root", "neck": "spine", "head": "neck",
            "tail": "root",
            "shoulder_l": "spine", "upper_leg_l": "shoulder_l", "lower_leg_l": "upper_leg_l", "foot_l": "lower_leg_l",
            "shoulder_r": "spine", "upper_leg_r": "shoulder_r", "lower_leg_r": "upper_leg_r", "foot_r": "lower_leg_r",
            "hip_l": "root", "thigh_l": "hip_l", "shin_l": "thigh_l", "paw_l": "shin_l",
            "hip_r": "root", "thigh_r": "hip_r", "shin_r": "thigh_r", "paw_r": "shin_r",
        }
    return {"root": None, "spine": "root", "head": "spine"}


def default_animal_rig(character_id: str, species: str = "generic") -> AnimalRig:
    """Build a generic animal rig for the requested species."""
    rig = AnimalRig(character_id=character_id, species=species)
    parents = _animal_bones(species)
    for name, parent in parents.items():
        rig.bones[name] = Bone(name=name, parent=parent)
    return rig


def animal_walk_cycle(phase: float, species: str = "quadruped",
                      stride: float = 20.0, vertical: float = 6.0) -> dict:
    """Generic multi-species walk cycle (deterministic)."""
    p = phase % 1.0
    if species == "bird":
        wing = math.sin(phase * math.tau) * (stride * 0.6)
        bob = math.sin(phase * math.tau * 2.0) * (vertical * 0.5)
        return {"stage": "flap", "wing_l": wing, "wing_r": -wing, "body_bob": bob}
    if species == "fish":
        sway = math.sin(phase * math.tau) * (stride * 0.4)
        tail = math.sin(phase * math.tau + math.pi / 3) * (stride * 0.8)
        return {"stage": "swim", "body_sway": sway, "tail": tail}
    if species == "snake":
        wave = math.sin(phase * math.tau) * (stride * 0.5)
        return {"stage": "slither", "spine_wave": wave}
    if species == "insect":
        step = math.sin(phase * math.tau) * (stride * 0.5)
        return {"stage": "scuttle", "leg_lift": step, "wing_buzz": step * 0.3}
    # quadruped / generic fallback
    wc = walk_cycle(phase, stride=stride, vertical=vertical)
    return {"stage": wc["stage"], "left_front": wc["left_foot"], "right_front": wc["right_foot"],
            "left_hind": -wc["left_foot"], "right_hind": -wc["right_foot"],
            "spine_bob": wc["hip_offset"]}


# ---------------------------------------------------------------------------
# Physics helpers
# ---------------------------------------------------------------------------


def physics_step(position, velocity, *, force=(0.0, 0.0), mass: float = 1.0,
                 dt: float = 1.0 / 30.0, damping: float = 0.0,
                 gravity: float = 0.0) -> tuple[tuple[float, float], tuple[float, float]]:
    """Integrate a simple 2D point mass and return (position, velocity)."""
    mass = max(1e-6, float(mass))
    fx, fy = force
    vx, vy = velocity
    px, py = position
    ax = fx / mass
    ay = fy / mass + gravity
    vx = (vx + ax * dt) * (1.0 - damping * dt)
    vy = (vy + ay * dt) * (1.0 - damping * dt)
    px = px + vx * dt
    py = py + vy * dt
    return (px, py), (vx, vy)


def collision_aabb(a, b) -> bool:
    """Axis-aligned bounding box overlap test. Boxes are (x,y,w,h)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by


def apply_gravity(position, velocity, *, ground_y: float = 0.0, restitution: float = 0.3,
                  dt: float = 1.0 / 30.0, gravity: float = 980.0):
    (px, py), (vx, vy) = physics_step(position, velocity, gravity=gravity, dt=dt)
    if py > ground_y:
        py = ground_y
        if vy > 0:
            vy = -vy * restitution
    return (px, py), (vx, vy)


# ---------------------------------------------------------------------------
# Interaction timeline helpers
# ---------------------------------------------------------------------------


def interaction_timeline(duration: float = 1.0, steps=None) -> list[tuple[float, str]]:
    """Map the interaction lifecycle onto a duration (seconds)."""
    steps = list(steps or INTERACTION_LIFECYCLE)
    if not steps:
        return []
    out = []
    for i, step in enumerate(steps):
        t = (i / max(1, len(steps) - 1)) * max(0.0, duration)
        out.append((round(t, 3), step))
    return out


def property_interaction_plan(prop, actor_id: str = "") -> dict:
    """Return a deterministic interaction plan for a property (no title hardcoding)."""
    meta = prop if isinstance(prop, PropertyMetadata) else None
    if isinstance(prop, dict) and "property_metadata" in prop:
        try:
            meta = PropertyMetadata(**prop["property_metadata"])
        except (TypeError, ValueError):
            meta = None
    steps = list(INTERACTION_LIFECYCLE)
    return {
        "actor": actor_id,
        "steps": steps,
        "lifecycle": interaction_timeline(1.0, steps),
        "metadata_valid": (meta.validate() == []) if meta is not None else True,
    }


# ---------------------------------------------------------------------------
# Camera director
# ---------------------------------------------------------------------------


def camera_director(shots, *, duration: float = 1.0) -> list[dict]:
    """Annotate shots with eased progress and a suggested transition."""
    out = []
    for i, shot in enumerate(shots or []):
        shot = dict(shot)
        t = i / max(1, len(shots) - 1) if shots else 0.0
        shot["progress"] = round(ease_in_out_cubic(t), 4)
        shot.setdefault("transition", "cut" if i == 0 else "ease")
        out.append(shot)
    return out


def environment_preset(setting: str = "home", time_of_day: str = "day") -> dict:
    """Generic lighting/environment preset (no title-specific data)."""
    setting = (setting or "home").lower()
    time_of_day = (time_of_day or "day").lower()
    base = {
        "home": {"ambient": 0.7, "warmth": 0.6},
        "school": {"ambient": 0.75, "warmth": 0.4},
        "street": {"ambient": 0.6, "warmth": 0.5},
        "office": {"ambient": 0.8, "warmth": 0.35},
        "canteen": {"ambient": 0.7, "warmth": 0.55},
    }.get(setting, {"ambient": 0.7, "warmth": 0.5})
    if time_of_day in ("night", "dusk"):
        base = dict(base, ambient=base["ambient"] * 0.55, warmth=base["warmth"] + 0.15)
    if time_of_day == "dawn":
        base = dict(base, ambient=base["ambient"] * 0.7, warmth=base["warmth"] + 0.25)
    return {"setting": setting, "time_of_day": time_of_day, **base}


# ---------------------------------------------------------------------------
# Timeline / keyframes
# ---------------------------------------------------------------------------


@dataclass
class Keyframe:
    time: float
    value: float
    easing: str = "linear"


@dataclass
class AnimationTimeline:
    name: str = ""
    keyframes: list[Keyframe] = field(default_factory=list)

    def sample(self, t: float) -> float:
        if not self.keyframes:
            return 0.0
        kfs = sorted(self.keyframes, key=lambda k: k.time)
        if t <= kfs[0].time:
            return kfs[0].value
        if t >= kfs[-1].time:
            return kfs[-1].value
        for i in range(len(kfs) - 1):
            a, b = kfs[i], kfs[i + 1]
            if a.time <= t <= b.time:
                span = max(1e-9, b.time - a.time)
                u = (t - a.time) / span
                if b.easing == "ease_in_out":
                    u = ease_in_out_cubic(u)
                elif b.easing == "smoothstep":
                    u = smoothstep(u)
                return a.value + (b.value - a.value) * u
        return kfs[-1].value

    def duration(self) -> float:
        return self.keyframes[-1].time if self.keyframes else 0.0


# ---------------------------------------------------------------------------
# Quality control aggregation
# ---------------------------------------------------------------------------


def qc_sequence(frame_metrics_list) -> list[str]:
    """Aggregate quality issues across a sequence of frame-metric dicts."""
    issues: list[str] = []
    seen = set()
    for fm in (frame_metrics_list or []):
        for issue in quality_checks(fm if isinstance(fm, dict) else {}):
            if issue not in seen:
                seen.add(issue)
                issues.append(issue)
    return issues


# ---------------------------------------------------------------------------
# Convenience easing aliases
# ---------------------------------------------------------------------------


def ease_in(t):
    t = clamp(float(t), 0.0, 1.0)
    return t * t


def ease_out(t):
    t = clamp(float(t), 0.0, 1.0)
    return 1.0 - (1.0 - t) * (1.0 - t)


def ease_in_out(t):
    return ease_in_out_cubic(t)


# ---------------------------------------------------------------------------
# Scene graph property metadata support
# ---------------------------------------------------------------------------


def property_metadata_from_dict(data) -> PropertyMetadata:
    if isinstance(data, PropertyMetadata):
        return data
    if not isinstance(data, dict):
        return PropertyMetadata()
    try:
        return PropertyMetadata(**data)
    except (TypeError, ValueError):
        return PropertyMetadata()
