"""Regression coverage for the renderer-owned plan used by local cron."""
import json

import pytest

import cron_local_story as local


def draft():
    return dict(
        title='Kotak yang Tertukar di Teras',
        caption='Cerita fiksi tentang Raka dan Nara yang memeriksa kotak sebelum acara warga mulai.',
        name='Raka', partner='Nara', setting='home', time='day', prop='box',
        meaning='Mengecek barang bersama menghindari pertukaran sebelum acara warga.',
        scenes=[
            dict(narration='Raka mengamati kotak itu. Yang harus dibawa ternyata berbeda.',
                 motion='observe', cue='mengamati kotak', expression='worried', outcome='Raka menyadari kotaknya tertukar.'),
            dict(narration='Siang itu di teras rumah, Raka bertanya pada Nara tentang kotak perlengkapan yang akan dibawa ke pertemuan warga.',
                 motion='talk', cue='bertanya pada Nara', expression='curious', outcome='Keduanya mengetahui kotak yang benar.'),
            dict(narration='Nara sudah mengenali kotak yang benar dari bentuknya. Raka menyerahkan kotak itu kepada Nara supaya hanya perlengkapan yang dibutuhkan yang dibawa ke pertemuan.',
                 motion='give', cue='menyerahkan kotak', expression='focused', outcome='Kotak berpindah dari Raka kepada Nara.'),
            dict(narration='Nara memegang kotak yang tepat. Raka berkata terima kasih. Waktu untuk acara masih cukup, dan mereka sepakat memeriksa barang bersama sebelum berangkat lain kali.',
                 motion='talk', cue='berkata terima kasih', expression='relieved', outcome='Nara memegang kotak siap dibawa, Raka merasa lega.'),
        ],
    )


def test_model_plans_the_story_and_renderer_owns_the_geometry():
    plan = local.compile_plan('Dua panitia menukar kotak sebelum acara warga.', 'job-example', draft())
    scenes = plan['production']['scenes']
    assert len(scenes) == 4 and plan['narration_provider'] == local.VOICE_PROVIDER
    assert scenes[2]['object']['to_x'] == scenes[3]['object']['from_x']
    assert scenes[2]['end_state'] == scenes[3]['initial_state']
    assert [scene['camera'] for scene in scenes] == ['wide', 'medium', 'medium', 'close']


def test_engine_rejects_missing_context_and_unstaged_object():
    raw = draft()
    raw['setting'] = 'school'
    with pytest.raises(ValueError, match='tempat dan waktu'):
        local.compile_plan('Dua panitia menukar kotak sebelum acara warga.', 'job', raw)
    raw = draft()
    raw['prop'] = 'phone'
    with pytest.raises(ValueError, match='properti'):
        local.compile_plan('Dua panitia menukar kotak sebelum acara warga.', 'job', raw)


def test_voice_uses_pocket_speech_and_word_timed_mouth_frames(monkeypatch, tmp_path):
    import numpy as np
    from types import SimpleNamespace

    from cinematic import local_voice

    class Speech:
        sample_rate = local_voice.RATE

        def __init__(self, lines, seed, cancel, **kwargs):
            assert lines and all(speaker and isinstance(text, str) for speaker, text in lines)

        def speak(self, text, speaker):
            pcm = np.zeros(self.sample_rate * 7, dtype=np.float32)
            pcm[1000:-1000] = .2
            words = [SimpleNamespace(text=word, start=.1 + i * .35, end=.1 + (i + 1) * .35)
                     for i, word in enumerate(text.split())]
            return pcm, words

    monkeypatch.setattr(local_voice, 'PocketFilmSpeech', Speech)
    narration = 'Raka berkata halo kepada semua yang hadir di ruangan.'
    stages = [dict(text=narration) for _ in range(4)]
    scenes = [dict(dialogue=[dict(speaker=1, text=narration)], direction=dict(action_cue='')) for _ in range(4)]
    track, segments, length = local.voice(stages, tmp_path, lambda *args: None, scenes=scenes)
    assert track.is_file() and segments and local.MIN_SECONDS <= length <= local.MAX_SECONDS
    assert all(len(stage['speech_frames']) and
               len({tuple(row[1:]) for row in stage['speech_frames']}) >= 3 for stage in stages)


def test_phrase_split_preserves_the_director_action_cue():
    text = draft()['scenes'][2]['narration']
    phrases = local.phrase_parts(text, 'Raka menyerahkan kotak itu')
    assert ' '.join(phrases) == text
    assert any('Raka menyerahkan kotak itu' in phrase for phrase in phrases)


def test_ollama_refuses_http_redirects(monkeypatch):
    class Response:
        status = 307

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ('127.0.0.1',11434)

        def request(self, method, path, body, headers):
            assert path == '/api/chat'
            assert not json.loads(body).get('api_key')

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setattr(local.http.client, 'HTTPConnection', Connection)
    with pytest.raises(ValueError, match='307'):
        local.ollama('/api/chat', {'model':local.MODEL})


def test_authored_episode_can_register_local_candidate_without_ollama(monkeypatch, tmp_path):
    from cron_local_episodes import EPISODES

    monkeypatch.setattr(local, 'resources_ready', lambda **kwargs: True)
    monkeypatch.delenv('AUTO_VIRAL_CRON_LOCAL_VISION_ENABLED', raising=False)
    monkeypatch.setattr(local, 'installed_model', lambda **kwargs: pytest.fail('Basic profile must not require Ollama'))
    title, script, narration = local.author(next(iter(EPISODES)), 'local-job')
    assert json.loads(script)['metadata']['provider'] == 'clipforge_local_episode'
    assert json.loads(script)['metadata']['model'] is None
    local.register_candidate(tmp_path, dict(start=0, end=31, duration=31, title=title, reason='Hasil render lokal',
                                            text=narration, narrative_arc_complete=True))
    result = json.loads((tmp_path/'candidates.json').read_text())
    assert result[0]['title'] == title and result[0]['text'] == narration and result[0]['score'] == 0


def test_catalogue_uses_exact_dialogue_and_approaches_when_named():
    from cron_local_episodes import EPISODES
    from local_character_motion import split_speakers

    plans = [local.compile_plan(topic, 'local-job', draft)['production']['scenes']
             for topic, (_, draft) in EPISODES.items()]
    for scenes in plans:
        parts = [part for scene in scenes for part in split_speakers(scene['narration'], scene['dialogue'])]
        assert any(speaker for speaker,_ in parts)
    _, context, _, ending = plans[0]
    walker = context['actors'][1]
    assert walker['motion'] == 'walk' and walker['to_x'] < walker['from_x']
    assert context['dialogue'][0]['speaker'] == 1 and ending['dialogue'][0]['speaker'] == 2


def test_frame_clock_closes_mouth_during_silence_and_narration():
    import numpy as np
    from local_character_motion import mouth_frames

    rate = 44100
    audio = np.full(8*1470, .2, dtype=np.float32)
    audio[6*1470:] = 0
    phones = [(0, 'm'), (.065, 'a'), (.133, 'u')]
    shape = mouth_frames(audio, rate, phones, speaker=2)
    assert shape[0][0] == 2 and shape[0][1] < .1
    assert shape[2][1] > .8 and shape[4][2] > .7
    assert shape[6:] == [[0]*4]*2
    assert mouth_frames(audio, rate, phones, speaker=0) == [[0]*4]*8


@pytest.mark.parametrize('end', [60, -60, 115])
def test_walking_keeps_support_foot_fixed_in_world_space(end):
    from local_character_motion import walking_pose

    contacts = set()
    for index in range(1, 100):
        progress = index/100
        feet = walking_pose(0, end, progress)
        support = next(side for side,(_,lift) in enumerate(feet) if lift == 0)
        contacts.add(support)
        world_x = feet[support][0]+end*progress
        previous = walking_pose(0, end, (index-1)/100)
        if previous[support][1] == 0:
            assert world_x == pytest.approx(previous[support][0]+end*((index-1)/100), abs=.001)
    assert contacts == {0,1}
    assert walking_pose(0, end, 1) == [[-25,0],[25,0]]
