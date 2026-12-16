from PIL import Image
import numpy as np
import pytest
import facebook_2d_motion as motion


def shot(color, size=(64, 96), dot=None):
    image = Image.new('RGB', size, color)
    if dot:
        image.paste(dot, (8, 8))
    return image


def test_first_frame_is_the_base_and_last_frame_follows_the_variant():
    base = shot((20, 20, 20), dot=Image.new('RGB', (16, 16), (230, 230, 230)))
    variant = base.copy()
    variant.paste(Image.new('RGB', (16, 16), (200, 60, 60)), (8, 8))
    frames = motion.compose(base, variant, 6)
    assert len(frames) == 6 and all(f.size == base.size for f in frames)
    assert list(frames[0].getdata()) == list(base.getdata())
    last = frames[-1].getdata()
    assert sum(1 for p in last if p[0] > p[2]) > 0


def test_motion_is_monotonic_and_depth_weighted():
    base = Image.new('RGB', (48, 48), (30, 30, 30))
    base.paste(Image.new('RGB', (12, 12), (240, 240, 240)), (4, 4))
    variant = Image.new('RGB', (48, 48), (30, 30, 30))
    frames = motion.compose(base, variant, 5, parallax=3)
    def distance(frame):
        return sum(abs(a - b) for x, y in zip(frame.getdata(), base.getdata())
                   for a, b in zip(x, y)) / (48 * 48 * 3)
    distances = [distance(f) for f in frames]
    assert distances[0] == 0
    assert all(right > left for left, right in zip(distances, distances[1:]))
    depth = motion.depth_hint(base)
    assert float(depth[8, 8]) < float(depth[40, 40])


def test_flat_base_still_reaches_variant_and_displacement_clamps_edges():
    base = Image.new('RGB', (24, 24), 'black')
    variant = base.copy()
    variant.paste('white', (20, 0, 24, 24))
    assert motion.compose(base, variant, 3)[-1].tobytes() == variant.tobytes()
    depth = np.tile(np.linspace(1, 0, 24, dtype=np.float32), (24, 1))
    shifted = motion.displaced(variant, depth, 3, 0)
    assert shifted.getpixel((0, 12)) == (0, 0, 0)
    assert shifted.getpixel((23, 12)) == (255, 255, 255)


def test_patch_preserves_background_and_mouth_variants_return_to_neutral():
    base = Image.new('RGB', (100, 100), '#e8bd99')
    parted = motion.patch_variant(base, Image.new('RGB', base.size, '#a06155'), [[400, 520, 600, 640]])
    opened = motion.patch_variant(base, Image.new('RGB', base.size, '#372a28'), [[400, 500, 600, 660]])
    assert parted.getpixel((10, 10)) == base.getpixel((10, 10))
    frames = list(motion.shot_frames(base, [parted, opened], 'speak', 30))
    assert len(frames) == 30
    assert frames[0].tobytes() == frames[-1].tobytes() == base.tobytes()
    assert frames[9].getpixel((50, 56))[0] < frames[6].getpixel((50, 56))[0]


def test_blink_switches_eyelid_cels_without_double_exposure():
    neutral = Image.new('RGB', (100, 100), '#e8bd99')
    closed = motion.patch_variant(neutral, Image.new('RGB', neutral.size, '#453023'), [[200, 300, 800, 440]])
    frames = list(motion.shot_frames(neutral, [closed], 'blink', 30))
    pixels = [frame.getpixel((50, 36)) for frame in frames]
    assert pixels[:13] == [neutral.getpixel((50, 36))]*13
    assert pixels[13:17] == [closed.getpixel((50, 36))]*4
    assert pixels[17:] == pixels[:13]


def test_speaking_cels_only_advance_inside_the_penuturs_audio_windows():
    neutral=Image.new('RGB',(100,100),'#e8bd99')
    box=[390,510,610,605]
    parted=motion.mouth_cel(neutral,box,'mouth_parted')
    opened=motion.mouth_cel(neutral,box,'mouth_open')
    assert opened.getpixel((2,2))==neutral.getpixel((2,2))
    assert parted.tobytes()!=opened.tobytes()
    frames=list(motion.shot_frames(neutral,[parted,opened],'speak',36,speech=[[4,14],[22,32]]))
    assert len(frames)==36
    assert all(frames[index].tobytes()==neutral.tobytes() for index in (0,3,14,21,32,35))
    assert all(frames[index].tobytes()!=neutral.tobytes() for index in (4,6,22,24))


def test_rejects_mismatched_sizes_and_too_few_frames():
    with pytest.raises(ValueError):
        motion.compose(Image.new('RGB', (10, 10)), Image.new('RGB', (20, 10)), 4)
    with pytest.raises(ValueError):
        motion.compose(Image.new('RGB', (10, 10)), Image.new('RGB', (10, 10)), 1)


def test_write_frames_creates_numbered_pngs(tmp_path):
    frames = [Image.new('RGB', (8, 8), (i, i, i)) for i in range(3)]
    paths = motion.write_frames(frames, tmp_path / 'out')
    assert [p.name for p in paths] == ['frame-0000.png', 'frame-0001.png', 'frame-0002.png']
    assert all(p.is_file() for p in paths)
