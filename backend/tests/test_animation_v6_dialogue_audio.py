from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import wave

from fastapi import FastAPI
from fastapi.testclient import TestClient
import numpy as np
from PIL import Image

from inspiration_api import create_router

DEMO = Path(__file__).resolve().parents[2]/'productions'/'v6-demos'


def recording(length=1):
    rate = 16_000
    clock = np.arange(int(rate*length))/rate
    spoken = ((clock > .02) & (clock < .18)) | ((clock > .79) & (clock < .9))
    signal = np.rint(np.sin(clock*2*np.pi*220)*.26*spoken*32767).astype('<i2')
    data = BytesIO()
    with wave.open(data, 'wb') as out:
        out.setparams((1,2,rate,0,'NONE','not compressed'))
        out.writeframes(signal.tobytes())
    return data.getvalue()


def project_options():
    data = json.loads((DEMO/'bisik-cahaya.json').read_bytes())
    data['max_seconds'] = 2
    story = data['story']
    story['characters'] = story['characters'][:1]
    scene = story['scenes'][0]
    scene.update(seconds=1.5, actors=['jati'], placements=[], actions=[], motes=None,
                 dialogue=[dict(actor='jati', text='Mama, O.', start=.25, end=1.25)],
                 shots=[dict(id='salam', framing='close', subject='jati', purpose='Periksa gerak mulut.')])
    return data


def test_recorded_take_updates_image_view_and_muxes_without_moving_cue(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    app = FastAPI()
    app.include_router(create_router(tmp_path, start_cron=False))
    options = project_options()
    with TestClient(app) as client:
        base = '/api/inspiration/projects'
        created = client.post(base+'?plan_only=true', json={'animation_v6':options}).raise_for_status().json()
        project = f"{base}/{created['id']}"
        v6 = project+'/animation-v6'
        slot = v6+'/dialogue-audio/beranda/1'
        still = v6+'/image-view/1/middle'
        kit = json.loads((DEMO/'character-kits/jati.json').read_bytes())
        client.put(v6+'/rigs/jati',json=kit).raise_for_status()
        client.put(v6+'/rig-preview?enabled=true').raise_for_status()
        original = client.get(still).raise_for_status().content
        assert client.get(slot).status_code == 404
        assert client.put(slot,files={'audio':('wrong.wav',b'not wav')}).status_code == 422
        assert client.put(slot,files={'audio':('long.wav',recording(1.5))}).status_code == 422
        client.put(slot,files={'audio':('take.wav',recording(),'audio/wav')}).raise_for_status()
        with wave.open(BytesIO(client.get(slot).raise_for_status().content), 'rb') as spoken:
            assert spoken.getframerate() == spoken.getnframes() == 48_000
        line, = client.get(v6+'/image-view').raise_for_status().json()['scenes'][0]['dialogue']
        assert (line['start'],line['end'],line['recorded']) == (6,30,True)
        png = client.get(still).raise_for_status().content
        assert png != original
        with Image.open(BytesIO(png)) as image:
            pixels = sha256(image.tobytes()).hexdigest()
        client.post(project+'/run',json={}).raise_for_status()
        result = client.get(project).raise_for_status().json()
        assert result['status'] == 'completed', result['stages']
        qc = client.get(project+'/stages/qc').raise_for_status().json()['checkpoint']
        assert qc['dialogue_audio']['decoded_frames'] == 36 and qc['dialogue_audio']['av_difference_seconds'] < .002
        assert not qc['unrecorded_dialogue']
        render = client.get(project+'/stages/render').raise_for_status().json()['checkpoint']
        assert pixels == render['shots'][0]['images']['middle']['rgb_sha256']
        mp4 = tmp_path/'checked-voice.mp4'
        mp4.write_bytes(client.get(v6+'/animatic').raise_for_status().content)
        pcm = np.frombuffer(subprocess.check_output([
            'ffmpeg','-v','error','-i',str(mp4),'-map','0:a:0','-ac','1','-f','s16le','pipe:1',
        ]),dtype='<i2').astype(np.float32)/32768
        assert np.abs(pcm[15_000:19_000]).max() > .1
        assert np.abs(pcm[25_000:43_000]).max() < .002
        options['story']['scenes'][0]['dialogue'][0]['text'] = 'Naskah sudah diganti.'
        client.put(v6+'/storyboard',json=options['story']).raise_for_status()
        assert client.get(slot).status_code == 404
        assert client.get(v6+'/animatic').status_code == 404


def test_removing_take_keeps_the_authored_line(tmp_path, monkeypatch):
    monkeypatch.setenv('INSPIRATION_ENABLED', 'true')
    app = FastAPI()
    app.include_router(create_router(tmp_path,start_cron=False))
    with TestClient(app) as client:
        base = '/api/inspiration/projects'
        created = client.post(base+'?plan_only=true',json={'animation_v6':project_options()}).raise_for_status().json()
        v6 = f"{base}/{created['id']}/animation-v6"
        slot = v6+'/dialogue-audio/beranda/1'
        client.put(slot,files={'audio':('take.wav',recording())}).raise_for_status()
        client.delete(slot).raise_for_status()
        assert client.get(slot).status_code == 404
        line, = client.get(v6+'/image-view').raise_for_status().json()['scenes'][0]['dialogue']
        assert line['text'] == 'Mama, O.' and not line['recorded']
