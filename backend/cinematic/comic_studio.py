"""Connect the motion-comic renderer to persisted Studio Inspirasi stages."""

from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError

from . import comic_audio as audio, comic_render as render, comic_script as script
from .local_studio import reserve
from cinematic_media_qc import digest, verify_shot

VERSION = 1
UPLOAD_LIMIT = 12 * 1024 * 1024


def pipeline(project, folder, context, check_cancel, progress):
    settings = script.Settings.model_validate(project['options']['comic'])
    panels = script.parse(settings.script)
    audio_revision = digest(audio.__file__)

    def require_artwork():
        missing = [str(index) for index, panel in enumerate(panels, 1)
                   if panel['view'] == 'gambar' and not render.artwork_path(folder, index).is_file()]
        if missing:
            raise ValueError('Unggah ilustrasi untuk panel: ' + ', '.join(missing))

    def direct():
        require_artwork()
        return {'title': settings.title, 'panels': panels}

    def narration():
        result = audio.narrate(panels, settings.seconds, folder, check_cancel,
                               lambda _, message: progress(None, message))
        return {**result, 'audio_revision': audio_revision}

    def render_plan():
        return render.plan(panels, context['narration'], folder)

    def render_panels():
        require_artwork()
        progress(0, 'Merender kamera dan transisi panel', len(panels))
        return render.render(render_plan(), folder, check_cancel,
                             lambda done, message: progress(done, message, len(panels)))

    def valid(stage, receipt):
        if not receipt or receipt.get('version') != VERSION:
            return False
        try:
            if stage == 'director':
                return receipt.get('panels') == panels
            if stage == 'narration':
                return (receipt['audio_revision'] == audio_revision and receipt['voice_revision'] == audio.REVISION
                        and render.media_matches(folder / 'narration.wav', receipt['audio_sha256']))
            if stage == 'render':
                return receipt['storyboard'] == render_plan() and render.segments_match(folder, receipt)
            if stage == 'assembly':
                return render.media_matches(folder / 'candidate.mp4', receipt['media_sha256'])
            if stage == 'qc':
                verify_shot(folder / 'film.mp4', receipt['video'])
        except (OSError, ValueError, KeyError, TypeError):
            return False
        return True

    steps = {
        'director': direct,
        'narration': narration,
        'render': render_panels,
        'assembly': lambda: render.assemble(context['render'], folder, check_cancel),
        'qc': lambda: render.final_qc(context['narration'], folder, check_cancel),
    }

    def versioned(run):
        return lambda: {'version': VERSION, **run()}

    return {name: versioned(run) for name, run in steps.items()}, valid


def save_artwork(store, project_id, index, file):
    panels = script.parse(store.load(project_id)['options']['comic']['script'])
    if not 1 <= index <= len(panels):
        raise ValueError('Nomor panel tidak tersedia.')
    data = file.read(UPLOAD_LIMIT + 1)
    if len(data) > UPLOAD_LIMIT:
        raise ValueError('Ilustrasi panel maksimal 12 MB.')
    try:
        with Image.open(BytesIO(data), formats=('JPEG', 'PNG', 'WEBP')) as source:
            if source.width * source.height > 26_000_000 or getattr(source, 'is_animated', False):
                raise ValueError('Gunakan gambar diam JPEG, PNG, atau WebP maksimal 26 megapiksel.')
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGB'), render.SIZE,
                                 method=Image.Resampling.LANCZOS)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError('Ilustrasi harus berupa JPEG, PNG, atau WebP yang dapat dibaca.') from error
    with reserve(store, project_id, render=False):
        destination = render.artwork_path(store.project_dir(project_id) / 'comic', index)
        destination.parent.mkdir(parents=True, exist_ok=True)
        pending = destination.with_suffix('.pending.jpg')
        try:
            image.save(pending, quality=94)
            store.reset_from(project_id, 'render', apply=lambda project: project.pop('job', None))
            pending.replace(destination)
        finally:
            pending.unlink(missing_ok=True)
