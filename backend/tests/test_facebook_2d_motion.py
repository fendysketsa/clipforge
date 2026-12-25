from PIL import Image, ImageDraw
import numpy as np
import pytest
import wave
import facebook_2d_motion as motion
import facebook_shot_motion as shot_motion
import facebook_dialogue_motion as face
from facebook_lip_contour import LipContour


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
    ImageDraw.Draw(neutral).line([(39,55),(47,57),(55,57),(60,55)],fill='#703e36',width=2)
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


def test_motion_tracks_move_each_subject_and_keep_the_rest_anchored():
    base=Image.new('RGB',(160,160),'#112831')
    base.paste('white',(25,40,48,78))
    base.paste('#e7b85d',(108,80,140,105))
    tracks=[dict(subject=actor,mode='lean',direction=direction) for actor,direction in
            (('CHAR_001','down'),('CHAR_002','right'))]
    regions=[dict(subject='CHAR_001',box=[80,150,385,580]),
             dict(subject='CHAR_002',box=[580,400,975,770])]
    warp=shot_motion.RasterMotion(base.size,tracks,regions)
    assert warp.frame(base,0).tobytes()==base.tobytes()
    assert warp.frame(base,.24).getpixel((80,100))==base.getpixel((80,100))
    assert all(value>.005 for value in warp.measure(base).values())
    with pytest.raises(ValueError,match='perubahan gerak'):
        warp.measure(Image.new('RGB',base.size,'gray'))


def test_word_aligned_mouth_shapes_respect_audio_pauses_and_narrator(tmp_path):
    path=tmp_path/'voice.wav'
    rate=48000
    pcm=np.zeros(3*rate,dtype=np.int16)
    boundaries=[(.1,.7,'papa'),(.9,1.4,'bibir'),(1.6,1.9,'kue')]
    for start,end,_ in boundaries:
        a,b=round(start*rate),round(end*rate)
        pcm[a:b]=(2400*np.sin(np.arange(b-a)*2*np.pi*190/rate)).astype(np.int16)
    with wave.open(str(path),'wb') as stream:
        stream.setparams((1,2,rate,0,'NONE','not compressed'))
        stream.writeframes(pcm.tobytes())
    plan=dict(dialogue_timing=[dict(speaker='CHAR_001',start=0,end=2.5,
        words=[dict(start=a,end=b,text=text) for a,b,text in boundaries]),dict(speaker='NARRATOR',start=2.5,end=3)])
    face.bind_audio_motion(plan,path,30)
    speaking,narrator=plan['dialogue_timing']
    poses=speaking['face_poses']
    assert len(poses)==75 and poses[24]==0 and poses[48-1]==0 and poses[-1]==0
    assert {'closed','open','wide','round'}<={face.SHAPES[pose] for pose in poses}
    assert 'face_poses' not in narrator


def test_shout_uses_wider_voiced_vowels_and_keeps_closures_and_pauses(tmp_path):
    path=tmp_path/'dialogue.wav'
    rate=48000
    pcm=np.zeros(rate*2,dtype=np.int16)
    phrase=(2600*np.sin(np.arange(rate//2)*2*np.pi*190/rate)).astype(np.int16)
    for second in range(2):
        pcm[second*rate+4800:second*rate+28800]=phrase
    with wave.open(str(path),'wb') as stream:
        stream.setparams((1,2,rate,0,'NONE','not compressed'))
        stream.writeframes(pcm.tobytes())
    turns=[dict(speaker='CHAR_001',start=i,end=i+1,delivery=delivery,
                words=[dict(start=i+.1,end=i+.6,text='bahaya')]) for i,delivery in enumerate(('neutral','shout'))]
    face.bind_audio_motion(dict(dialogue_timing=turns),path,30)
    neutral,loud=([face.SHAPES[pose] for pose in turn['face_poses']] for turn in turns)
    assert 'open' in neutral and 'shout_open' in loud
    assert neutral[-10:]==loud[-10:]==['rest']*10
    assert [i for i,pose in enumerate(neutral) if pose=='closed']==[i for i,pose in enumerate(loud) if pose=='closed']


def test_face_motion_only_changes_the_speaker_region():
    base=Image.new('RGB',(160,160),'#e8bd99')
    base.paste('#29232b',(13,52,53,57))
    base.paste('#29232b',(100,55,141,59))
    landmarks=dict(face=[35,190,435,685],mouth=[122,435,346,502])
    ImageDraw.Draw(base).line([(20,73),(37,76),(54,73)],fill='#703e36',width=2)
    motion=face.FaceMotion(base,landmarks,'worried')
    wide=motion.frame(base,face.SHAPES.index('wide'),8)
    rounded=motion.frame(base,face.SHAPES.index('round'),8)
    assert motion.frame(base,0,8) is base
    assert wide.tobytes()!=rounded.tobytes()
    assert wide.crop((80,0,160,160)).tobytes()==base.crop((80,0,160,160)).tobytes()


def test_side_view_uses_sloped_lip_line_and_preserves_the_face_outline():
    base=Image.new('RGB',(240,160),'#e8bd99')
    draw=ImageDraw.Draw(base)
    draw.polygon([(0,0),(28,0),(48,160),(0,160)],fill='#53614c')
    draw.line([(28,0),(48,160)],fill='#291b18',width=2)
    draw.line([(36,57),(53,60),(75,64),(90,66)],fill='#824637',width=2)
    contour=LipContour(base,[150,331,379,450])
    expected=np.interp(np.arange(36,91),[36,53,75,90],[57,60,64,66])
    assert np.max(np.abs(contour.seam-expected))<3
    after=base.copy()
    after.paste(contour.patch('open'),contour.region[:2])
    pixels=np.asarray(base)
    silhouette=np.all(pixels==[41,27,24],axis=-1)
    assert np.array_equal(np.asarray(after)[silhouette],pixels[silhouette])
    x=66
    dark=np.flatnonzero(np.asarray(after)[52:78,x,0]<150)
    assert len(dark)>=5 and np.all(np.diff(dark)==1)
    assert after.getpixel((90,66))==base.getpixel((90,66))


def test_lip_animation_rejects_a_crop_without_a_visible_lip_line():
    blank=Image.new('RGB',(100,100),'#e8bd99')
    with pytest.raises(ValueError,match='Garis bibir asli'):
        LipContour(blank,[390,510,610,605])


def test_write_frames_creates_numbered_pngs(tmp_path):
    frames = [Image.new('RGB', (8, 8), (i, i, i)) for i in range(3)]
    paths = motion.write_frames(frames, tmp_path / 'out')
    assert [p.name for p in paths] == ['frame-0000.png', 'frame-0001.png', 'frame-0002.png']
    assert all(p.is_file() for p in paths)


def test_long_shot_blinks_three_times_instead_of_freezing():
    neutral = Image.new('RGB', (100, 100), '#e8bd99')
    closed = motion.patch_variant(neutral, Image.new('RGB', neutral.size, '#453023'), [[200, 300, 800, 440]])
    frames = list(motion.shot_frames(neutral, [closed], 'blink', 300))
    assert len(frames) == 300
    # Three blinks, each holding the closed eyelid for four frames.
    assert sum(1 for frame in frames if frame.tobytes() == closed.tobytes()) == 12


def test_keyed_blinks_vary_between_shots_and_keep_the_approved_cel():
    first = motion.keyframes('blink', 150, key='SHOT_001')
    assert first == motion.keyframes('blink', 150, key='SHOT_001')
    assert first != motion.keyframes('blink', 150, key='SHOT_002')
    assert first[0] == (0, 0) and first[-1] == (149, 0)
    intervals = [(start, end) for (start, cel), (end, after) in zip(first, first[1:])
                 if cel == 1 and after == 0]
    assert len(intervals) >= 2
    neutral = Image.new('RGB', (48, 48), 'gray')
    closed = neutral.copy()
    ImageDraw.Draw(closed).line((18, 24, 30, 24), fill='black', width=2)
    frames = list(motion.shot_frames(neutral, [closed], 'blink', 150, key='SHOT_001'))
    assert len(frames) == 150
    assert all(frames[start].tobytes() == closed.tobytes() and
               frames[end].tobytes() == neutral.tobytes() for start, end in intervals)


def test_motion_regions_match_by_subject_not_model_order():
    import pytest
    import facebook_shot_motion as shot_motion

    tracks = [{'subject': 'CHAR_001'}, {'subject': 'PROP'}]
    regions = [{'subject': 'PROP', 'box': [100, 100, 400, 400]},
               {'subject': 'CHAR_001', 'box': [200, 200, 800, 800]}]
    assert shot_motion.verify_regions(tracks, regions) == regions
    with pytest.raises(ValueError, match='belum lengkap'):
        shot_motion.verify_regions(tracks, regions[:1])
    with pytest.raises(ValueError):
        shot_motion.verify_regions(tracks, [regions[0], {**regions[1], 'subject': 'PROP'}])


def test_cartoon_motion_modes_warp_without_neutral_frames():
    import facebook_shot_motion as shot_motion

    base = Image.new('RGB', (80, 80), 'white')
    ImageDraw.Draw(base).ellipse((25, 25, 55, 55), fill='black')
    regions = [{'subject': 'CHAR_001', 'box': [200, 200, 800, 800]}]
    for mode in ('bounce', 'nod', 'gesture'):
        tracks = [{'subject': 'CHAR_001', 'detail': 'the waving hand', 'mode': mode, 'direction': 'right'}]
        warp = shot_motion.RasterMotion(base.size, tracks, regions)
        assert warp.frame(base, .5).tobytes() != base.tobytes()
        assert warp.frame(base, 1.0).tobytes() == base.tobytes()
