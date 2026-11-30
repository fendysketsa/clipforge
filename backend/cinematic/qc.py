"""AI quality control: measured checks, critical gates, no fabricated scores."""
from __future__ import annotations

from dataclasses import dataclass, field

from .schema import Storyboard

TARGET = 85.0


@dataclass
class QCReport:
    score: float
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    critical: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def json(self) -> dict:
        return dict(score=round(self.score, 1), passed=self.passed,
                    checks=self.checks, critical=self.critical, notes=self.notes)


def validate(storyboard: Storyboard) -> QCReport:
    checks: dict[str, bool] = {}
    critical: list[str] = []
    scenes = storyboard.scenes

    checks['schema'] = True
    checks['hook'] = bool(storyboard.hook.strip()) and scenes[0].scene_id == 1
    if not checks['hook']:
        critical.append('Hook atau adegan pembuka hilang')

    angles = {scene.camera_angle for scene in scenes}
    checks['camera_variety'] = len(angles) >= 2
    movements = {scene.camera_movement for scene in scenes}
    checks['camera_motion'] = len(movements) >= 2

    checks['articulated_actions'] = all(
        len(scene.action_keyframes) >= 2 and any(frame.action != 'idle' for frame in scene.action_keyframes)
        for scene in scenes)
    if not checks['articulated_actions']:
        critical.append('Adegan hanya berisi aksi statis')

    checks['object_interaction'] = all(bool(scene.object_interaction.strip()) for scene in scenes)
    checks['continuity'] = (len({scene.continuity_state for scene in scenes}) == len(scenes)
                            and [scene.scene_id for scene in scenes] == list(range(1, len(scenes) + 1)))
    if not checks['continuity']:
        critical.append('Continuity state tidak unik atau urutan adegan rusak')

    seeds = [item.identity_seed for item in storyboard.characters]
    checks['character_consistency'] = len(set(seeds)) == len(seeds) and all(
        set(scene.character_reference) <= {item.id for item in storyboard.characters} for scene in scenes)
    if not checks['character_consistency']:
        critical.append('Referensi atau identitas karakter tidak konsisten')

    checks['subtitle_sync'] = all(
        0.8 <= len(scene.narration.split()) / max(1.0, scene.duration) <= 4.5 for scene in scenes)
    checks['narration_alignment'] = all(
        bool(scene.narration.strip()) and bool(scene.body_action.strip()) for scene in scenes)
    checks['ending'] = bool(storyboard.ending.strip()) and scenes[-1].camera_movement in {'dolly_out', 'static'}
    checks['factual_basis'] = bool(storyboard.factual_basis.strip())
    checks['platform_safe'] = all(len(scene.narration) < 600 for scene in scenes)

    weights = dict(schema=2, hook=12, camera_variety=8, camera_motion=6, articulated_actions=18,
                   object_interaction=8, continuity=10, character_consistency=12,
                   subtitle_sync=8, narration_alignment=8, ending=6, factual_basis=2,
                   platform_safe=2)
    score = min(100.0, float(sum(weights[key] for key, ok in checks.items() if ok)))
    passed = score >= TARGET and not critical
    notes = []
    if checks['subtitle_sync'] is False:
        notes.append('Beberapa narasi terlalu padat atau terlalu singkat untuk durasi adegan.')
    return QCReport(score=float(score), passed=passed, checks=checks,
                    critical=critical, notes=notes)
