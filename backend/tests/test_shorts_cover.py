import json
from copy import deepcopy
from pathlib import Path
import subprocess

from PIL import Image
import pytest

import shorts_cover as cover


@pytest.fixture
def media(tmp_path):
    video=tmp_path/'clip.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=1080x1920:r=30:d=20',
        '-f','lavfi','-i','sine=frequency=440:duration=20','-c:v','libx264','-preset','ultrafast',
        '-threads','1','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(video)],check=True)
    image=Image.new('RGB',(1080,1920),'white');image.paste('green',(0,0,540,1920));image.save(tmp_path/'clip_thumb.jpg')
    side=dict(output_format='vertical_short',thumbnail_strategy='rendered_video_frame',
        provenance=dict(output_sha256=cover.sha(video)),
        shorts_policy_compliance=dict(embedded_cover_frame_retained_as_fallback=True,
            thumbnail_strategy='custom_upload_with_rendered_frame_fallback'),
        render_quality_qc=dict(status='review_required',quality_gate_passed=False,requires_manual_review=True),
        editorial_framing=dict(human_review_required=True))
    video.with_suffix('.json').write_text(json.dumps(side))
    return video,side


def test_real_cover_preserves_audio_clock_and_existing_review_hold(media,tmp_path):
    import cv2
    video,side=media;previous=deepcopy(side);original=cover.sha(video)
    audit=cover.embed(video,side,may_replace=lambda:True,backup_dir=tmp_path/'before')
    assert audit['frame_count']==600 and audit['clock_preserved']
    assert cover.sha(video)!=original and cover.sha(tmp_path/'before/clip.mp4')==original
    assert side['render_quality_qc']==previous['render_quality_qc']
    assert side['editorial_framing']==previous['editorial_framing']
    assert side['thumbnail_strategy']=='embedded_shorts_cover_frame'
    assert side['provenance']['output_sha256']==cover.sha(video)
    assert json.loads(video.with_suffix('.json').read_text())==side
    cap=cv2.VideoCapture(str(video));cap.set(cv2.CAP_PROP_POS_MSEC,500);ok,first=cap.read()
    cap.set(cv2.CAP_PROP_POS_MSEC,2000);ok2,later=cap.read();cap.release()
    assert ok and ok2 and float(first[:,:,1].mean())>120 and float(later[:,:,0].mean())>200
    assert cover.audio_hash(video)==cover.audio_hash(tmp_path/'before/clip.mp4')
    assert cover.embed(video,side,may_replace=lambda:True) is None


@pytest.mark.parametrize('fault',['transfer','hash','poster'])
def test_repair_preserves_original_when_evidence_or_reservation_fails(media,fault):
    video,side=media;original=cover.sha(video)
    if fault=='hash':side['provenance']['output_sha256']='0'*64
    if fault=='poster':video.with_name('clip_thumb.jpg').unlink()
    with pytest.raises(ValueError):cover.embed(video,side,may_replace=lambda:fault!='transfer')
    assert cover.sha(video)==original and side['thumbnail_strategy']=='rendered_video_frame'


def test_upload_reservation_during_encoding_keeps_original_media_and_sidecar(media):
    video,side=media;original=cover.sha(video)
    original_sidecar=video.with_suffix('.json').read_bytes()
    calls=[]

    def unsubmitted():
        calls.append(True)
        return len(calls)==1

    with pytest.raises(ValueError,match='reservasi upload berubah'):
        cover.embed(video,side,may_replace=unsubmitted)
    assert len(calls)==2 and cover.sha(video)==original
    assert video.with_suffix('.json').read_bytes()==original_sidecar
    assert side['thumbnail_strategy']=='rendered_video_frame'
