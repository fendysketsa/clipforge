import json
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path

import pytest
from PIL import Image

import facebook_visual_quality as quality


def test_interrupted_detail_review_resumes_only_matching_media(tmp_path,monkeypatch):
    path=tmp_path/'subject.png';Image.new('RGB',(100,160),'teal').save(path)
    monkeypatch.setattr(quality,'rejected_pattern',lambda frame:None)
    monkeypatch.setattr(quality,'ensure_model',lambda:'installed-model-digest')
    monkeypatch.setattr(quality,'generation_gpu',lambda **kwargs:nullcontext())
    monkeypatch.setattr(quality,'unload_models',lambda:None)
    calls=[];offline=[True]
    def inspect(route,payload,timeout):
        calls.append(payload)
        if offline[0] and len(calls)>=3:raise OSError('interrupted transport')
        raw=(dict(verdict='CLEAN',defect_type='NONE',confidence=.97,observation='Coherent connected surface.')
             if payload['format']==quality.DETAIL_SCHEMA else verdict())
        return dict(message=dict(content=json.dumps(raw)))
    monkeypatch.setattr(quality,'call',inspect)
    with pytest.raises(quality.VisualInspectionUnavailable):quality.review(path,'test subject')
    checkpoint=json.loads(path.with_suffix('.png.visual-progress.json').read_text())
    assert len(checkpoint['detail_reviews'])==2
    # The failing crop was retried in-run before the checkpoint was kept.
    assert len(calls)==2+quality.LOCAL_ATTEMPTS
    offline[0]=False
    resume_calls=len(calls)
    stamp=quality.review(path,'test subject')
    assert len(stamp['detail_reviews'])==18 and len(calls)==resume_calls+17
    assert all(request['options']['num_ctx']>=8192 for request in calls)
    quality.verify(path,stamp,'test subject')
    Image.new('RGB',(100,160),'blue').save(path)
    quality.review(path,'test subject')
    assert len(calls)==resume_calls+17+19


def test_transient_transport_failure_is_retried_without_losing_checkpoint(tmp_path,monkeypatch):
    path=tmp_path/'subject.png';Image.new('RGB',(100,160),'teal').save(path)
    monkeypatch.setattr(quality,'rejected_pattern',lambda frame:None)
    monkeypatch.setattr(quality,'ensure_model',lambda:'installed-model-digest')
    monkeypatch.setattr(quality,'generation_gpu',lambda **kwargs:nullcontext())
    monkeypatch.setattr(quality,'unload_models',lambda:None)
    calls=[];failed=[False]
    def inspect(route,payload,timeout):
        calls.append(payload)
        if not failed[0]:
            failed[0]=True;raise ConnectionResetError('local socket reset')
        raw=(dict(verdict='CLEAN',defect_type='NONE',confidence=.97,observation='Coherent connected surface.')
             if payload['format']==quality.DETAIL_SCHEMA else verdict())
        return dict(message=dict(content=json.dumps(raw)))
    monkeypatch.setattr(quality,'call',inspect)
    report=quality.review(path,'test subject')
    assert len(report['detail_reviews'])==18
    assert len(calls)==20  # 18 crops + whole image + one retried request


def test_operator_interrupt_is_never_reported_as_visual_outage(tmp_path,monkeypatch):
    path=tmp_path/'scene.png'
    def generate(text,seed):path.write_bytes(str(seed).encode())
    def interrupted(*args,**kwargs):raise InterruptedError('Produksi Facebook dijeda atau dihentikan.')
    monkeypatch.setattr(quality,'review',interrupted)
    with pytest.raises(InterruptedError):
        quality.checked_asset(path,'scene','prompt',7,generate)


def test_unexpected_oserror_keeps_its_cause(tmp_path,monkeypatch):
    path=tmp_path/'scene.png'
    def generate(text,seed):path.write_bytes(str(seed).encode())
    def denied(*args,**kwargs):raise PermissionError(13,'read-only output')
    monkeypatch.setattr(quality,'review',denied)
    with pytest.raises(quality.VisualInspectionUnavailable) as caught:
        quality.checked_asset(path,'scene','prompt',7,generate)
    assert isinstance(caught.value.__cause__,PermissionError)
    assert 'PermissionError' in str(caught.value)


def test_gpu_busy_keeps_its_actionable_message(tmp_path,monkeypatch):
    from gpu_lease import GenerationBusyError
    path=tmp_path/'scene.png'
    def generate(text,seed):path.write_bytes(str(seed).encode())
    def busy(*args,**kwargs):
        raise GenerationBusyError('GPU lokal sedang dipakai generator lain; pekerjaan tetap ditahan.')
    monkeypatch.setattr(quality,'review',busy)
    with pytest.raises(quality.VisualInspectionUnavailable,match='GPU lokal sedang dipakai'):
        quality.checked_asset(path,'scene','prompt',7,generate)


def verdict(passed=True):
    checks={key:True for key in quality.CHECKS}
    if not passed:checks['connections']=False
    return dict(decision='PASS' if passed else 'REPAIR',confidence=.97,checks=checks,
                defects=[] if passed else ['Detached scrap at the arm joint.'],
                evidence=['The close-up shows the surface and joint clearly.'])


@pytest.mark.parametrize('expanded_passes',[True,False])
def test_rejected_crop_requires_an_independent_expanded_view(tmp_path,monkeypatch,expanded_passes):
    path=tmp_path/'subject.png';Image.new('RGB',(100,160),'teal').save(path)
    monkeypatch.setattr(quality,'rejected_pattern',lambda frame:None)
    monkeypatch.setattr(quality,'ensure_model',lambda:'installed-model-digest')
    monkeypatch.setattr(quality,'generation_gpu',lambda **kwargs:nullcontext())
    monkeypatch.setattr(quality,'unload_models',lambda:None)
    calls=[]
    def inspect(route,payload,timeout):
        calls.append(payload)
        passed=len(calls)>1 and expanded_passes
        raw=(dict(verdict='CLEAN' if passed else 'DEFECT',defect_type='NONE' if passed else 'ANATOMY',
            confidence=.97,observation='Full context shows coherent anatomy.' if passed else 'The cropped fingers appear fused.')
            if payload['format']==quality.DETAIL_SCHEMA else verdict())
        return dict(message=dict(content=json.dumps(raw)))
    monkeypatch.setattr(quality,'call',inspect)
    if expanded_passes:
        report=quality.review(path,'test subject')
        quality.verify(path,report,'test subject')
        first=report['detail_reviews'][0]
        assert first['initial_result']['accepted'] is False and first['result']['accepted'] is True
        assert first['verification_region']['width']>first['region']['width']
        assert len(calls)==20
    else:
        with pytest.raises(quality.VisualQualityRejected):quality.review(path,'test subject')
        assert len(calls)==2


@pytest.mark.parametrize('change',[{'confidence':.89},{'confidence':True},{'evidence':[]},
    {'checks':{}},{'defects':['detached piece']},{'decision':'UNKNOWN'}])
def test_uncertain_or_inconsistent_result_never_passes(change):
    response=verdict();response.update(change)
    try:assert quality.validate_result(response,moving=False)['accepted'] is False
    except ValueError:pass


def test_image_review_has_overlapping_closeups_for_any_subject(tmp_path):
    path=tmp_path/'robot.png';Image.new('RGB',(1000,1600),'teal').save(path)
    assert len(quality.image_views(path))==5


def test_one_visual_repair_is_persisted_and_accepted_asset_reused(tmp_path,monkeypatch):
    path=tmp_path/'image.png';generated=[];reviews=[]
    def generate(text,seed):
        generated.append((text,seed));path.write_bytes(str(seed).encode())
    def review(*args,**kwargs):
        reviews.append(kwargs)
        if len(reviews)==1:raise quality.VisualQualityRejected(verdict(False))
        return {'result':verdict()}
    monkeypatch.setattr(quality,'review',review)
    params=dict(path=path,context='Robot with four intentionally jointed arms.',prompt='original action',
                seed=12,generate=generate,contract={'models':({'name':'local-model'},)})
    quality.checked_asset(**params)
    quality.checked_asset(**params)
    assert len(generated)==2 and generated[0][1]==12 and generated[1][1]==104741
    assert 'Detached scrap' in generated[1][0]
    assert reviews[1]['reference']==path.with_name('image.rejected.png')
    state=json.loads(path.with_suffix('.png.visual-state.json').read_text())
    assert state['repairs']==1


def test_second_bad_result_stays_held_on_every_resume(tmp_path,monkeypatch):
    path=tmp_path/'scene.png';generated=[]
    def generate(text,seed):generated.append(seed);path.write_bytes(str(seed).encode())
    def rejected(*a,**k):raise quality.VisualQualityRejected(verdict(False))
    monkeypatch.setattr(quality,'review',rejected)
    for _ in range(3):
        with pytest.raises(quality.VisualQualityRejected):
            quality.checked_asset(path,'scene','scene prompt',7,generate)
    assert generated==[7,104736]


def test_model_outage_preserves_picture_and_does_not_consume_repair(tmp_path,monkeypatch):
    path=tmp_path/'scene.png';calls=[]
    def generate(text,seed):calls.append(seed);path.write_bytes(b'generated image')
    def offline(*a,**k):raise ConnectionError('vision is offline')
    monkeypatch.setattr(quality,'review',offline)
    with pytest.raises(ConnectionError):quality.checked_asset(path,'scene','scene prompt',7,generate)
    monkeypatch.setattr(quality,'review',lambda *a,**k:{'result':verdict()})
    quality.checked_asset(path,'scene','scene prompt',7,generate)
    assert calls==[7]


def test_interrupted_repair_resumes_same_variant(tmp_path,monkeypatch):
    path=tmp_path/'scene.png';calls=[];review_calls=[]
    def generate(text,seed):
        calls.append(seed)
        if len(calls)==2:raise ConnectionError('generator stopped')
        path.write_bytes(str(seed).encode())
    def review(*a,**k):
        review_calls.append(True)
        if len(review_calls)==1:raise quality.VisualQualityRejected(verdict(False))
        return {'result':verdict()}
    monkeypatch.setattr(quality,'review',review)
    with pytest.raises(ConnectionError):quality.checked_asset(path,'scene','prompt',42,generate)
    quality.checked_asset(path,'scene','prompt',42,generate)
    assert calls==[42,104771,104771]


def test_visual_receipt_is_bound_to_pixels_context_reference_and_policy(tmp_path):
    path=tmp_path/'image.png';path.write_bytes(b'image');reference=tmp_path/'ref.png';reference.write_bytes(b'reference')
    report=dict(identity=dict(version=quality.VERSION,policy_sha256=quality.digest(quality.__file__),
        media_sha256=quality.digest(path),context='animal',reference_sha256=quality.digest(reference),
        moving=False,model_digest='sha256:local-model',signature_assets=quality.signature_assets()),result=verdict(),detail_reviews=[
            dict(region=dict(x=x,y=y,width=.5,height=.3),result=verdict())
            for y in (0,.14,.28,.42,.56,.70) for x in (0,.25,.5)])
    quality.verify(path,report,'animal',reference=reference)
    for field,value in [('media_sha256','changed'),('context','different subject'),('policy_sha256','old'),
                        ('reference_sha256','changed')]:
        changed=deepcopy(report);changed['identity'][field]=value
        with pytest.raises(ValueError):quality.verify(path,changed,'animal',reference=reference)
    report['detail_reviews'].pop()
    with pytest.raises(ValueError,match='Close-up'):quality.verify(path,report,'animal',reference=reference)


def test_still_temporal_check_is_not_applicable_but_video_requires_it():
    still=verdict();still['checks']['temporal_coherence']=False
    assert quality.validate_result(still,moving=False)['accepted'] is True
    assert quality.validate_result(still,moving=True)['accepted'] is False


def test_literal_no_defects_is_normalized_but_positive_prose_is_not():
    result=verdict();result['defects']=['none']
    assert quality.validate_result(result,moving=False)['accepted'] is True
    result['defects']=['This image has excellent surface quality.']
    assert quality.validate_result(result,moving=False)['accepted'] is False


def test_vision_endpoint_can_never_silently_become_paid_or_external(monkeypatch):
    monkeypatch.setenv('FACEBOOK_VISUAL_OLLAMA_URL','https://remote.example/v1')
    with pytest.raises(ValueError,match='lokal'):quality.endpoint()


def test_confirmed_rejected_seam_is_detected_at_different_positions():
    import cv2,numpy as np
    bad=cv2.imread(str(quality.SIGNATURES/'rejected-joint.png'))
    good=cv2.imread(str(quality.SIGNATURES/'clean-joint.png'))
    # Large canvases normalize to the same reference scale without relying on
    # the original boy's image coordinates or requiring a human subject.
    for x,y in [(200,800),(1100,2400)]:
        rejected=np.full((4096,2304,3),180,np.uint8)
        clean=rejected.copy();h,w=bad.shape[:2]
        rejected[y:y+h,x:x+w]=bad;clean[y:y+h,x:x+w]=good
        assert quality.rejected_pattern(rejected) is not None
        assert quality.rejected_pattern(clean) is None


def test_user_rejected_hand_cannot_pass_at_other_positions():
    import cv2,numpy as np
    bad=cv2.imread(str(quality.SIGNATURES/'rejected-hand.png'))
    good=cv2.imread(str(quality.SIGNATURES/'clean-hand.png'))
    for x,y in ((20,200),(350,700)):
        rejected=np.full((1024,576,3),180,np.uint8)
        clean=rejected.copy();h,w=bad.shape[:2]
        rejected[y:y+h,x:x+w]=bad;clean[y:y+h,x:x+w]=good
        hit=quality.rejected_pattern(rejected)
        assert hit and hit['type']=='confirmed_hand_defect'
        assert quality.rejected_pattern(clean) is None


def test_temporal_closeups_include_middle_and_end_pixels(tmp_path):
    import base64,io
    path=tmp_path/'first.png';Image.new('RGB',(100,160),'red').save(path)
    later=[Image.new('RGB',(100,160),'green'),Image.new('RGB',(100,160),'blue')]
    views=quality.detail_views(path,temporal_frames=later)
    assert len(views)==18
    strip=Image.open(io.BytesIO(base64.b64decode(views[0][1])))
    assert strip.size==(150,48)
    assert strip.getpixel((10,20))[0]>200
    assert strip.getpixel((75,20))[1]>90
    assert strip.getpixel((140,20))[2]>200
