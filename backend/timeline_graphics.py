"""Small native FFmpeg layers whose geometry can change on the video timeline."""
from __future__ import annotations
import hashlib
import shutil
import subprocess


def animated_box_filter(width: int, height: int, color: str, *, x: str = '0', y: str = '0',
                        width_expression: str = '', height_expression: str = '',
                        enable: str = '') -> str:
    """Draw on a finite input timeline; drawbox's ``t`` means thickness, not time.

    GEQ evaluates T per frame for the small alpha plane. Overlay evaluates t
    for position. Its infinite procedural input cannot shorten the source;
    shortest ends the graph when the original video ends.
    """
    if width < 1 or height < 1:
        raise ValueError('Animated box dimensions must be positive')
    layer = f'color=c={color}:s={width}x{height}:r=30,format=rgba'
    if width_expression or height_expression:
        alpha = f'if(lt(X,{width_expression or "W"})*lt(Y,{height_expression or "H"}),alpha(X,Y),0)'
        layer += f",geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{alpha}'"
    active = f":enable='{enable}'" if enable else ''
    tag = hashlib.sha256(repr((width, height, color, x, y, width_expression, height_expression, enable)).encode()).hexdigest()[:12]
    return (f'null[timeline_base_{tag}];{layer}[timeline_box_{tag}];'
            f"[timeline_base_{tag}][timeline_box_{tag}]overlay=x='{x}':y='{y}':"
            f'eval=frame:shortest=1:format=auto{active}')


def progress_filter(duration: float, *, width: int, y: int, height: int, color: str) -> str:
    safe_duration = max(.1, duration)
    return animated_box_filter(width, height, color, y=str(y),
        width_expression=f'max(2,W*T/{safe_duration:.3f})')


def verify_installation() -> None:
    """Prove both output formats can emit frames during normal startup."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('FFmpeg timeline renderer is unavailable')
    for width, height, y in ((1080, 1920, 1916), (1920, 1080, 1072)):
        result = subprocess.run([ffmpeg, '-v', 'error', '-filter_threads', '2',
            '-filter_complex_threads', '2', '-f', 'lavfi', '-i', f'color=black:s={width}x{height}:r=5:d=0.4',
            '-vf', progress_filter(.4, width=width, y=y, height=4, color='red@0.8'),
            '-frames:v', '2', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
            capture_output=True, timeout=15)
        if result.returncode or len(result.stdout) != width * height * 3 * 2:
            raise RuntimeError('Timeline graphics cannot emit complete video frames: ' + result.stderr.decode(errors='replace')[:250])
