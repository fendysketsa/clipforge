"""Local cel shading of uploaded video. No URL fetch, story generator or publishing."""
from fractions import Fraction
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from cinematic_media_qc import digest

VERSION = 2
MAX_BYTES = 512 * 1024 * 1024
STAGE_LABELS = {
    'source': 'Periksa video asli',
    'render': 'Gambar kontur dan warna per frame',
    'qc': 'Periksa frame, durasi dan audio',
}


def verify_installation():
    import av
    import cv2
    av.codec.Codec('libx264', 'w')
    cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST)
    if not hasattr(av.VideoFrame, 'rotation') or not hasattr(cv2, 'bilateralFilter'):
        raise RuntimeError('PyAV atau OpenCV belum mendukung konversi video 2D.')


class CelShader:
    """Fixed palette thresholds prevent frame-by-frame palette drift."""

    def __init__(self):
        import numpy as np

        x = np.arange(256, dtype=np.float32)
        # Rounded transitions between shadow, midtone and highlight bands.
        tone = np.interp(x, [0, 36, 104, 170, 229, 255], [16, 38, 119, 190, 239, 248])
        steps = tone / 23
        flat = (np.floor(steps) + np.clip((steps % 1 - .36) / .28, 0, 1)) * 23
        self.paint = (.78 * flat + .22 * tone).astype('uint8')
        # Roll off saturated reds and blues while retaining the cel palette
        # in midtones. Preserves shading on faces under colored lighting.
        distance = np.abs(x - 128)
        saturation = np.interp(distance, [0, 30, 64, 96, 128], [0, 37, 71, 91, 104])
        self.color = np.rint(128 + np.sign(x - 128) * saturation).astype('uint8')
        self.ink = np.interp(x, [0, 3, 12, 30, 255], [255, 255, 112, 28, 12]).astype('uint8')
        self.stability = np.interp(x, [0, 3, 9, 16, 255], [166, 153, 46, 0, 0]).astype('uint8')
        self.reset()

    def reset(self):
        self.previous = None

    def draw(self, bgr, expression=None):
        from cinematic.video_motion import mix
        import cv2

        height, width = bgr.shape[:2]
        # Feather the temporal filter out near moving edges and all expressive
        # regions. Use color differences too, so isoluminant motion stays crisp.
        if self.previous is not None:
            delta = cv2.absdiff(bgr, self.previous)
            b, g, r = cv2.split(delta)
            change = cv2.max(cv2.max(b, g), r)
            weight = cv2.LUT(cv2.dilate(change, None), self.stability)
            if expression is not None:
                weight = cv2.subtract(weight, expression)
            bgr = mix(bgr, self.previous, weight)
        self.previous = bgr
        y, red, blue = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb))
        size = (width // 2, height // 2)

        def smooth(channel):
            small = cv2.resize(channel, size, interpolation=cv2.INTER_AREA)
            return cv2.resize(cv2.bilateralFilter(small, 7, 22, 4), (width, height))

        # Two radii keep fine facial lines and larger silhouettes on the dark
        # side of each boundary, without paired outlines around every edge.
        detail = cv2.GaussianBlur(y, (5, 5), 1)
        base = smooth(y)
        dark = cv2.subtract(cv2.blur(detail, (9, 9)), detail)
        wide = cv2.subtract(cv2.blur(base, (17, 17)), base)
        ink = cv2.LUT(cv2.max(dark, wide), self.ink)
        paint = cv2.LUT(cv2.addWeighted(base, .8, detail, .2, 0), self.paint)
        light = cv2.multiply(paint, ink, scale=1 / 255)
        light = cv2.add(light, cv2.multiply(cv2.bitwise_not(ink), 14 / 255))
        if expression is not None:
            # Keep the original high-frequency detail in lid edges, highlights,
            # teeth and lips where the large ink kernel would fill small gaps.
            fine = cv2.addWeighted(y, 1.36, detail, -.36, 0)
            light = mix(light, fine, cv2.multiply(expression, .62))
        channels = [light]
        for channel in (red, blue):
            chroma = cv2.LUT(smooth(channel), self.color)
            if expression is not None:
                chroma = mix(chroma, channel, cv2.multiply(expression, .56))
            channels.append(cv2.add(cv2.multiply(chroma, ink, scale=1 / 255),
                                    cv2.multiply(cv2.bitwise_not(ink), 128 / 255)))
        return cv2.cvtColor(cv2.merge(channels), cv2.COLOR_YCrCb2BGR)


def _open(path):
    import av
    # Force a local container demuxer. Never auto-detect playlists or follow
    # external MOV data references from a file supplied by a browser.
    return av.open(str(path), format='mov', options={'enable_drefs': '0', 'protocol_whitelist': 'file'})


def _pixels(frame, spec):
    import numpy as np
    image = frame.reformat(width=spec['width'], height=spec['height'], format='bgr24').to_ndarray()
    return np.ascontiguousarray(np.rot90(image, spec['rotation'] // 90))


def _audio_info(media):
    if not media.streams.audio:
        return {}
    audio = media.streams.audio[0]
    video = media.streams.video[0]
    return {
        'audio_offset': float((audio.start_time or 0) * audio.time_base
                              - (video.start_time or 0) * video.time_base),
        'audio_duration': float((audio.duration or 0) * audio.time_base),
    }


def _inspect(path, limit, folder):
    import cv2
    from cinematic.video_motion import ExpressionMask
    with _open(path) as media:
        video = media.streams.video[0]
        duration = float((video.duration or 0) * video.time_base)
        if not 0 < duration <= limit or (media.duration or 0) > (limit + .1) * 1_000_000:
            raise ValueError(f'Durasi harus terbaca dan maksimal {limit} detik. Video tidak dipotong.')
        if (min(video.width, video.height) < 32 or video.width * video.height > 4096 * 2160
                or not 1 <= float(video.average_rate or 0) <= 61 or not 2 <= video.frames <= limit * 61):
            raise ValueError('Gunakan video bergerak hingga 4K dan 60 fps.')
        ratio = float(video.sample_aspect_ratio or 1)
        width, height = video.width * ratio, video.height
        scale = min(1, 1280 / max(width, height), 720 / min(width, height))
        w, h = int(width * scale / 2) * 2, int(height * scale / 2) * 2
        if min(w, h) < 32:
            raise ValueError('Rasio video tidak didukung.')
        # Skip a possible opening black frame for the comparison.
        frames = media.decode(video)
        sample = next(frames)
        for index, frame in enumerate(frames):
            sample = frame
            if index >= 40 or frame.time - (video.start_time or 0) * video.time_base >= min(1, duration / 3):
                break
        if sample.rotation % 90:
            raise ValueError('Rotasi video harus kelipatan 90 derajat.')
        spec = dict(width=w, height=h, rotation=sample.rotation, frames=video.frames,
                    duration=duration, audio=bool(media.streams.audio), sha256=digest(path), **_audio_info(media))
        original = _pixels(sample, spec)
        for name, pixels in [('original', original), ('cel', CelShader().draw(original, ExpressionMask().locate(original)))]:
            if not cv2.imwrite(str(folder / f'{name}.jpg'), pixels):
                raise OSError('Gagal menyimpan pratinjau.')
        return spec


def create(store, upload, max_seconds):
    import av
    if Path(upload.filename or '').suffix.lower() not in ('.mov', '.mp4'):
        raise ValueError('Pilih video MP4 atau MOV.')
    with TemporaryDirectory(dir=store.root) as staging:
        folder = Path(staging) / 'video2d'
        folder.mkdir()
        path = folder / 'source.mp4'
        with path.open('wb') as out:
            while chunk := upload.file.read(1024 * 1024):
                if out.tell() + len(chunk) > MAX_BYTES:
                    raise ValueError('Ukuran video melebihi 512 MB.')
                out.write(chunk)
        try:
            spec = _inspect(path, max_seconds, folder)
        except (av.error.FFmpegError, StopIteration, IndexError, TypeError, ZeroDivisionError) as exc:
            raise ValueError('Video tidak terbaca. Unggah file MP4 atau MOV yang lengkap.') from exc
        project = store.create('', {
            'video2d': spec, 'niche': 'Video ke 2D', 'duration_seconds': round(spec['duration'], 2),
            'local_idea': Path(upload.filename).name[:160], 'style': 'Kontur tinta dan warna datar',
        })
        folder.rename(store.project_dir(project['id']) / 'video2d')
        return project


def _render(source, target, spec, check_cancel, progress):
    import av
    from cinematic.video_motion import Motion
    motion = Motion(CelShader())
    timeline = []
    with _open(source) as media, av.open(str(target), 'w') as output:
        video = media.streams.video[0]
        video.thread_count = 2
        stream = output.add_stream('libx264', rate=video.average_rate,
                                   options={'crf': '17', 'preset': 'veryfast', 'bf': '0'})
        stream.width, stream.height = spec['width'], spec['height']
        if spec['rotation'] % 180:
            stream.width, stream.height = stream.height, stream.width
        stream.pix_fmt = 'yuv420p'
        stream.thread_count = 3
        stream.codec_context.time_base = stream.time_base = video.time_base

        first = 0

        def decoded():
            nonlocal first
            for count, frame in enumerate(media.decode(video), 1):
                if count % 10 == 1:
                    check_cancel()
                if frame.pts is None or count > spec['frames'] or frame.rotation != spec['rotation']:
                    raise ValueError('Urutan atau rotasi frame sumber berubah.')
                if count == 1:
                    first = frame.pts
                pts = frame.pts - first
                if pts * video.time_base > spec['duration'] + .1 or (timeline and pts <= timeline[-1]):
                    raise ValueError('Waktu frame tidak valid.')
                timeline.append(pts)
                yield float(pts * video.time_base), _pixels(frame, spec)

        count = 0
        for count, painted in enumerate(motion.frames(decoded()), 1):
            pts = timeline[count - 1]
            result = av.VideoFrame.from_ndarray(painted, format='bgr24')
            result.pts, result.time_base = pts, video.time_base
            output.mux(stream.encode(result))
            if count % 30 == 1 or count == spec['frames']:
                progress(count, 'Menggambar video 2D', spec['frames'])
        output.mux(stream.encode())
        if len(timeline) != spec['frames'] or count != len(timeline):
            raise ValueError('Jumlah frame yang terbaca tidak lengkap.')
        return {'cuts_seconds': motion.cuts, 'expression_frames': motion.faces.frames,
                'smoothed_holds': motion.steps, 'timeline': timeline, 'time_base': str(video.time_base),
                'offset': float(first * video.time_base) - float((media.start_time or 0) / av.time_base),
                'size': [stream.width, stream.height]}


def _convert(folder, spec, check_cancel, progress):
    source = folder / 'source.mp4'
    with TemporaryDirectory(dir=folder) as work:
        picture = Path(work) / 'picture.mp4'
        receipt = _render(source, picture, spec, check_cancel, progress)
        check_cancel()
        final = Path(work) / 'final.mp4'
        with _open(source) as media:
            audio = media.streams.audio
            codec = 'copy' if audio and audio[0].codec_context.name == 'aac' else 'aac'
        command = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-itsoffset', str(receipt['offset']),
                   '-i', str(picture), '-f', 'mov', '-enable_drefs', '0', '-protocol_whitelist', 'file',
                   '-i', str(source), '-map', '0:v:0', '-map', '1:a:0?', '-map_metadata', '-1',
                   '-map_chapters', '-1', '-c:v', 'copy', '-c:a', codec, '-movflags', '+faststart', str(final)]
        try:
            subprocess.run(command, check=True, timeout=180, stderr=subprocess.DEVNULL)
        except subprocess.SubprocessError as exc:
            raise ValueError('Gagal merakit video dan audio MP4. Periksa file sumber.') from exc
        final.replace(folder / 'film.mp4')
        return dict(receipt, version=VERSION, sha256=digest(folder / 'film.mp4'))


def _qc(path, spec, receipt, check_cancel):
    with _open(path) as movie:
        stream = movie.streams.video[0]
        if (digest(path) != receipt['sha256'] or [stream.width, stream.height] != receipt['size']
                or bool(movie.streams.audio) != spec['audio']
                or abs(float(stream.duration * stream.time_base) - spec['duration']) > .06):
            raise ValueError('Resolusi, durasi atau audio tidak sesuai sumber.')
        base = Fraction(receipt['time_base'])
        count = 0
        for count, frame in enumerate(movie.decode(stream), 1):
            if count % 90 == 1:
                check_cancel()
            if count == 1:
                start = frame.pts
            actual = (frame.pts - start) * stream.time_base
            if count > spec['frames'] or abs(actual - receipt['timeline'][count - 1] * base) > .001:
                raise ValueError('Waktu gerakan berbeda dari video asli.')
        if count != spec['frames']:
            raise ValueError('Jumlah frame hasil berbeda dari sumber.')
        for key, value in _audio_info(movie).items():
            if abs(value - spec[key]) > .06:
                raise ValueError('Waktu audio tidak cocok dengan unggahan.')
    if spec['audio']:
        with _open(path) as movie:
            samples = 0
            for index, frame in enumerate(movie.decode(audio=0)):
                if index % 256 == 0:
                    check_cancel()
                samples += frame.samples
            if not samples:
                raise ValueError('Audio hasil tidak terbaca.')
    return dict(version=VERSION, passed=True, expression_frames=receipt['expression_frames'],
                cuts_seconds=receipt['cuts_seconds'], smoothed_holds=receipt['smoothed_holds'],
                video_path='video2d/film.mp4', frames=count,
                duration=spec['duration'], audio=spec['audio'], sha256=receipt['sha256'], publication_allowed=False)


def pipeline(project, folder, context, check_cancel, progress):
    spec = project['options']['video2d']
    source, master = folder / 'source.mp4', folder / 'film.mp4'

    def validate():
        if not source.is_file() or digest(source) != spec['sha256']:
            raise ValueError('File unggahan hilang atau berubah. Unggah kembali video asli.')
        return dict(spec, version=VERSION)

    def valid(stage, receipt):
        if not receipt or receipt.get('version') != VERSION:
            return False
        if stage == 'source':
            return source.is_file() and receipt == dict(spec, version=VERSION) and digest(source) == spec['sha256']
        return master.is_file() and digest(master) == receipt.get('sha256')

    return {
        'source': validate,
        'render': lambda: _convert(folder, spec, check_cancel, progress),
        'qc': lambda: _qc(master, spec, context['render'], check_cancel),
    }, valid
