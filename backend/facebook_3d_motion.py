"""Local image-conditioned video; preserve approved 3D-looking film artwork.

No 2D rig, style conversion, remote inference, or camera-only fallback.
Weights live on the data volume, not in dependency layers or the Git repository.
"""
from functools import lru_cache
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from uuid import uuid4
from urllib.request import Request, urlopen

from gpu_lease import generation_gpu

VERSION=1
MOTION='image_conditioned_3d_video'
ROOT=Path(__file__).resolve().parent
ASSETS=(
    dict(name='wan2-1-vace-Q4_K_M.gguf',repo='moonbox-dev/Wan2.1-VACE-1.3B-GGUF',
         revision='68f6de7c1102efd4e6d27170b4c77d70308eb8f7',remote='wan2-1-vace-Q4_K_M.gguf',
         size=1471882016,sha256='bc94cbae81d55ae891843babcdd2fea4e57953e38758211d38e5b52b7c0e5792'),
    dict(name='umt5-xxl-encoder-Q3_K_M.gguf',repo='city96/umt5-xxl-encoder-gguf',
         revision='b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7',remote='umt5-xxl-encoder-Q3_K_M.gguf',
         size=3055097696,sha256='b7e2ca4c493c9d51fa951005e8ceba2f4b6b6877cfb4c36a8955c6cd68a1dba7'),
    dict(name='wan_2.1_vae.safetensors',repo='Comfy-Org/Wan_2.1_ComfyUI_repackaged',
         revision='d6258323e18f14c60d37899da97ca555f3118259',remote='split_files/vae/wan_2.1_vae.safetensors',
         size=253815318,sha256='2fc39d31359a4b0a64f55876d8ff7fa8d780956ae2cb13463b0223e15148976b'),
)
NEGATIVE=('flat 2d drawing, paper cutout, vector illustration, character redesign, style change, '
          'floating head, detached head, extra face, collage, split screen, duplicated people, '
          'disconnected limbs, warped face, extra fingers, static slide, text, watermark')
NEGATIVE+=', split elbow, detached skin fragment, cutout seam, broken arm joint, jagged sleeve edge'
NEGATIVE+=', fused fingers, mitten hands, fin-shaped hand, missing thumb, wrist cuff on bare skin, hand morphing, extra knuckles'


def active(plan):
    return (plan.get('production') or {}).get('motion_kind')==MOTION


def model_dir():
    return Path(os.environ.get('FACEBOOK_VIDEO_MODEL_DIR',str(ROOT/'data/local-video/models')))


def runtime_binary():
    return ROOT/'data/local-image/runtime/sd-cli'


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


@lru_cache(maxsize=12)
def checked_asset(path,size,mtime_ns,inode,expected):
    before=Path(path).stat()
    if (before.st_size,before.st_mtime_ns,before.st_ino)!=(size,mtime_ns,inode) or digest(path)!=expected:
        raise ValueError('Checksum model video lokal tidak cocok.')
    after=Path(path).stat()
    if (after.st_size,after.st_mtime_ns,after.st_ino)!=(size,mtime_ns,inode):
        raise ValueError('Model video berubah saat diperiksa.')
    return expected


def verify_models():
    result=[]
    for asset in ASSETS:
        path=model_dir()/asset['name']
        if not path.is_file() or path.stat().st_size!=asset['size']:
            raise ValueError('Model gerak 3D belum lengkap: '+asset['name']+
                             '. Gambar diam tidak boleh menggantikan animasi.')
        stat=path.stat()
        checked_asset(str(path),stat.st_size,stat.st_mtime_ns,stat.st_ino,asset['sha256'])
        result.append(dict(name=asset['name'],sha256=asset['sha256'],revision=asset['revision']))
    if not runtime_binary().is_file():
        raise ValueError('Runtime video lokal belum tersedia.')
    return result


@lru_cache(maxsize=4)
def _prepare_native(source,source_stat,target,target_stat):
    from local_video_models import adapt_wan
    return adapt_wan(Path(source),Path(target),ASSETS[0]['sha256'])


def prepare_native():
    source=model_dir()/ASSETS[0]['name'];target=model_dir()/'wan-vace-sdcpp.gguf'
    def signature(path):
        if not path.is_file():return None
        stat=path.stat();return (stat.st_size,stat.st_mtime_ns,stat.st_ino)
    return _prepare_native(str(source),signature(source),str(target),signature(target))


def capabilities():
    from facebook_graphics import VERSION as graphics_version, installed as graphics_installed
    return dict(version=VERSION,motion_kind=MOTION,style_policy='preserve_original_3d_artwork',
        billing='local_only_no_paid_api',model='wan2.1-vace-1.3b-q4_k_m',
        model_cache_persistent=True,model_download_bytes=sum(a['size'] for a in ASSETS),
        native_runtime_installed=runtime_binary().is_file(),
        model_files_present=all((model_dir()/a['name']).is_file() and
                               (model_dir()/a['name']).stat().st_size==a['size'] for a in ASSETS),
        graphics_finishing_version=graphics_version,graphics_runtime_installed=graphics_installed(),
        artistic_acceptance='requires_real_render_and_independent_review',
        motion_verified=False,paid_fallback=False,still_fallback=False,
        loaded_pipeline_sha256=LOADED_PIPELINE_SHA256)


def gateway_readiness():
    from cinematic_media_qc import verify_shot as verify_temporal
    result=capabilities()
    try:
        proof=json.loads((model_dir().parent/'motion-acceptance.json').read_text())
        if not isinstance(proof,dict):raise ValueError('Bukti gerak bukan object.')
        artifact=Path(proof['artifact'])
        passed=(LOADED_PIPELINE_SHA256==pipeline_digest()
                and proof.get('version')==VERSION and proof.get('motion_kind')==MOTION
                and proof.get('style_preserved') is True and proof.get('body_motion_verified') is True
                and proof.get('model_sha256')==ASSETS[0]['sha256']
                and proof.get('pipeline_sha256')==pipeline_digest()
                and artifact.is_file() and digest(artifact)==proof.get('artifact_sha256'))
        if passed:
            verify_temporal(artifact,proof.get('temporal_qc'))
            import facebook_visual_quality as quality
            quality.verify(artifact,proof.get('visual_quality'),proof['context'],
                           reference=proof.get('reference'),moving=True)
    except (OSError,ValueError,KeyError,TypeError):
        passed=False
    result.update(motion_verified=passed,ready=bool(passed and result['native_runtime_installed']
        and result['model_files_present'] and result['graphics_runtime_installed'] and shutil.which('systemd-run')))
    return result


def validate(plan):
    if plan['production'].get('motion_version')!=VERSION:
        raise ValueError('Versi gerak video 3D belum valid.')
    for scene in plan['production']['scenes']:
        for shot in scene['shots']:
            if 'reframe' in shot:
                raise ValueError('Shot gerak memerlukan framing gambar yang utuh, bukan crop dari shot lain.')
            value=shot.get('motion_prompt')
            if not isinstance(value,str) or not 20<=len(value.strip())<=1600 or any(c in value for c in '\x00\r\n'):
                raise ValueError('Shot belum mempunyai arahan gerak tubuh yang valid.')


def prepare(plan):
    from copy import deepcopy
    result=deepcopy(plan)
    result['production'].update(motion_kind=MOTION,motion_version=VERSION)
    result['visual_type']='image_conditioned_3d_animation'
    validate(result)
    return result


def resources():
    import tempfile
    memory=dict(row.split(':',1) for row in Path('/proc/meminfo').read_text().splitlines())
    available=int(memory['MemAvailable'].split()[0])*1024
    swap=int(memory['SwapFree'].split()[0])*1024
    p=subprocess.run(['nvidia-smi','--query-gpu=memory.free','--format=csv,noheader,nounits'],
                     capture_output=True,text=True,timeout=10,check=True)
    free=int(p.stdout.strip().splitlines()[0])*1024**2
    if available<3*1024**3 or available+swap<9*1024**3 or free<1800*1024**2:
        raise ValueError('Gerak 3D menunggu RAM/VRAM bebas. Pekerjaan ditahan, bukan diganti gambar diam.')
    disk_free=min(shutil.disk_usage(model_dir().parent).free,shutil.disk_usage(tempfile.gettempdir()).free)
    if disk_free<2*1024**3:
        raise ValueError('Ruang disk render lokal kurang dari 2 GiB; hasil dan cache lama dipertahankan.')
    if not shutil.which('systemd-run') or subprocess.run(
            ['systemctl','--user','is-system-running'],capture_output=True,timeout=10).returncode not in (0,1):
        raise ValueError('Pembatas memori render lokal belum tersedia.')
    budget=min(2.6,math.floor((free/1024**3-.5)*10)/10)
    return dict(available_ram_bytes=available,free_swap_bytes=swap,free_vram_bytes=free,vram_budget_gib=budget,
                cpu_count=os.cpu_count() or 1,free_disk_bytes=disk_free,
                memory_limit_bytes=6*1024**3,swap_limit_bytes=3*1024**3)


def command(source,output,prompt,seconds,seed,width,height,*,steps=20):
    if (not math.isfinite(seconds) or not .5<=seconds<=3.1 or
            type(seed) is not int or not 0<=seed<2**31 or
            (width,height) not in ((256,448),(320,576),(448,256),(576,320),(448,800),(800,448))):
        raise ValueError('Batas video lokal tidak valid.')
    frames=4*math.ceil((seconds*16-1)/4)+1
    paths=[str(model_dir()/a['name']) for a in ASSETS]
    paths[0]=str(model_dir()/'wan-vace-sdcpp.gguf')
    return [str(runtime_binary()),'-M','vid_gen','--diffusion-model',paths[0],
        '--t5xxl',paths[1],'--vae',paths[2],'-i',str(source),'-o',str(output),
        '-p',prompt,'-n',NEGATIVE,'-W',str(width),'-H',str(height),'--video-frames',str(frames),
        '--fps','16','--steps',str(steps),'--cfg-scale','6','--sampling-method','euler',
        '--flow-shift','3','--seed',str(seed),'--offload-to-cpu','--mmap',
        '--max-vram','2.6','--stream-layers','--vae-tiling',
        '--backend','diffusion=vulkan0,te=cpu,vae=vulkan0',
        '--vae-tile-size','16x16','--threads','3','--diffusion-fa',
        # Q3 embedding GET_ROWS is unsupported and silently expands to F32
        # (4 GiB). Q8 is supported and keeps this table around 1 GiB instead.
        '--tensor-type-rules',r'.*shared\.weight=q8_0']


def cpu_quota_percent():
    """Cap the render's CPU share so the laptop stays responsive."""
    try:
        value = int(os.environ.get('FACEBOOK_3D_CPU_QUOTA_PERCENT', 300))
    except (TypeError, ValueError):
        value = 300
    return max(100, min(800, value))


def sampling_steps(pilot=False):
    """Sampling steps dominate render time on small GPUs; clamp a safe range."""
    name, default = (('FACEBOOK_3D_PILOT_STEPS', 8) if pilot
                     else ('FACEBOOK_3D_STEPS', 20))
    try:
        value = int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default
    return max(4, min(30, value))


def native_animate(source,output,prompt,seconds,seed,*,pilot=False,release_ollama=None):
    """Produce one short clip under a shared GPU lease; no upload side effects."""
    source,output=Path(source).resolve(),Path(output).resolve()
    from clipper import video_crf_encode_args
    if (not source.is_file() or len(prompt)>1600 or output==source
            or output.suffix!='.mp4' or output.exists()):
        raise ValueError('Gambar sumber atau arahan gerak tidak valid.')
    models=verify_models()
    output.parent.mkdir(parents=True,exist_ok=True)
    from PIL import Image
    with Image.open(source) as frame:landscape=frame.width>frame.height
    width,height=((448,256) if landscape else (256,448)) if pilot else ((800,448) if landscape else (448,800))
    native_width,native_height=width,height
    # sd.cpp writes AVI/WebM/WebP video, not MP4. FFmpeg owns the final MP4.
    native=output.with_suffix('.native.avi')
    args=command(source,native,prompt,seconds,seed,width,height,steps=sampling_steps(pilot))
    env=os.environ.copy()
    env['LD_LIBRARY_PATH']=str(runtime_binary().parent)+os.pathsep+env.get('LD_LIBRARY_PATH','')
    # Pin NVIDIA: Vulkan otherwise enumerates Intel's integrated GPU first.
    icd=Path('/usr/share/vulkan/icd.d/nvidia_icd.json')
    if not icd.is_file():
        raise ValueError('Driver Vulkan NVIDIA belum siap untuk gerak lokal.')
    env['VK_ICD_FILENAMES']=str(icd)
    log=output.with_suffix('.render.log')
    started=time.time()
    with generation_gpu(timeout=2400):
        if release_ollama is not None:
            release_ollama()
        prepare_native()
        readiness=resources()
        args[args.index('--max-vram')+1]=str(readiness['vram_budget_gib'])
        unit='clipforge-video-'+uuid4().hex
        # Low CPU/IO weight keeps the desktop responsive while the GPU work runs.
        bounded=['systemd-run','--user','--scope','--quiet','--unit='+unit,
                 '-p','MemoryMax=6G','-p','MemorySwapMax=3G',
                 '-p',f'CPUQuota={cpu_quota_percent()}%','-p','CPUWeight=20','-p','IOWeight=20',
                 *args]
        with log.open('w') as stream:
            child=subprocess.Popen(bounded,stdout=stream,stderr=subprocess.STDOUT,env=env,
                                   cwd=output.parent,start_new_session=True)
            try:
                deadline=time.monotonic()+1800
                while True:
                    try:
                        code=child.wait(timeout=2)
                        break
                    except subprocess.TimeoutExpired:
                        if time.monotonic()>=deadline:
                            raise TimeoutError('Render lokal melewati batas waktu; checkpoint lama dipertahankan.')
                        memory=dict(row.split(':',1) for row in Path('/proc/meminfo').read_text().splitlines())
                        headroom=sum(int(memory[k].split()[0])*1024 for k in ('MemAvailable','SwapFree'))
                        if headroom<2*1024**3:
                            raise RuntimeError('Render ditahan untuk menjaga sisa RAM dan swap mesin.')
            except BaseException:
                try:
                    subprocess.run(['systemctl','--user','stop',unit+'.scope'],capture_output=True,timeout=20)
                finally:
                    if child.poll() is None:
                        os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid,signal.SIGKILL);child.wait()
                raise
    if code or not native.is_file():
        raise ValueError('Generator gerak lokal gagal; lihat log render. Tidak diganti zoom atau kartun 2D.')
    finishing=None
    if pilot:
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(native),'-vf','fps=30',
            '-frames:v',str(round(seconds*30)),'-an',
            *video_crf_encode_args('18','fast',extra_args=['-movflags','+faststart']),
            str(output)],check=True,capture_output=True,timeout=180)
    else:
        from facebook_graphics import finish
        finishing=finish(native,output,expected_frames=round(seconds*30))
        width,height=finishing['width'],finishing['height']
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(output)]))
    video=next(v for v in info['streams'] if v['codec_type']=='video')
    if ((int(video['width']),int(video['height']))!=(width,height)
            or abs(float(info['format']['duration'])-seconds)>1/30+.001):
        raise ValueError('Video gerak tidak mencakup durasi atau ukuran yang diminta.')
    receipt=dict(version=VERSION,motion_kind=MOTION,models=models,source_sha256=digest(source),
        output_sha256=digest(output),prompt=prompt,width=width,height=height,seconds=seconds,
        native_width=native_width,native_height=native_height,sampling_steps=sampling_steps(pilot),
        wall_seconds=round(time.time()-started,2),resources=readiness,pilot_only=pilot,seed=seed,
        style_conversion=False,publication_allowed=False,independent_qc_required=True,finishing=finishing)
    output.with_suffix('.motion.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def render_shot(source,output,prompt,frames,seed,*,progress=None):
    """Checkpoint short neural clips; continue from the last decoded frame.

    Keep exact narration timing without loops, frame holds or slowed slides.
    A failed clip leaves earlier verified clips available for recovery.
    """
    source,output=Path(source),Path(output)
    if not source.is_file() or source.resolve()==output.resolve() or output.suffix!='.mp4':
        raise ValueError('Sumber gambar harus dipertahankan.')
    if type(frames) is not int or frames<30 or frames>300:
        raise ValueError('Durasi shot gerak harus satu sampai sepuluh detik.')
    directory=output.with_suffix('.motion');directory.mkdir(exist_ok=True)
    # Short native chunks bound high-resolution inference memory and latency.
    # Every decoded frame still belongs to the original shot timeline.
    count=math.ceil(frames/30)
    boundaries=[round(i*frames/count) for i in range(count+1)]
    paths=[];receipts=[];reference=source
    import facebook_visual_quality as visual_quality
    from facebook_graphics import VERSION as finishing_version
    for index in range(count):
        part=directory/f'{index:03}.mp4'
        stamp=part.with_suffix('.motion.json')
        span=boundaries[index+1]-boundaries[index]
        seconds=span/30
        metadata={}
        try:metadata=json.loads(stamp.read_text())
        except (OSError,ValueError):pass
        valid=(part.is_file() and metadata.get('version')==VERSION
            and metadata.get('original_image_sha256')==digest(reference)
            and metadata.get('requested_prompt',metadata.get('prompt'))==prompt and metadata.get('seconds')==seconds
            and metadata.get('requested_seed',metadata.get('seed'))==(seed+index)%2147483647
            and metadata.get('pilot_only') is False and metadata.get('models')==[
                dict(name=a['name'],sha256=a['sha256'],revision=a['revision']) for a in ASSETS]
            and metadata.get('output_sha256')==digest(part)
            and metadata.get('pipeline_sha256')==pipeline_digest())
        valid=valid and (metadata.get('finishing') or {}).get('version')==finishing_version
        quality=visual_quality.checked_asset(part,prompt,prompt,(seed+index)%2147483647,
            lambda text,value:animate(reference,part,text,seconds,value),reference=reference,moving=True,
            reuse_existing=valid,contract=dict(seconds=seconds,models=ASSETS,finishing_version=finishing_version,
                pipeline_sha256=pipeline_digest()),progress=progress)
        decoded=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-count_frames','-show_entries','stream=nb_read_frames','-of','json',str(part)],timeout=60))
        if int(decoded['streams'][0].get('nb_read_frames',0))!=span:
            raise ValueError('Frame animasi tidak menutup timeline narasi; dilarang menambah freeze frame.')
        paths.append(part);receipts.append(dict(file=part.name,sha256=digest(part),frames=span,
            receipt=stamp.name,receipt_sha256=digest(stamp),visual_quality=quality))
        if index+1<count:
            reference=directory/f'{index:03}-last.png'
            subprocess.run(['ffmpeg','-v','error','-y','-sseof','-0.04','-i',str(part),
                '-frames:v','1',str(reference)],capture_output=True,check=True,timeout=30)
    listing=directory/'concat.txt';listing.write_text(''.join(f"file '{p.name}'\n" for p in paths))
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),
        '-c','copy','-movflags','+faststart',str(output)],capture_output=True,check=True,timeout=90)
    from cinematic_media_qc import require_shot
    temporal=require_shot(output,expected_frames=frames)
    return dict(version=VERSION,motion_kind=MOTION,frames=frames,segments=receipts,
                source_sha256=digest(source),prompt=prompt,seed=seed,
                output_sha256=digest(output),models=[dict(name=a['name'],sha256=a['sha256']) for a in ASSETS],
                temporal_qc=temporal)


def verify_shot(output,stamp,reference=None):
    output=Path(output)
    if (not isinstance(stamp,dict) or stamp.get('version')!=VERSION
            or stamp.get('motion_kind')!=MOTION or stamp.get('output_sha256')!=digest(output)
            or stamp.get('models')!=[dict(name=a['name'],sha256=a['sha256']) for a in ASSETS]):
        raise ValueError('Bukti animasi 3D tidak valid.')
    from cinematic_media_qc import verify_shot as verify_temporal
    verify_temporal(output,stamp.get('temporal_qc'))
    clips=stamp.get('segments')
    if not isinstance(clips,list) or not 1<=len(clips)<=10 or sum(c['frames'] for c in clips)!=stamp['frames']:
        raise ValueError('Bukti segmen animasi tidak lengkap.')
    directory=output.with_suffix('.motion')
    import facebook_visual_quality as visual_quality
    for index,clip in enumerate(clips):
        for field,checksum in (('file','sha256'),('receipt','receipt_sha256')):
            name=clip[field]
            if not isinstance(name,str) or Path(name).name!=name or digest(directory/name)!=clip[checksum]:
                raise ValueError('Segmen animasi 3D atau tanda terimanya berubah.')
        ref=Path(reference) if index==0 and reference is not None else directory/f'{index-1:03}-last.png'
        visual_quality.verify(directory/clip['file'],clip.get('visual_quality'),stamp['prompt'],reference=ref,moving=True)


def gateway_url():
    from facebook_film import endpoint
    return endpoint().removesuffix('/v1')+'/clipforge/video'


def require_provider():
    from facebook_graphics import VERSION as finishing_version
    try:
        if os.environ.get('CLIPFORGE_SERVICE')=='backend':
            from local_video_gateway_runtime import synchronize
            synchronize()
        with urlopen(gateway_url(),timeout=8) as response:
            result=json.load(response)
        if (not isinstance(result,dict) or result.get('version')!=VERSION or result.get('ready') is not True
                or result.get('graphics_finishing_version')!=finishing_version
                or result.get('loaded_pipeline_sha256')!=pipeline_digest()):
            raise ValueError('Model/runtime atau uji gerak 3D belum siap.')
        return result
    except (OSError,ValueError) as exc:
        raise ValueError('Generator gerak 3D lokal belum siap; produksi ditahan sebelum narasi.') from exc


def animate(source,output,prompt,seconds,seed,*,pilot=False):
    """Container client. Native Vulkan/systemd stay on the existing host gateway."""
    from PIL import Image
    import io
    source,output=Path(source).resolve(),Path(output).resolve()
    if not source.is_file() or source==output or output.exists() or output.suffix!='.mp4':
        raise ValueError('Gambar sumber atau tujuan gerak tidak valid.')
    # Validate before sending and bound the request to the local service.
    command(source,output,prompt,seconds,seed,256,448)
    if not isinstance(prompt,str) or not 20<=len(prompt)<=1600 or any(c in prompt for c in '\x00\r\n'):
        raise ValueError('Arahan gerak tidak valid.')
    image=io.BytesIO()
    with Image.open(source) as frame:
        expected_geometry=(1920,1080) if frame.width>frame.height else (1080,1920)
        frame=frame.convert('RGB');frame.thumbnail((1024,1024));frame.save(image,format='PNG')
    request=Request(gateway_url(),data=json.dumps(dict(version=VERSION,prompt=prompt,seconds=seconds,
        seed=seed,pilot=pilot,image_b64=base64.b64encode(image.getvalue()).decode())).encode(),
        headers={'Content-Type':'application/json'},method='POST')
    with urlopen(request,timeout=9000) as response:
        result=json.loads(response.read(64*1024*1024))
    receipt=result.get('receipt') or {}
    binary=base64.b64decode(result['video_b64'],validate=True)
    if (receipt.get('motion_kind')!=MOTION or receipt.get('prompt')!=prompt
            or receipt.get('seed')!=seed
            or receipt.get('seconds')!=seconds or receipt.get('pilot_only') is not pilot
            or receipt.get('output_sha256')!=hashlib.sha256(binary).hexdigest()
            or receipt.get('source_sha256')!=hashlib.sha256(image.getvalue()).hexdigest()):
        raise ValueError('Bukti video gerak tidak cocok dengan permintaan.')
    from facebook_graphics import VERSION as finishing_version
    if not pilot and ((receipt.get('finishing') or {}).get('version')!=finishing_version
            or (receipt.get('width'),receipt.get('height'))!=expected_geometry):
        raise ValueError('Video belum melewati peningkatan detail dan penghalusan grafis lokal.')
    output.parent.mkdir(parents=True,exist_ok=True)
    partial=output.with_suffix('.mp4.part');partial.write_bytes(binary);partial.replace(output)
    receipt['original_image_sha256']=digest(source)
    receipt['pipeline_sha256']=pipeline_digest()
    output.with_suffix('.motion.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def pipeline_digest():
    import facebook_graphics
    import cinematic_media_qc
    import facebook_visual_quality
    return hashlib.sha256((digest(__file__)+digest(facebook_graphics.__file__)+
                           digest(cinematic_media_qc.__file__)+digest(facebook_visual_quality.__file__)).encode()).hexdigest()


# Bind readiness to code actually imported by this process, not just new files
# visible on disk while an older gateway continues running.
LOADED_PIPELINE_SHA256=pipeline_digest()
