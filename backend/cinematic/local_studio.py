"""Local cinematic stages on Studio Inspirasi's persisted projects."""
from __future__ import annotations

from contextlib import ExitStack
import fcntl

from cinematic import comic_script, v6_studio, video_2d
from cinematic.local_director import Direction, Settings, author, preset

STAGE_LABELS = {
    'director': 'Director',
    'shot_plan': 'Storyboard & kamera',
    'rig': 'Rig & performa 60 Hz',
    'render': 'Render & QC per shot',
    'assembly': 'Rakit master',
    'qc': 'QC akhir',
}
STAGES = tuple(STAGE_LABELS)
VERSION = 1


class Busy(RuntimeError):
    pass


class Cancelled(Exception):
    pass


def stage_labels(project):
    options = project.get('options', {})
    if options.get('animation_v6') is not None:
        return v6_studio.STAGE_LABELS
    if options.get('video2d') is not None:
        return video_2d.STAGE_LABELS
    if options.get('comic') is not None:
        return comic_script.STAGE_LABELS
    return STAGE_LABELS if options.get('cinematic') is not None else None


def stage_keys(project, legacy):
    labels = stage_labels(project)
    return tuple(labels) if labels is not None else legacy


def _lock(path, stack):
    file = stack.enter_context(path.open('a'))
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise Busy('Studio lokal sedang menjalankan pekerjaan lain.') from error


def reserve(store, project_id, *, render=True):
    # OS-owned locks are released after a restart even if project.json was
    # left at "running". Project locks also serialize manual direction edits.
    with ExitStack() as stack:
        _lock(store.project_dir(project_id) / '.cinematic-job', stack)
        if render:
            _lock(store.root / '.cinematic-render', stack)
        return stack.pop_all()


def is_active(store, project_id):
    try:
        with reserve(store, project_id, render=False):
            return False
    except Busy:
        return True


def start(store, project_id, from_stage):
    reservation = reserve(store, project_id)
    try:
        if from_stage:
            store.reset_from(project_id, from_stage)
        store.edit(project_id, status='queued', job={'version': VERSION, 'cancel_requested': False})
    except BaseException:
        reservation.close()
        raise
    return reservation


def cancel(store, project_id):
    def request(project):
        if project['status'] in ('queued', 'running'):
            project.setdefault('job', {})['cancel_requested'] = True
    return store.edit(project_id, apply=request)


def manual_direction(store, project_id, direction=None):
    project = store.load(project_id)
    options = Settings.model_validate(project['options']['cinematic'])
    if direction is None:
        if options.demo or options.director == 'preset':
            return preset(options).model_dump(mode='json')
        if options.director == 'manual':
            return project['options'].get('direction') or preset(options).model_dump(mode='json')
        checkpoint = store.stage_checkpoint(project_id, 'director')
        if project['stages']['director']['status'] == 'completed' and checkpoint:
            return checkpoint['direction']
        raise ValueError('Jalankan tahap Director Ollama terlebih dahulu.')
    if options.demo or options.director != 'manual':
        raise ValueError('Arah edit hanya tersedia pada mode Director manual.')
    if options.audio == 'local_voice' and not any(beat.dialogue for beat in direction.beats):
        raise ValueError('Ekspor bersuara memerlukan minimal satu dialog.')
    with reserve(store, project_id, render=False):
        def update(row):
            row['options']['direction'] = direction.model_dump(mode='json')
        store.reset_from(project_id, 'director', apply=update)
    return direction.model_dump(mode='json')


def execute(store, project_id, reservation, *, plan_only=False):
    with reservation:
        try:
            return _execute(store, project_id, plan_only=plan_only)
        except Cancelled:
            project = store.load(project_id)
            for stage, state in project['stages'].items():
                if state['status'] == 'running':
                    store.update_stage(project_id, stage, status='cancelled')
            return store.edit(project_id, status='cancelled')
        except Exception as error:
            project = store.load(project_id)
            failed = next((stage for stage, state in project['stages'].items() if state['status'] == 'running'),
                          next(iter(stage_labels(project))))
            store.update_stage(project_id, failed, status='failed', error=str(error) or type(error).__name__)
            return store.edit(project_id, status='failed')


def _execute(store, project_id, *, plan_only=False):
    project = store.load(project_id)
    folder = store.project_dir(project_id).resolve()
    labels = stage_labels(project)

    def check_cancel():
        if store.load(project_id).get('job', {}).get('cancel_requested'):
            raise Cancelled()

    def progress(done, message, total=None):
        def update(row):
            row['job']['message'] = message
            if total is not None:
                row['job'].update(shots_done=done, shots_total=total)
        store.edit(project_id, apply=update)

    context = {}
    v6 = project['options'].get('animation_v6') is not None
    if v6:
        steps, valid_checkpoint = v6_studio.pipeline(project, folder / 'animation-v6', context, check_cancel, progress)
        if plan_only:
            steps = {key: steps[key] for key in ('story', 'blocking')}
    elif project['options'].get('video2d') is not None:
        steps, valid_checkpoint = video_2d.pipeline(project, folder / 'video2d', context, check_cancel, progress)
    elif project['options'].get('comic') is not None:
        from cinematic.comic_studio import pipeline
        steps, valid_checkpoint = pipeline(project, folder / 'comic', context, check_cancel, progress)
    else:
        steps, valid_checkpoint = film_pipeline(project, folder / 'cinematic', context, check_cancel, progress)

    check_cancel()
    store.edit(project_id, status='running')
    rebuild = False
    for stage, run in steps.items():
        check_cancel()
        state = project['stages'][stage]['status']
        if not rebuild and state == 'completed':
            checkpoint = store.stage_checkpoint(project_id, stage)
            if valid_checkpoint(stage, checkpoint):
                context[stage] = checkpoint
                continue
        if not rebuild:
            store.reset_from(project_id, stage, status='running')
            rebuild = True
        store.update_stage(project_id, stage, status='running', increment_attempt=True)
        progress(None, labels[stage])
        context[stage] = run()
        check_cancel()
        store.update_stage(project_id, stage, status='completed', payload=context[stage])

    def complete(row):
        if row['job']['cancel_requested']:
            raise Cancelled()
        if v6:
            plan = context['blocking']
            row['options'].update(local_idea=context['story']['story']['title'],
                                  duration_seconds=round(plan['frames']/plan['fps'], 3))
            if plan_only:
                qc = (store.stage_checkpoint(project_id, 'qc') or {}) if row['stages']['qc']['status'] == 'completed' else {}
                if qc.get('passed'):
                    row['status'] = 'needs_review' if qc.get('needs_review') else 'completed'
                    row['job'].update(shots_done=len(plan['shots']), shots_total=len(plan['shots']))
                else:
                    row['status'] = 'draft'
                row['job']['message'] = 'Storyboard siap untuk Image View.'
                return
            needs_review = context['qc']['needs_review']
            row['job'].update(shots_done=len(plan['shots']), shots_total=len(plan['shots']))
            row['status'] = 'needs_review' if needs_review else 'completed'
            label = 'Pratinjau rig' if row['options'].get('rig_preview') else 'Animatik blocking'
            row['job']['message'] = (f'{label} tersedia; ada aksi yang perlu diarahkan manual.'
                                     if needs_review else f'{label} lolos QC teknis.')
        else:
            row['status'] = 'completed'
            row['job']['message'] = 'Master lolos QC teknis'
    return store.edit(project_id, apply=complete)


def film_pipeline(project, folder, context, check_cancel, progress):
    from cinematic import local_film as film

    options = Settings.model_validate(project['options']['cinematic'])

    def direct():
        if options.director == 'manual' and not options.demo:
            if not project['options'].get('direction'):
                raise ValueError('Simpan arah manual sebelum menjalankan proyek.')
            direction = Direction.model_validate(project['options']['direction'])
            evidence = {'provider': 'manual', 'attempts': 0}
        else:
            direction, evidence = author(options, check_cancel)
        return {'version': VERSION, 'direction': direction.model_dump(mode='json'), **evidence}

    def direction():
        return Direction.model_validate(context['director']['direction'])

    def valid_checkpoint(stage, receipt):
        if not receipt or receipt.get('version') != VERSION:
            return False
        if stage == 'shot_plan':
            return receipt.get('source_revision') == film.source_revision()
        try:
            if stage == 'rig':
                if (options.audio == 'local_voice'
                        and film.media_qc.digest(folder / 'voice.wav') != receipt.get('voice_sha256')):
                    return False
                return all(film.composition_digest(folder / shot['id'], context['shot_plan']) == shot['input_sha256']
                           for shot in receipt['shots'])
            if stage == 'render':
                for shot in receipt['shots']:
                    film.media_qc.verify_shot(folder / shot['id'] / 'picture.mp4', shot['qc'])
            if stage == 'assembly':
                return film.media_qc.digest(folder / 'candidate.mp4') == receipt['media_sha256']
            if stage == 'qc':
                film.media_qc.verify_shot(folder / 'film.mp4', receipt['video'])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return True

    stages = {
        'director': direct,
        'shot_plan': lambda: film.scene_plan(options, direction()),
        'rig': lambda: film.bake(options, direction(), context['shot_plan'], folder, check_cancel),
        'render': lambda: film.capture(context['shot_plan'], context['rig'], folder, check_cancel,
                                       lambda done, message: progress(done, message, 4)),
        'assembly': lambda: film.assemble(options, context['shot_plan'], context['render'], folder, check_cancel),
        'qc': lambda: film.final_qc(options, context['shot_plan'], context['assembly'], folder, check_cancel),
    }
    return stages, valid_checkpoint
