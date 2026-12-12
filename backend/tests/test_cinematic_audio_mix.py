import subprocess
import wave

import numpy as np
import pytest

from cinematic_audio_mix import mix, speech_envelope, effect
from cinematic_media_qc import digest


def voice(tmp_path, seconds=1):
    path=tmp_path/'voice.wav'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'sine=frequency=440:sample_rate=48000:duration={seconds}',
                    '-c:a','pcm_s16le',str(path)],capture_output=True,check=True)
    return path


def test_mix_preserves_every_speech_sample_and_pads_only_silence(tmp_path):
    narration=voice(tmp_path); before=digest(narration)
    output=tmp_path/'mix.wav'
    result=mix(narration,output,[dict(shot_id='SHOT_001',start_frame=0,end_frame=60,
        performance=dict(sound_effects='sewing machine'))],60)
    with wave.open(str(output)) as stream:
        assert (stream.getnchannels(),stream.getframerate(),stream.getnframes())==(2,48000,96000)
        data=np.frombuffer(stream.readframes(96000),dtype='<i2').reshape(-1,2)
    assert result['narration_truncated'] is False and digest(narration)==before
    assert result['effects'][0]['kind']=='sewing_machine'
    assert np.max(np.abs(data[-24000:]))>10


def test_mix_cannot_hide_an_audio_overrun(tmp_path):
    narration=voice(tmp_path,3)
    with pytest.raises(ValueError,match='jangan potong'):
        mix(narration,tmp_path/'mix.wav',[],60)
    assert not (tmp_path/'mix.wav').exists()


def test_suspense_mix_changes_the_actual_bed_and_preserves_narration(tmp_path):
    narration=voice(tmp_path);before=digest(narration)
    warm=tmp_path/'warm.wav';suspense=tmp_path/'suspense.wav'
    mix(narration,warm,[],30)
    result=mix(narration,suspense,[],30,mood='suspense')
    assert result['music_mood']=='suspense' and result['narration_truncated'] is False
    assert digest(narration)==before and digest(warm)!=digest(suspense)
    with wave.open(str(suspense)) as stream:
        assert stream.getnframes()==48000


def test_background_ducks_when_real_speech_is_present_and_releases_smoothly():
    voice=np.r_[np.zeros(4800),np.full(4800,.15),np.zeros(48000)].astype(np.float32)
    envelope=speech_envelope(voice)
    assert envelope[0]==1 and envelope[5000]<.2 and envelope[-1]>.99
    assert max(np.diff(envelope))<.06


@pytest.mark.parametrize('description',['fabric rustle','sewing machine','footsteps','wind','rain','water'])
def test_supported_local_sounds_are_audible_finite_and_faded(description):
    data,kind=effect(description,1,42)
    assert kind and np.isfinite(data).all() and np.max(np.abs(data))>.001
    assert data[0]==0 and data[-1]==0


def test_unsupported_sound_requests_are_reported_without_fabricating_audio(tmp_path):
    result=mix(voice(tmp_path),tmp_path/'mix.wav',[dict(shot_id='SHOT_001',start_frame=0,end_frame=30,
        performance=dict(sound_effects='crowd speaking actual dialogue'))],30,music=False)
    assert result['effects']==[] and result['unsupported_sound_requests']==['crowd speaking actual dialogue']
