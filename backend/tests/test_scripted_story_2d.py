from ctypes.util import find_library
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
import numpy as np

from llm import AIConfig
import film_motion
from film_motion import inspect_world
from scripted_story_2d import ANIMATION_FPS, FPS, prepare_script, scene_frames, scene_script, stage_scene, synthesize_scene


def turn(name, text, gender='neutral'):
    return dict(speaker=name, text=text, gender=gender)


def test_authored_screenplay_drives_the_2d_speaker_poses():
    lines = [dict(turn('Rani', 'Lho, bukune kok neng kene?', 'female'), register='javanese',
                  delivery='tense', pause_ms=250),
             dict(turn('Bima', 'Tunggu, sampulnya berbeda.', 'male'), shot='reaction')]
    screenplay = '\n\n'.join([
        'JUDUL: Buku Itu',
        '### ADEGAN 1 — Temuan\nVISUAL: Rani dan Bima bertemu di kelas yang sudah sepi.\n'
        'ARAHAN SUTRADARA: set=school; time=dusk; Saling memandang.\n'
        'NARASI: Narasi simpanan ini bukan ucapan final.\nDIALOG JSON: ' + json.dumps(lines),
        '### ADEGAN 2 — Jejak\nVISUAL: Bima memperhatikan rak.\nNARASI: Mereka menemukan petunjuk baru.',
        '### ADEGAN 3 — Jawaban\nVISUAL: Rani menoleh.\nNARASI: Misterinya selesai.',
    ])
    production, expansion, sections, script, cast = prepare_script(screenplay, AIConfig(enabled=False), 30)
    assert production == screenplay
    assert expansion['expanded'] is False
    assert script[0] == lines
    assert cast['rani']['profile'] != cast['bima']['profile']

    staging = stage_scene(sections[0], script[0], cast, None)
    assert (staging['setting'], staging['time_of_day']) == ('school', 'dusk')
    sample = [[1, .5, 0, 0]]*70 + [[2, .8, 0, 0]]*70 + [[0, 0, 0, 0]]*20
    timings = [
        dict(start=0, end=70, speaker=1, delivery='tense', shot='auto'),
        dict(start=70, end=140, speaker=2, delivery='natural', shot='reaction'),
    ]
    frames = scene_frames(staging, sample, timings, index=1)
    actors_at = lambda index: frames[index]['production_scene']['actors']
    assert [actor['body_pose']['speaking'] for actor in actors_at(0)] == [True, False]
    assert [actor['body_pose']['speaking'] for actor in actors_at(70)] == [False, True]
    assert [actor['body_pose']['speaking'] for actor in actors_at(159)] == [False, False]
    direction = frames[70]['production_scene']['direction_frame']
    assert (direction['camera'], direction['lead'], direction['speaker']) == (
        'reaction', cast['rani']['id'], cast['bima']['id'])
    json.dumps(frames)  # Browser manifest contains only data, never voice handles or code.


def test_fiction_needs_a_conversation_but_an_article_preserves_narrator():
    sections = [dict(narration='Ini pembuka.'), dict(narration='Ini isi.'), dict(narration='Ini akhir.')]
    with pytest.raises(ValueError, match='percakapan'):
        scene_script(sections, factual=False)
    script, cast = scene_script(sections, factual=True)
    assert not cast
    assert script[1] == [turn('NARATOR', 'Ini isi.')]
    sections[1]['dialogue_turns'] = [turn('Rani', 'Dialog rekaan.')]
    with pytest.raises(ValueError, match='artikel faktual'):
        scene_script(sections, factual=True)


def test_pronunciation_and_pause_use_the_measured_voice_clock():
    class Recorder:
        sample_rate = 22050
        calls = []

        def speak(self, text, speaker, *, profile, delivery):
            self.calls.append((text, delivery))
            words = text.split()
            return np.full(self.sample_rate, .08), [
                SimpleNamespace(text=word, start=index/len(words), end=(index+1)/len(words))
                for index, word in enumerate(words)
            ]

    turns = [
        dict(turn('Rani', 'Lho, bukune di sini?', 'female'), spoken_text='Lo, buku ne di sini?',
             pause_ms=400, delivery='soft'),
        turn('Bima', 'Aku yang pindah.', 'male'),
    ]
    _, cast = scene_script([dict(dialogue_turns=turns)], factual=False)
    synth = Recorder()
    _, speech, subtitles, timeline = synthesize_scene(synth, turns, cast)
    assert synth.calls[0] == ('Lo, buku ne di sini?', 'soft')
    assert subtitles[0][2] == turns[0]['text']
    end, following = timeline[0]['end'], timeline[1]['start']
    assert following-end == round(.4*ANIMATION_FPS)
    assert all(row[0] == 0 for row in speech[end:following])


def test_neural_film_speech_reuses_exact_voice_and_timing(tmp_path, monkeypatch):
    import facebook_dialogue_motion
    import film_neural_voice

    requests = []

    async def save(text, voice, rate, audio, timings, **prosody):
        requests.append((voice, rate, prosody))
        audio.write_bytes(b'decoded by test stub')
        timings.write_text(f'1\n00:00:00,100 --> 00:00:00,900\n{text}\n')

    monkeypatch.setattr(facebook_dialogue_motion, 'save_word_speech', save)
    monkeypatch.setattr(film_neural_voice.subprocess, 'check_output',
                        lambda *_args, **_kwargs: np.full(48000, .08, dtype='<f4').tobytes())
    renderer = film_neural_voice.NeuralFilmSpeech(tmp_path)
    profile = ('id-ID-GadisNeural', 0, 1)
    pcm, words = renderer.speak('Bima.', 1, profile=profile)
    cached_pcm, cached_words = renderer.speak('Bima.', 1, profile=profile)
    assert len(requests) == 1
    assert np.array_equal(cached_pcm, pcm)
    assert cached_words == words
    renderer.speak('Bima.', 1, profile=profile, delivery='soft')
    assert len(requests) == 2


def test_neural_film_speech_refuses_missing_voice_instead_of_falling_back(tmp_path, monkeypatch):
    import facebook_dialogue_motion
    from film_neural_voice import NeuralFilmSpeech

    async def unavailable(*_args, **_kwargs):
        raise ConnectionError('synthetic outage')

    monkeypatch.setattr(facebook_dialogue_motion, 'save_word_speech', unavailable)
    with pytest.raises(RuntimeError, match='Suara neural .* belum tersedia'):
        NeuralFilmSpeech(tmp_path).speak('Bima.', 1)
    assert not list((tmp_path/'neural-speech').glob('*.npz'))


@pytest.mark.skipif(not find_library('espeak-ng'), reason='Installed in the backend image')
def test_speech_runtime_can_render_sequential_jobs_in_one_process():
    subprocess.run([sys.executable, '-c', '''
from local_character_motion import LocalSpeech

for speaker in (1, 0, 2):
    with LocalSpeech() as speech:
        pcm, phonemes = speech.speak('Buku itu dikembalikan ke meja.', speaker)
        assert pcm.size and phonemes
'''], cwd=Path(__file__).resolve().parents[1], check=True, capture_output=True, timeout=8)


def test_default_horror_preview_uses_the_same_2d_renderer_without_image_generation(monkeypatch):
    import api
    import long_animate
    import scripted_story_2d

    def reject_images():
        pytest.fail('The default horror preview should not call an image generator.')

    monkeypatch.setattr(long_animate, 'require_real_image_provider', reject_images)
    monkeypatch.setattr(scripted_story_2d, 'require_story_runtime', lambda: None)
    lines = [turn('Rani', 'Kamu dengar suara itu?'), turn('Bima', 'Tunggu, aku akan cek.')]
    sections = '\n\n'.join(
        f'### ADEGAN {i} — Malam {i}\n'
        'VISUAL: Rani dan Bima berdiri di jalan gelap sambil menatap jendela yang terbuka.\n'
        'ARAHAN SUTRADARA: set=street; time=night; move=static;\n'
        f'DIALOG JSON: {json.dumps(lines if i == 1 else [turn("Rani", f"Sudah menunggu {i} menit.")])}'
        for i in range(1, 4)
    )
    preview = api.build_storyboard_preview(api.StoryboardPreviewRequest(
        story_text=f'/horor\nJUDUL: Jejak di Jendela\n\n{sections}',
        ai_base_url='http://127.0.0.1:11434/v1', ai_model='local-writer',
    ))
    assert preview.animation_mode == 'local_procedural_2d_horror'
    assert preview.image_provider.ready and preview.image_provider.model == 'canvas_2d'
    assert preview.story_aspect_ratio == '16:9'


def test_scene_gestures_avoid_dead_arms_and_differ_between_talking_and_listening():
    turns = [turn('Rani', 'Lihat buku ini.', 'female'), turn('Bima', 'Aku mendengarkan.', 'male')]
    _, cast = scene_script([dict(dialogue_turns=turns)], factual=False)
    section = dict(title='Buku', visual='Rani dan Bima di kelas.',
                   property_direction='prop=book; prop_id=arsip;',
                   director_direction='set=school; time=day;')
    staging = stage_scene(section, turns, cast, None)
    sample = [[1, .7, 0, .4]]*60 + [[2, .6, 0, .3]]*60 + [[0, 0, 0, 0]]*20
    timings = [dict(start=0, end=60, speaker=1, delivery='firm', shot='auto'),
               dict(start=60, end=120, speaker=2, delivery='soft', shot='auto')]
    frames = scene_frames(staging, sample, timings, index=1)
    assert frames == scene_frames(staging, sample, timings, index=1)
    for frame in frames:
        for draw in frame['production_scene']['actors']:
            for arm in draw['body_pose']['arms']:
                assert arm['end'][1] <= film_motion.GROUND - film_motion.REST_DROP + 22
    speaking = frames[20]['production_scene']['actors'][0]['body_pose']
    listening = frames[80]['production_scene']['actors'][0]['body_pose']
    assert speaking['speaking'] and not listening['speaking']
    assert [tuple(arm['end']) for arm in speaking['arms']] != [
        tuple(arm['end']) for arm in listening['arms']]


def test_object_contact_and_identity_survive_pickup_handoff_and_release():
    turns = [turn('Rani','Ini bukunya.'), turn('Bima','Taruh di meja, ya.')]
    _,cast = scene_script([dict(dialogue_turns=turns)], factual=False)
    previous = None
    identity = None
    for index,(action,lead,owner) in enumerate(
            [('pick_up','Rani','CHAR_001'),('give','Rani','CHAR_002'),('put_down','Bima','')],1):
        section = dict(title='Buku',visual='Bima dan Rani di sekolah.',property_direction='prop=book; prop_id=arsip;',
                       director_direction=f'set=school; time=dusk; action={action}; actor={lead};')
        stage=stage_scene(section,turns,cast,previous)
        speech=[[1,.4,0,.2]]*120 + [[2,.4,0,.2]]*60 + [[0,0,0,0]]*30
        timings=[dict(start=0,end=120,speaker=1,delivery='firm',shot='insert'),
                 dict(start=120,end=180,speaker=2,delivery='soft',shot='two_shot')]
        frames=scene_frames(stage,speech,timings,index=index)
        report=inspect_world(frames,speech)
        assert report['contact_frames'] > 30
        assert frames[0]['production_scene']['direction_frame']['camera']=='two_shot'
        assert all(frame['production_scene']['direction_frame']['shot_id']==0 for frame in frames)
        obj=frames[-1]['production_scene']['object']
        assert obj['owner']==owner
        if identity is None:
            identity=obj['id']
        assert obj['id']==identity
        assert (obj['state']=='supported') == (not owner)
        previous=dict(stage,final_object=obj)
    frame = frames[0]['production_scene']
    frame['actors'].append(frame['actors'][0])
    with pytest.raises(ValueError,match='duplikat'):
        inspect_world(frames,speech)


def test_walking_pair_tracks_dialogue_and_returns_hand_to_rest():
    turns = [turn('Rani', 'Aku yang menanamnya.'), turn('Bima', 'Serius?')]
    _, cast = scene_script([dict(dialogue_turns=turns)], factual=False)
    stage = stage_scene(dict(title='Jalan pulang', visual='Rani dan Bima di jalan.',
                             director_direction='set=street; time=day; action=walk_together;',
                             property_direction='prop=none;'), turns, cast, None)
    speech = [[1, .7, 0., .3]] * 120 + [[2, .4, 0., .2]] * 60
    timings = [dict(start=0, end=120, speaker=1, delivery='natural', shot='auto', gesture='hand_to_chest'),
               dict(start=120, end=180, speaker=2, delivery='soft', shot='auto', gesture='nod')]
    frames = scene_frames(stage, speech, timings, index=1)
    inspect_world(frames, speech)
    poses = [frame['production_scene']['actors'] for frame in frames]
    assert all(actor['motion'] == 'walk_together' for actor in poses[0])
    for actor in range(2):
        for foot in range(2):
            assert max(row[actor]['body_pose']['feet'][foot][1] for row in poses) > 15
    assert poses[60][0]['body_pose']['arms'][0]['end'][1] < film_motion.GROUND - 230
    assert poses[118][0]['body_pose']['arms'][0]['end'][1] > film_motion.GROUND - 190
    assert poses[60][1]['body_pose']['gaze'] == -1
    assert poses[60][0]['body_pose']['gaze'] == 1
