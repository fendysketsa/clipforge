"""V6 stages executed by Studio's existing resumable job runner."""
from functools import lru_cache
from pathlib import Path
import subprocess

import cinematic_media_qc as media

from . import v6_cast, v6_local, v6_preview, v6_voice_track
from .v6_cinematic import plate_path
from .v6_environment import family
from .v6_locomotion import inspect_contacts
from .v6_rig import Kit, prepare_cast
from .v6_schema import Settings, Story, VERSION
from .v6_world import compile_story

STAGE_LABELS = {
    'story': 'Naskah & storyboard V6',
    'blocking': 'World State & pembagian shot',
    'render': 'Image View dan render animatik',
    'assembly': 'Rakit pratinjau',
    'qc': 'QC pratinjau',
}


def kit_path(folder, identity):
    return folder / 'character-kits' / f'{identity}.json'


def resolve_kit(folder, actor, auto_seed):
    path = kit_path(folder, actor.id)
    if path.is_file():
        return Kit.model_validate_json(path.read_bytes()), 'uploaded'
    if auto_seed is not None and (kit := v6_cast.automatic_kit(actor, auto_seed)) is not None:
        return kit, 'template'
    return None, None


def read_kits(folder, plan, story, auto_seed=None):
    actors = {actor for scene in plan['scenes'] for actor in scene['snapshots'][0]['actors']}
    return {actor.id: kit for actor in story.characters if actor.id in actors
            and (kit := resolve_kit(folder, actor, auto_seed)[0]) is not None}


def pipeline(project, folder, context, check_cancel, progress):
    options = Settings.model_validate(project['options']['animation_v6'])
    folder.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).parent
    script_revision = v6_preview.fingerprint([
        media.digest(root/'v6_schema.py'), options.model_dump(mode='json'),
    ])
    world_revision = v6_preview.fingerprint([script_revision, media.digest(root/'v6_world.py')])
    rig_preview = project['options'].get('rig_preview', False)
    auto_seed = options.seed if project['options'].get('auto_cast') else None

    def render_revision():
        v6_preview.verify_installation()
        encoder = subprocess.check_output(['ffmpeg', '-version'], text=True, timeout=5).splitlines()[0]
        return v6_preview.fingerprint([
            media.digest(v6_preview.__file__), media.digest(media.__file__),
            media.digest(v6_preview.font(14).path), media.digest(v6_voice_track.__file__), encoder,
            *([media.digest(root/name) for name in ('v6_rig.py', 'v6_cast.py', 'v6_cinematic.py', 'v6_environment.py',
                                                    'v6_locomotion.py', 'v6_performance.py', 'acting.py',
                                                   '../animation_rig.py', '../local_character_motion.py')]
              if rig_preview else []),
        ])

    def direct():
        story, evidence = v6_local.plan_story(options, folder, check_cancel,
                                             **({'compact': True} if auto_seed is not None else {}))
        return dict(revision=script_revision, story=story.model_dump(mode='json'), evidence=evidence)

    def storyboard():
        return Story.model_validate(context['story']['story'])

    def blocking():
        return dict(revision=world_revision, **compile_story(storyboard(), options, check_cancel=check_cancel))

    @lru_cache(maxsize=1)
    def recordings():
        return {scene['id']: v6_voice_track.takes(folder, scene, options.fps) for scene in context['blocking']['scenes']}

    def visual_revision(kits):
        scene_art = {scene['id']: v6_preview.scene_art(folder, scene['id'])
                     for scene in context['blocking']['scenes']} if rig_preview else {}
        audio = {scene: v6_voice_track.scene_revision(files) for scene, files in recordings().items()}
        return v6_preview.fingerprint([rig_preview, scene_art, audio, {
            actor: kit.model_dump(mode='json') for actor, kit in kits.items()
        }])

    def render():
        revision = render_revision()
        plan = context['blocking']
        story = storyboard()
        kits = read_kits(folder, plan, story, auto_seed) if rig_preview else {}
        rigging, missing, contacts = None, None, None
        if rig_preview:
            rigs, cues, missing = prepare_cast(story, plan, kits)
            rigging = (rigs, cues, options.fps)
            issues, contacts = inspect_contacts(plan, rigs, cues, v6_preview.SIZES[options.aspect], check_cancel,
                                               seed=options.seed)
            missing.extend(issues)
        result = v6_preview.capture(folder, options, story, plan, revision, check_cancel, progress,
                                    **({'recordings': recordings()} if any(recordings().values()) else {}),
                                    **({'rigging': rigging} if rigging is not None else {}))
        return {'revision': revision, 'visual_revision': visual_revision(kits), 'missing_motion': missing,
                'contacts': contacts, **result}

    def qc():
        plan = context['blocking']
        report = v6_preview.final_qc(folder, options, plan)
        if rig_preview:
            missing = list(context['render']['missing_motion'])
            backgrounds = []
            for scene in plan['scenes']:
                if plate_path(folder, scene['id'], 'background').is_file():
                    mode = 'uploaded'
                else:
                    mode = family(scene) or 'neutral'
                backgrounds.append(dict(scene=scene['id'], source=mode))
                if mode == 'neutral' and auto_seed is not None:
                    missing.append(dict(scene=scene['id'], kind='background', reason='environment_needs_art',
                                        start=scene['start'], end=scene['start']+scene['frames']))
            report.update(kind='rig_animatic', unsupported=missing, needs_review=bool(missing),
                          ground_contacts=context['render']['contacts'], backgrounds=backgrounds)
        used = recordings()
        if any(used.values()):
            audio = media.inspect_master(folder/v6_preview.PREVIEW, expected_frames=plan['frames'],
                                         size=v6_preview.SIZES[options.aspect], expected_fps=options.fps)
            if not audio['passed']:
                raise ValueError('QC dialog: ' + '; '.join(audio['issues']))
            unrecorded = [{'scene': scene['id'], 'line': index}
                          for scene in plan['scenes'] for index in range(1, len(scene['dialogue'])+1)
                          if index not in used[scene['id']]]
            report.update(dialogue_audio=audio, unrecorded_dialogue=unrecorded,
                          needs_review=report['needs_review'] or bool(unrecorded))
        return report

    def valid(stage, receipt):
        if not receipt or receipt.get('version') != VERSION:
            return False
        try:
            if stage == 'story':
                return receipt['revision'] == script_revision and bool(Story.model_validate(receipt['story']))
            if stage == 'blocking':
                return receipt['revision'] == world_revision
            if stage == 'render':
                expected = [shot['number'] for shot in context['blocking']['shots']]
                return (receipt['revision'] == render_revision()
                        and receipt.get('visual_revision') == visual_revision(
                            read_kits(folder, context['blocking'], storyboard(), auto_seed) if rig_preview else {})
                        and [row['number'] for row in receipt['shots']] == expected
                        and all(v6_preview.cached(v6_preview.shot_file(folder, row['number']), row)
                                for row in receipt['shots']))
            if stage == 'assembly':
                return media.digest(folder/v6_preview.PREVIEW) == receipt['sha256']
            if stage == 'qc':
                media.verify_shot(folder/v6_preview.PREVIEW, receipt['video'])
                return True
        except (OSError, KeyError, ValueError, TypeError):
            return False
        return False

    steps = {
        'story': direct,
        'blocking': blocking,
        'render': render,
        'assembly': lambda: v6_preview.assemble(folder, options, context['blocking'], check_cancel,
                                                **({'recordings': recordings()} if any(recordings().values()) else {})),
        'qc': qc,
    }

    def versioned(run):
        return lambda: {'version': VERSION, **run()}

    return {key: versioned(run) for key, run in steps.items()}, valid
