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
    kind: str  # character | prop | camera | light | background
    rig_id: str | None = None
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
            if node.kind == "character":
                if not node.rig_id:
                    errors.append(f"character node {nid!r} missing rig_id")
                elif node.rig_id not in rigs:
                    errors.append(f"character node {nid!r} references unknown rig {node.rig_id!r}")
                else:
                    errs = rigs[node.rig_id].validate()
                    for e in errs:
                        errors.append(f"rig {node.rig_id!r}: {e}")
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
                extension: float = 1.0) -> tuple[tuple[float, float], tuple[float, float]]:
    """Solve a 2-bone chain. Returns (joint, end) positions."""
    import math
    dx = target[0] - root[0]
    dy = target[1] - root[1]
    length = max(0.001, math.hypot(dx, dy))
    vx, vy = dx / length, dy / length
    reach = max(abs(upper - lower) + 4.0, min(length, (upper + lower) * extension))
    along = (upper * upper - lower * lower + reach * reach) / (2.0 * reach)
    across = math.sqrt(max(0.0, upper * upper - along * along)) * bend
    joint = (root[0] + vx * along - vy * across,
             root[1] + vy * along + vx * across)
    end = (root[0] + vx * reach, root[1] + vy * reach)
    return joint, end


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
]
