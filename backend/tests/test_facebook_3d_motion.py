from copy import deepcopy
from pathlib import Path
import json

import pytest

import facebook_3d_motion as motion
from gpu_lease import generation_gpu


@pytest.fixture(autouse=True)
def isolate_host_gateway_control(monkeypatch):
    monkeypatch.setattr('local_video_gateway_runtime.synchronize',lambda:dict(state='held'))


def test_native_video_frames_cover_duration_and_preserve_image_conditioning(tmp_path):
    source=tmp_path/'source.png';output=tmp_path/'native.avi'
    args=motion.command(source,output,'Same 3D character gently raises one hand.',2.0,42,256,448)
    assert args[args.index('-i')+1]==str(source)
    assert args[args.index('--video-frames')+1]=='33'
    assert args[args.index('--fps')+1]=='16'
    assert '--offload-to-cpu' in args and '--stream-layers' in args
    assert not any('sdxl' in item.casefold() for item in args)
    assert 'flat 2d drawing' in args[args.index('-n')+1]


def test_high_resolution_shot_keeps_timeline_with_bounded_native_chunks(tmp_path,monkeypatch):
    source=tmp_path/'source.png';source.write_bytes(b'reference')
    output=tmp_path/'shot.mp4';seconds=[]
    def checked(path,context,prompt,seed,generate,**kwargs):
        seconds.append(kwargs['contract']['seconds'])
        path.write_bytes(b'video')
        path.with_suffix('.motion.json').write_text('{}')
        return {'passed':True}
    monkeypatch.setattr('facebook_visual_quality.checked_asset',checked)
    monkeypatch.setattr(motion.subprocess,'check_output',lambda *a,**k:b'{"streams":[{"nb_read_frames":"30"}]}')
    def run(args,**kwargs):Path(args[-1]).write_bytes(b'artifact')
    monkeypatch.setattr(motion.subprocess,'run',run)
    monkeypatch.setattr('cinematic_media_qc.require_shot',lambda *a,**k:{'passed':True})
    report=motion.render_shot(source,output,'Natural head movement with hands kept on desk.',90,42)
    assert seconds==[1.0,1.0,1.0]
    assert sum(row['frames'] for row in report['segments'])==90


@pytest.mark.parametrize('seconds,seed,width,height',[(0,42,256,448),(8,42,256,448),
    (2,-1,256,448),(2,42,1080,1920),(float('nan'),42,256,448)])
def test_native_limits_stop_before_allocating_models(seconds,seed,width,height):
    with pytest.raises(ValueError):
        motion.command(Path('source.png'),Path('output.avi'),'motion',seconds,seed,width,height)


def test_motion_requires_explicit_body_direction_and_keeps_cast_script():
    p={'production':{'characters':[{'id':'A','appearance':'Original blue-shirt 3D child.'}],
        'scenes':[{'narration':'Ia mengangkat tangan.', 'shots':[{'motion_prompt':
            'The same 3D child slowly raises his hand without changing his face.'}]}]}}
    before=deepcopy(p);result=motion.prepare(p)
    assert p==before and result['production']['characters']==p['production']['characters']
    assert motion.active(result)
    del p['production']['scenes'][0]['shots'][0]['motion_prompt']
    with pytest.raises(ValueError,match='gerak tubuh'):motion.prepare(p)


def test_missing_models_cannot_become_camera_only_video(tmp_path,monkeypatch):
    monkeypatch.setenv('FACEBOOK_VIDEO_MODEL_DIR',str(tmp_path))
    with pytest.raises(ValueError,match='belum lengkap'):motion.verify_models()
    assert motion.capabilities()['still_fallback'] is False
    assert motion.capabilities()['paid_fallback'] is False


def test_gpu_lock_excludes_another_generator_and_releases_after_error(tmp_path):
    lock=tmp_path/'gpu.lock'
    with generation_gpu(timeout=0,path=lock):
        with pytest.raises(TimeoutError):
            with generation_gpu(timeout=0,path=lock):pytest.fail('parallel GPU owner')
    with generation_gpu(timeout=0,path=lock):pass


def test_checked_asset_rejects_tampering(tmp_path):
    path=tmp_path/'weight';path.write_bytes(b'changed');s=path.stat()
    with pytest.raises(ValueError,match='Checksum'):
        motion.checked_asset(str(path),s.st_size,s.st_mtime_ns,s.st_ino,'0'*64)


def test_wan_adapter_changes_only_conv_metadata_and_preserves_payload(tmp_path):
    import struct
    from local_video_models import adapt_wan
    def text(value):
        data=value.encode();return struct.pack('<Q',len(data))+data
    header=b'GGUF'+struct.pack('<IQQ',3,2,0)
    for name,channels,offset in [('patch_embedding.weight',16,0),('vace_patch_embedding.weight',96,64)]:
        header+=text(name)+struct.pack('<I5QIQ',5,2,2,1,channels,1536,0,offset)
    padding=b'\0'*((-len(header))%32)
    payload=bytes(range(256))*8
    source=tmp_path/'source.gguf';source.write_bytes(header+padding+payload)
    checksum=motion.digest(source);target=tmp_path/'native.gguf'
    assert adapt_wan(source,target,checksum)==target
    assert motion.digest(source)==checksum
    data=target.read_bytes()
    assert data.endswith(payload)
    receipt=json.loads(target.with_suffix('.json').read_text())
    assert receipt['tensor_payload_unchanged'] is True
    assert receipt['changes'][0]['runtime_shape']==[2,2,1,24576]
    before=target.stat().st_mtime_ns
    adapt_wan(source,target,checksum)
    assert target.stat().st_mtime_ns==before
    # A corrupted cached conversion is rebuilt from the immutable source.
    target.write_bytes(b'corrupt')
    adapt_wan(source,target,checksum)
    assert target.read_bytes()==data
    with pytest.raises(ValueError,match='immutable'):
        adapt_wan(source,source,checksum)


def test_unreviewed_model_files_never_make_motion_ready(tmp_path,monkeypatch):
    monkeypatch.setenv('FACEBOOK_VIDEO_MODEL_DIR',str(tmp_path/'models'))
    result=motion.gateway_readiness()
    assert result['ready'] is False and result['motion_verified'] is False


def test_pipeline_identity_includes_the_actual_visual_review_policy(monkeypatch):
    import facebook_visual_quality as quality
    before=motion.pipeline_digest()
    original=motion.digest
    monkeypatch.setattr(motion,'digest',lambda path:'changed-policy' if path==quality.__file__ else original(path))
    assert motion.pipeline_digest()!=before


def test_old_boolean_only_art_acceptance_cannot_approve_updated_pipeline(tmp_path,monkeypatch):
    model_dir=tmp_path/'models';model_dir.mkdir()
    artifact=tmp_path/'accepted.mp4';artifact.write_bytes(b'old artifact')
    (tmp_path/'motion-acceptance.json').write_text(json.dumps(dict(version=motion.VERSION,
        motion_kind=motion.MOTION,style_preserved=True,body_motion_verified=True,
        model_sha256=motion.ASSETS[0]['sha256'],artifact=str(artifact),artifact_sha256=motion.digest(artifact))))
    monkeypatch.setattr(motion,'model_dir',lambda:model_dir)
    monkeypatch.setattr(motion,'capabilities',lambda:dict(native_runtime_installed=True,
        model_files_present=True,graphics_runtime_installed=True))
    assert motion.gateway_readiness()['ready'] is False


def test_verified_motion_cannot_skip_missing_graphics_runtime(tmp_path,monkeypatch):
    model_dir=tmp_path/'models';model_dir.mkdir()
    artifact=tmp_path/'accepted.mp4';artifact.write_bytes(b'previously verified motion')
    proof=dict(version=motion.VERSION,motion_kind=motion.MOTION,style_preserved=True,
        body_motion_verified=True,model_sha256=motion.ASSETS[0]['sha256'],
        artifact=str(artifact),artifact_sha256=motion.digest(artifact),pipeline_sha256=motion.pipeline_digest(),
        temporal_qc={'passed':True},visual_quality={'passed':True},context='Observed local motion test')
    monkeypatch.setattr('cinematic_media_qc.verify_shot',lambda *a:None)
    monkeypatch.setattr('facebook_visual_quality.verify',lambda *a,**k:None)
    (tmp_path/'motion-acceptance.json').write_text(json.dumps(proof))
    monkeypatch.setattr(motion,'model_dir',lambda:model_dir)
    monkeypatch.setattr(motion,'capabilities',lambda:dict(native_runtime_installed=True,
        model_files_present=True,graphics_runtime_installed=False))
    result=motion.gateway_readiness()
    assert result['motion_verified'] is True
    assert result['ready'] is False


def test_old_gateway_cannot_claim_new_finishing_is_ready(monkeypatch):
    import io
    monkeypatch.setattr(motion,'urlopen',lambda *a,**k:io.BytesIO(json.dumps(
        dict(version=motion.VERSION,ready=True)).encode()))
    with pytest.raises(ValueError,match='sebelum narasi'):motion.require_provider()


def test_video_gateway_rejects_wrong_receipt_without_writing_output(tmp_path,monkeypatch):
    import io,base64
    from PIL import Image
    source=tmp_path/'source.png';Image.new('RGB',(256,448),'blue').save(source)
    output=tmp_path/'output.mp4'
    binary=b'foreign video'
    payload=dict(receipt=dict(motion_kind=motion.MOTION,prompt='The same 3D child gently raises his hand.',
        seconds=2,seed=42,pilot_only=False,source_sha256='foreign',output_sha256='foreign'),
        video_b64=base64.b64encode(binary).decode())
    monkeypatch.setattr(motion,'urlopen',lambda *a,**k:io.BytesIO(json.dumps(payload).encode()))
    with pytest.raises(ValueError,match='tidak cocok'):
        motion.animate(source,output,payload['receipt']['prompt'],2,42)
    assert not output.exists()


@pytest.mark.parametrize('free_vram,available,expected',[(2048,4194304,1.5),(3584,4194304,2.6),
    (1500,4194304,None),(3584,1048576,None)])
def test_resource_floor_and_dynamic_vram_reserve(monkeypatch,free_vram,available,expected):
    from types import SimpleNamespace
    original=Path.read_text
    def read(path,*args,**kwargs):
        if str(path)=='/proc/meminfo':
            return f'MemAvailable: {available} kB\nSwapFree: 6291456 kB\n'
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',read)
    monkeypatch.setattr(motion.shutil,'which',lambda name:'/usr/bin/systemd-run')
    monkeypatch.setattr(motion.subprocess,'run',lambda args,**kwargs:SimpleNamespace(
        stdout=str(free_vram),returncode=0))
    if expected is None:
        with pytest.raises(ValueError,match='menunggu'):motion.resources()
    else:
        result=motion.resources()
        assert result['vram_budget_gib']==expected
        assert result['memory_limit_bytes']==6*1024**3
        assert result['cpu_count']>=1 and result['free_disk_bytes']>=2*1024**3


def test_low_disk_holds_motion_before_allocating_native_process(monkeypatch):
    from types import SimpleNamespace
    original=Path.read_text
    monkeypatch.setattr(Path,'read_text',lambda path,*a,**k:'MemAvailable: 4194304 kB\nSwapFree: 6291456 kB\n'
        if str(path)=='/proc/meminfo' else original(path,*a,**k))
    monkeypatch.setattr(motion.subprocess,'run',lambda *a,**k:SimpleNamespace(stdout='3584',returncode=0))
    monkeypatch.setattr(motion.shutil,'disk_usage',lambda path:SimpleNamespace(free=500*1024**2))
    with pytest.raises(ValueError,match='Ruang disk'):
        motion.resources()
