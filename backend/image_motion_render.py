"""CPU cutout renderer with bounded region deformation and streamed FFmpeg output."""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
import wave

import cv2
import numpy as np
from PIL import Image

from cinematic_media_qc import inspect_shot, probe
from comic_motion import ease, speech_envelope
from facebook_eye_blink import EyeBlink
from facebook_lip_contour import LipContour
from image_motion_scene import Actor, Element, Scene, pixels
from image_motion_timeline import FPS, Timeline, as_motion
from scene_motion_executor import sample_track
from scene_understanding import segment_object

AUDIO_RATE = 24000


class RenderCancelled(Exception):
    pass


def rgba_cutout(base: np.ndarray, mask: np.ndarray) -> np.ndarray:
    # RGB is premultiplied so interpolation cannot leak colors at layer edges.
    return np.dstack((base * mask[..., None], 255 * mask))


@dataclass
class Field:
    rows: slice
    cols: slice
    weight: np.ndarray
    dx: np.ndarray
    dy: np.ndarray

    @classmethod
    def around(cls, point, radius, shape):
        x, y = point
        rx, ry = max(3, radius[0]), max(3, radius[1])
        height, width = shape[:2]
        left, right = max(0, int(x - rx)), min(width, math.ceil(x + rx) + 1)
        top, bottom = max(0, int(y - ry)), min(height, math.ceil(y + ry) + 1)
        rows, cols = slice(top, bottom), slice(left, right)
        yy, xx = np.mgrid[rows, cols].astype(np.float32)
        dx, dy = xx - x, yy - y
        weight = np.maximum(0, 1 - (dx / rx) ** 2 - (dy / ry) ** 2) ** 2
        return cls(rows, cols, weight, dx, dy)

    def apply(self, maps, *, x=0., y=0., rotation=0., pivot=None, stretch=0., spread=0.):
        if pivot is None:
            dx, dy = self.dx, self.dy
        else:
            dx, dy = self.dx + pivot[0], self.dy + pivot[1]
        maps[0][self.rows, self.cols] += self.weight * (-x + rotation * dy + spread * self.dx)
        maps[1][self.rows, self.cols] += self.weight * (-y - rotation * dx - stretch * self.dy)


@dataclass
class Layer:
    region: Actor | Element
    box: tuple[int, int, int, int]
    crop: np.ndarray
    mask: np.ndarray
    grid: tuple[np.ndarray, np.ndarray]
    edge: np.ndarray
    fields: dict[str, Field]
    eyes: dict[str, EyeBlink]
    lip: LipContour | None
    mouth_closure: EyeBlink | None
    points: dict
    scale: float
    direction: tuple[float, float]


def actor_mask(image, actor):
    mask = segment_object(image, pixels(actor.bbox, image), iterations=2)
    if mask is not None:
        height, width = image.shape[:2]
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        head = actor.anchors.get("head")
        component = labels[min(height - 1, int(head[1] * height)),
                           min(width - 1, int(head[0] * width))] if head else 0
        if not component and len(stats) > 1:
            component = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        if component and stats[component, cv2.CC_STAT_AREA] >= 50:
            return np.uint8(labels == component)
    return None


def region_mask(image, region, notes, *, detect=True):
    h, w = image.shape[:2]
    if region.mask or region.mask_parts:
        result = np.zeros((h, w), np.uint8)
        for points in ([region.mask] if region.mask else []) + region.mask_parts:
            cv2.fillPoly(result, [np.rint(np.asarray(points) * (w, h)).astype(np.int32)], 1)
        return result, True
    if isinstance(region, Actor):
        found = actor_mask(image, region) if detect else None
        if found is not None:
            return found, False
        notes.append(f"{region.label}: mask otomatis gagal. Gerak dibatasi di dalam area. Koreksi dengan poligon.")
    x, y, width, height = pixels(region.bbox, image)
    mask = np.zeros((h, w), np.uint8)
    if isinstance(region, Actor):
        mask[y:y + height, x:x + width] = 1
    else:
        cv2.ellipse(mask, (x + width // 2, y + height // 2),
                    (width // 2, height // 2), 0, 0, 360, 1, -1)
    return mask, False


def target_direction(actor, targets):
    target = targets.get(actor.target)
    if target is None:
        return (1., 0.)
    origin = actor.anchors.get("hand_r") or actor.anchors.get("hand_l") or actor.anchors.get("head")
    if origin is None:
        origin = ((actor.bbox[0] + actor.bbox[2]) / 2, (actor.bbox[1] + actor.bbox[3]) / 2)
    cx = (target.bbox[0] + target.bbox[2]) / 2
    cy = (target.bbox[1] + target.bbox[3]) / 2
    length = math.hypot(cx - origin[0], cy - origin[1])
    return ((cx - origin[0]) / length, (cy - origin[1]) / length) if length > .001 else (0., 0.)


def prepare_layer(image, region, mask, targets, notes):
    h, w = image.shape[:2]
    x, y, width, height = cv2.boundingRect(mask)
    left, top = max(0, x - 14), max(0, y - 14)
    right, bottom = min(w, x + width + 14), min(h, y + height + 14)
    crop = image[top:bottom, left:right]
    mask = mask[top:bottom, left:right]
    rows, cols = np.indices(mask.shape, dtype=np.float32)
    points = {}
    fields, eyes = {}, {}
    lip = mouth_closure = None
    scale = min(1.5, max(.24, height / 370))
    if isinstance(region, Actor):
        for name, (px, py) in region.anchors.items():
            sx, sy = min(w - 1, round(px * w)), min(h - 1, round(py * h))
            ax, ay = sx - left, sy - top
            if 0 <= ay < mask.shape[0] and 0 <= ax < mask.shape[1] and mask[ay, ax]:
                points[name] = ax, ay
            else:
                notes.append(f"{region.label}: titik {name} berada di luar mask.")
        eye_centers = [points[name] for name in ("eye_l", "eye_r") if name in points]
        eye_span = math.dist(*eye_centers) if len(eye_centers) == 2 else max(10, min(width * .28, 42))
        scale = min(1.4, max(.28, eye_span / 51))
        pil = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
        if not region.mask and not region.mask_parts:
            # A head-only estimate can safely animate the face. Hands require
            # visible, separately confirmed anchors.
            points.setdefault("torso", (cols.shape[1] / 2, min(rows.shape[0] - 1, y - top + .74 * height)))
        for name, point in points.items():
            radii = {"head": (eye_span * 1.6, eye_span * 1.75),
                     "torso": (width * .51, height * .48),
                     "mouth": (eye_span * .54, eye_span * .38)}
            part = name.split("_")[0]
            radius = radii.get(name) or {
                "brow": (.36 * eye_span, .18 * eye_span),
                "shoulder": (32 * scale, 38 * scale), "elbow": (32 * scale, 24 * scale),
                "hand": (27 * scale, 23 * scale), "finger": (14 * scale, 17 * scale),
            }.get(part)
            if radius:
                fields[name] = Field.around(point, radius, crop.shape)
            if part != "eye":
                continue
            eye_scale = max(4, eye_span * .25)
            px, py = point
            bounds = ((px - eye_scale) / pil.width, (py - eye_scale * .76) / pil.height,
                      (px + eye_scale) / pil.width, (py + eye_scale * .84) / pil.height)
            try:
                eyes[name] = EyeBlink(pil, [round(min(1, max(0, edge)) * 1000) for edge in bounds])
            except ValueError:
                notes.append(f"{region.label}: bukaan {name} tidak cukup jelas untuk kedipan atau lirikan.")
        if "mouth" in points:
            mx, my = points["mouth"]
            extent = max(5., eye_span * .46)
            bounds = (mx - extent, my - extent * .6, mx + extent, my + extent * .65)
            mouth_box = [round(min(1, max(0, edge / size)) * 1000)
                         for edge, size in zip(bounds, (pil.width, pil.height, pil.width, pil.height))]
            try:
                lip = LipContour(pil, mouth_box)
            except ValueError:
                pass
            try:
                skin_top = max(0, round(my - extent * .85))
                skin_bottom = max(skin_top + 1, round(my - extent * .43))
                skin_left = max(0, round(mx - extent * .72))
                skin_right = min(pil.width, round(mx + extent * .72))
                cheeks = np.asarray(pil.crop((skin_left, skin_top, skin_right, skin_bottom))).reshape(-1, 3)
                skin = np.percentile(cheeks, 65, axis=0) if cheeks.size else None
                mouth_closure = EyeBlink(pil, mouth_box, skin)
            except ValueError:
                pass
        if region.action in {"gesture", "point", "touch", "type"} and not any(
                name.startswith(("hand_", "finger_")) for name in fields):
            notes.append(f"{region.label}: tambahkan titik tangan atau ujung jari yang terlihat untuk aksi ini.")
        direction = target_direction(region, targets)
    else:
        direction = (1., 0.)
        fields["element"] = Field.around((mask.shape[1] / 2, mask.shape[0] / 2),
                                        (max(2, width / 2), max(2, height / 2)), crop.shape)
    edge = np.minimum(1., cv2.distanceTransform(mask, cv2.DIST_L2, 3) / 8)
    return Layer(region, (left, top, right, bottom), crop, mask, (cols, rows), edge, fields, eyes, lip, mouth_closure,
                 points, scale, direction)


def cached_actor_masks(image, actors, path):
    if not actors:
        return {}
    geometry = [(actor.id, actor.bbox, actor.anchors.get("head")) for actor in actors]
    signature = hashlib.sha256(b"subject-mask-v1" + image.tobytes()
                               + json.dumps(geometry).encode()).hexdigest()
    if path is not None and path.is_file():
        try:
            with np.load(path, allow_pickle=False) as cache:
                if cache["signature"].item() == signature:
                    return {actor.id: cache.get(f"mask_{actor.id}") for actor in actors}
        except (OSError, KeyError, ValueError):
            pass
    result = {actor.id: actor_mask(image, actor) for actor in actors}
    if path is not None:
        try:
            with tempfile.TemporaryDirectory(prefix=".mask-", dir=path.parent) as temporary:
                target = Path(temporary) / "masks.npz"
                np.savez_compressed(target, signature=signature, **{f"mask_{actor_id}": mask
                                    for actor_id, mask in result.items() if mask is not None})
                target.replace(path)
        except OSError:
            pass
    return result


def prepare_layers(image: np.ndarray, scene: Scene, mask_cache=None):
    notes = list(scene.notes)
    occupied = np.zeros(image.shape[:2], np.uint8)
    reconstructed = np.zeros_like(occupied)
    targets = {region.id: region for region in [*scene.actors, *scene.elements]}
    regions = [actor for actor in scene.actors if actor.enabled]
    automatic = cached_actor_masks(image, [actor for actor in regions if not actor.mask and not actor.mask_parts], mask_cache)
    regions.extend(element for element in scene.elements if element.effect != "static")
    layers = []
    # Assign overlapping pixels to the nearest confirmed layer. Static props
    # with a polygon act as foreground holdouts (e.g. a monitor edge).
    holdout = np.zeros_like(occupied)
    for prop in scene.elements:
        if prop.effect == "static" and (prop.mask or prop.mask_parts):
            mask, _ = region_mask(image, prop, notes)
            holdout |= mask
    for region in sorted(regions, key=lambda item: item.depth, reverse=True):
        if region.id in automatic and automatic[region.id] is not None:
            # An automatic silhouette can include shelving or an occluding
            # prop. Keep that boundary in place until a polygon confirms it.
            mask, isolated = automatic[region.id].copy(), False
        else:
            mask, isolated = region_mask(image, region, notes, detect=region.id not in automatic)
        mask &= 1 - occupied
        if isinstance(region, Actor):
            mask &= 1 - holdout
        if not mask.any():
            notes.append(f"{region.label}: area tertutup lapisan lain.")
            continue
        layer = prepare_layer(image, region, mask, targets, notes)
        occupied |= mask
        if isolated and (isinstance(region, Actor) or region.effect == "move"):
            reconstructed |= mask
        layers.append((layer, isolated))
    background = image.copy()
    if reconstructed.any() and np.any(reconstructed == 0):
        # Only the thin strips revealed by motion will be visible. Build the
        # backing plate once at half resolution, then retain the original
        # pixels everywhere outside cutouts.
        h, w = image.shape[:2]
        size = (max(2, w // 2), max(2, h // 2))
        small_mask = cv2.dilate(cv2.resize(reconstructed, size, interpolation=cv2.INTER_AREA),
                                np.ones((3, 3), np.uint8))
        small = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        restored = cv2.inpaint(small, small_mask, 3, cv2.INPAINT_TELEA)
        background[reconstructed != 0] = cv2.resize(restored, (w, h))[reconstructed != 0]
    return background, list(reversed(layers)), list(dict.fromkeys(notes))


def apply_actor(layer, values, maps, crop):
    scale = layer.scale
    fields, points = layer.fields, layer.points
    vx, vy = layer.direction
    eye_x = max(-1., min(1., values.get("eyes.gaze_x", 0.)))
    eye_y = max(-1., min(1., values.get("eyes.gaze_y", 0.)))
    blink = max(0., values.get("eyes.blink", 0.))
    gaze = (eye_x * vx * 4.0 * scale, (eye_y + eye_x * vy * .35) * 3.5 * scale)
    if blink > .01 or max(map(abs, gaze)) > .08:
        for eye in layer.eyes.values():
            x0, y0, x1, y1 = eye.region
            patch = cv2.cvtColor(np.asarray(eye.patch(blink, gaze=gaze)), cv2.COLOR_RGB2BGR)
            footprint = np.asarray(eye.footprint) != 0
            crop[y0:y1, x0:x1][footprint] = patch[footprint]
    if "head" in fields:
        head = points["head"]
        neck = points.get("neck", (head[0], head[1] + 32 * scale))
        fields["head"].apply(maps, x=1.8 * scale * eye_x * vx,
                             y=9 * scale * values.get("head.nod", 0.),
                             rotation=.084 * values.get("head.tilt", 0.),
                             pivot=(head[0] - neck[0], head[1] - neck[1]))
    if "torso" in fields:
        fields["torso"].apply(maps, y=-4 * scale * values.get("body.breathe", 0.))
    if "mouth" in fields:
        smile = values.get("face.smile", 0.)
        aperture = values.get("face.mouth", 0.)
        patch = None
        if aperture < -.025 and layer.mouth_closure is not None:
            patch = layer.mouth_closure.patch(min(1., abs(aperture) * 1.5))
            mouth_box = layer.mouth_closure.region
        elif aperture > .025 and layer.lip is not None and layer.mouth_closure is None:
            patch = layer.lip.patch("open", aperture)
            mouth_box = layer.lip.region
        if patch is not None:
            x0, y0, x1, y1 = mouth_box
            target = crop[y0:y1, x0:x1]
            painted = cv2.cvtColor(np.asarray(patch), cv2.COLOR_RGB2BGR)
            if aperture < 0:
                footprint = np.asarray(layer.mouth_closure.footprint) != 0
                target[footprint] = painted[footprint]
            else:
                target[:] = painted
            aperture = 0.
        fields["mouth"].apply(maps, y=-1.5 * scale * smile, spread=-.22 * smile, stretch=.68 * aperture)
    for side in ("l", "r"):
        brow = fields.get(f"brow_{side}")
        if brow is not None:
            brow.apply(maps, y=-4.5 * scale * values.get("face.brow", 0.))
    # A pose with only one confirmed hand still works. Never infer which
    # occluded limb lies behind a prop.
    side = "r" if "hand_r" in fields or "finger_r" in fields else "l"
    reach, tap = values.get("arm.reach", 0.), values.get("hand.tap", 0.)
    for part, gain in (("shoulder", .2), ("elbow", .52), ("hand", 1.), ("finger", .72)):
        field = fields.get(f"{part}_{side}")
        if field is not None:
            # Contact poses use the annotated resting hand position as the
            # point of contact. Negative travel is an approach from that pose.
            distance = reach - 1 if layer.region.action == "touch" else reach
            field.apply(maps, x=9 * vx * distance * scale * gain,
                        y=(7 * vy * distance + (3.8 * tap if part in {"hand", "finger"} else 0)) * scale * gain)


def frame_for(base, layers, tracks, time, intensity, voice=None):
    frame = base.copy()
    for layer, isolated in layers:
        region = layer.region
        values = {track.channel: float(np.clip(sample_track(track, time) * intensity, -1, 1))
                  for track in tracks.get(region.id, ())}
        maps = (layer.grid[0].copy(), layer.grid[1].copy())
        crop = layer.crop.copy()
        if isinstance(region, Actor):
            if voice and voice[0] == region.id:
                values["face.mouth"] = max(values.get("face.mouth", 0), voice[1] * intensity)
            apply_actor(layer, values, maps, crop)
        else:
            amount = values.get("element.effect", 0.)
            field = layer.fields["element"]
            if region.effect in {"light", "fog"}:
                local = crop[field.rows, field.cols]
                local[:] = np.clip(local.astype(np.float32) + 34 * amount * field.weight[..., None], 0, 255)
            elif region.effect == "move":
                maps[0][:] -= amount * 4
                maps[1][:] -= amount * 2
            elif region.effect == "water":
                field.apply(maps, x=2.7 * math.sin(time * 3.1) * amount, y=2 * amount)
            elif region.effect == "foliage":
                field.apply(maps, rotation=.048 * amount, x=3.5 * amount)
        left, top, right, bottom = layer.box
        target = frame[top:bottom, left:right]
        if isolated and (isinstance(region, Actor) or region.effect == "move"):
            moved = cv2.remap(rgba_cutout(crop, layer.mask), *maps, cv2.INTER_LINEAR)
            alpha = moved[..., 3:4].astype(np.float32) / 255
            target[:] = np.rint(target * (1 - alpha) + moved[..., :3]).astype(np.uint8)
        else:
            safe_maps = tuple(original + (moved - original) * layer.edge
                              for original, moved in zip(layer.grid, maps))
            moved = cv2.remap(crop, *safe_maps, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
            target[layer.mask != 0] = moved[layer.mask != 0]
    return frame


def camera_frame(frame, shots, time, duration):
    index = max(i for i, shot in enumerate(shots) if shot.start <= time)
    shot = shots[index]
    end = shots[index + 1].start if index + 1 < len(shots) else duration
    fraction = ease((time - shot.start) / (end - shot.start))
    zoom = shot.zoom + ((shot.end_zoom or shot.zoom) - shot.zoom) * fraction
    if zoom <= 1.0001:
        return frame
    end_x, end_y = shot.end_center or shot.center
    center = [start + (finish - start) * fraction for start, finish in zip(shot.center, (end_x, end_y))]
    h, w = frame.shape[:2]
    margin = .5 / zoom
    cx, cy = (min(1 - margin, max(margin, coordinate)) for coordinate in center)
    transform = np.array([[zoom, 0, (.5 - cx * zoom) * w], [0, zoom, (.5 - cy * zoom) * h]],
                         dtype=np.float32)
    return cv2.warpAffine(frame, transform, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def read_voice(path, seconds):
    raw = subprocess.check_output([
        "ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe",
        "-format_whitelist", "wav,mp3,mov,ogg,aac,flac", "-i", str(path), "-map", "0:a:0",
        "-t", str(seconds), "-ac", "1", "-ar", str(AUDIO_RATE), "-f", "f32le", "pipe:1",
    ], timeout=25)
    return np.frombuffer(raw, dtype=np.float32)


def build_audio(path, duration, voice, sounds, *, music=False, seed=0):
    count = round(duration * AUDIO_RATE)
    mix = np.zeros(count, np.float32)
    if len(voice):
        mix[:min(len(voice), count)] = voice[:count] * .84
    rng = np.random.default_rng(seed)
    for event in sounds:
        offset = round(event.time * AUDIO_RATE)
        length = min(count - offset, AUDIO_RATE // 5)
        if length <= 0:
            continue
        t = np.arange(length) / AUDIO_RATE
        if event.kind == "beep":
            effect = np.sin(t * 2 * np.pi * 1046) * np.exp(-t * 11) * .18
        else:
            frequency = 380 if event.kind == "tap" else 155
            effect = (np.sin(t * 2 * np.pi * frequency) * .23 + rng.uniform(-.19, .19, length)) * np.exp(-t * 72)
        mix[offset:offset + length] += effect * (1 - np.exp(-t * 2500)) * event.strength
    if music:
        for index, start in enumerate(range(0, count, round(.64 * AUDIO_RATE))):
            length = min(count - start, AUDIO_RATE)
            t = np.arange(length) / AUDIO_RATE
            root = (146.83, 174.61, 130.81, 164.81)[index // 4 % 4]
            hz = root * (1, 1.5, 2, 1.25)[index % 4]
            mix[start:start + length] += (.065 * np.sin(2 * np.pi * hz * t)
                + .021 * np.sin(4 * np.pi * hz * t)) * (1 - np.exp(-t * 95)) * np.exp(-t * 4)
    if not len(voice) and (sounds or music):
        peak = max(.02, float(np.abs(mix).max()))
        mix *= min(3.1, .69 / peak)
    tail = min(count, AUDIO_RATE // 16)
    mix[-tail:] *= np.linspace(1., 0., tail)
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, AUDIO_RATE, count, "NONE", "not compressed"))
        audio.writeframes((mix.clip(-.98, .98) * 32767).astype("<i2").tobytes())


def caption_file(path, captions):
    def stamp(value):
        ms = round(value * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"

    path.write_text("\n\n".join(
        f"{i}\n{stamp(caption.start)} --> {stamp(caption.end)}\n"
        + " ".join(caption.text.split()).replace("<", "‹").replace(">", "›").replace("{", "(").replace("}", ")")
        for i, caption in enumerate(captions, 1)
    ) + "\n", encoding="utf-8")


def render(image: Image.Image, scene: Scene, timeline: Timeline, output: Path, *, duration: float,
           size: tuple[int, int], intensity=1., effects=True, music=False, seed=0, audio_path=None,
           progress=lambda _done: None, cancelled=lambda: False, video_only=False, mask_cache=None):
    frame_count = round(duration * FPS)
    duration = frame_count / FPS
    source = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    background, layers, notes = prepare_layers(source, scene, mask_cache)
    tracks = {}
    for track in timeline.tracks:
        tracks.setdefault(track.subject, []).append(as_motion(track))
    height, width = source.shape[:2]
    out_width, out_height = size
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    voice = read_voice(audio_path, duration) if audio_path else np.empty(0, dtype=np.float32)
    levels = (speech_envelope(voice, frame_count, fps=FPS, rate=AUDIO_RATE, smoothing=5)
              if timeline.dialogue else np.zeros(frame_count))
    speakers = [None] * frame_count
    for line in timeline.dialogue:
        for index in range(round(line.start * FPS), min(frame_count, round(line.end * FPS))):
            speakers[index] = line.actor
    with tempfile.TemporaryDirectory(prefix=".render-", dir=output.parent) as temporary:
        work = Path(temporary)
        video = work / "video.mp4"
        args = ["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "2", "-f", "rawvideo",
                "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", str(FPS), "-i", "pipe:0"]
        if not video_only:
            mix = work / "mix.wav"
            build_audio(mix, duration, voice, timeline.sounds if effects else [], music=music, seed=seed)
            args.extend(["-i", mix.name, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac",
                         "-ar", "48000", "-ac", "2", "-b:a", "160k"])
        graph = (f"scale={out_width}:{out_height}:force_original_aspect_ratio=decrease:force_divisible_by=2:out_color_matrix=bt709,"
                 f"pad={out_width}:{out_height}:(ow-iw)/2:(oh-ih)/2:color=0x202329,setsar=1")
        if timeline.captions:
            caption_file(work / "captions.srt", timeline.captions)
            graph += ",subtitles=captions.srt:force_style='FontName=DejaVu Sans,FontSize=16,Outline=2,MarginV=24'"
        args.extend(["-vf", graph, "-c:v", "libx264", "-threads", "3", "-preset", "veryfast",
                     "-crf", "18", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
                     "-colorspace", "bt709", "-movflags", "+faststart", video.name])
        with (work / "ffmpeg.log").open("w+b") as log:
            worker = subprocess.Popen(args, cwd=work, stdin=subprocess.PIPE, stderr=log)
            try:
                for index in range(frame_count):
                    if cancelled():
                        raise RenderCancelled()
                    time = index / FPS
                    active_voice = (speakers[index], levels[index]) if speakers[index] else None
                    frame = frame_for(background, layers, tracks, time, intensity, active_voice)
                    framed = camera_frame(frame, timeline.shots, time, duration)
                    worker.stdin.write(np.ascontiguousarray(framed).tobytes())
                    if index % 12 == 0:
                        progress(round(90 * (index + 1) / frame_count))
                worker.stdin.close()
                if worker.wait(timeout=50):
                    raise BrokenPipeError()
            except BrokenPipeError as exc:
                log.seek(0)
                detail = log.read(1800).decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"FFmpeg gagal mengenkode: {detail}") from exc
            finally:
                if worker.poll() is None:
                    worker.kill()
                    worker.wait()
                if not worker.stdin.closed:
                    try:
                        worker.stdin.close()
                    except BrokenPipeError:
                        pass
        if cancelled():
            raise RenderCancelled()
        progress(92)
        shot_cuts = [math.ceil(shot.start * FPS - 1e-8) for shot in timeline.shots[1:]]
        qc = inspect_shot(video, expected_frames=frame_count, cut_frames=shot_cuts, require_motion=False)
        media = probe(video)["streams"]
        video_stream = next(stream for stream in media if stream["codec_type"] == "video")
        audio = next((stream for stream in media if stream["codec_type"] == "audio"), None)
        if ((qc["width"], qc["height"]) != size or Fraction(video_stream["avg_frame_rate"]) != FPS
                or qc["decoded_frames"] != frame_count or video_stream["codec_name"] != "h264"
                or (not video_only and (audio is None or audio["codec_name"] != "aac"
                    or abs(float(audio["duration"]) - duration) > 2 / FPS))):
            raise RuntimeError("Hasil encode tidak sesuai ukuran, audio, atau durasi timeline.")
        if cancelled():
            raise RenderCancelled()
        video.replace(output)
    qc.update({"notes": notes, "rendered_layers": [layer.region.id for layer, _ in layers],
               "visual_review_required": True, "publication_allowed": False,
               "audio": "speech" if len(voice) else "effects_or_music" if music or effects and timeline.sounds else "silent"})
    return qc
