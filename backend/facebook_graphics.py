"""Local AI super-resolution with restrained denoising and edge enhancement."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile
from uuid import uuid4

from gpu_lease import generation_gpu

VERSION = 2
ROOT = Path(__file__).resolve().parent
RUNTIME = ROOT/'data/local-image/upscaler-ncnn'
FILTER = ('scale=1080:1920:force_original_aspect_ratio=increase:'
          'flags=lanczos,crop=1080:1920,unsharp=5:5:0.15:5:5:0,setsar=1,fps=30')


def digest(path):
    with Path(path).open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()


def assets():
    return [RUNTIME/'realesrgan-ncnn-vulkan',RUNTIME/'models/realesrgan-x4plus.bin',
            RUNTIME/'models/realesrgan-x4plus.param']


def installed():
    return all(path.is_file() and path.stat().st_size>0 for path in assets())


def probe(path):
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-count_frames','-show_entries','stream=width,height,nb_read_frames,avg_frame_rate',
        '-of','json',str(path)],timeout=120))['streams'][0]
    return data


def layout_preserved(source,target):
    import numpy as np
    from PIL import Image
    with Image.open(source) as first, Image.open(target) as second:
        if second.size!=(first.width*4,first.height*4):return False
        a=np.asarray(first.convert('L').resize((96,96)),dtype=np.float32).ravel()
        b=np.asarray(second.convert('L').resize((96,96)),dtype=np.float32).ravel()
    if a.std()<1 or b.std()<1:return float(np.abs(a-b).mean())<12
    return bool(np.corrcoef(a,b)[0,1]>=.82)


def finish(source,output,*,expected_frames=None):
    source,output=Path(source).resolve(),Path(output).resolve()
    if source==output or not source.is_file() or output.exists() or output.suffix!='.mp4':
        raise ValueError('Finishing memerlukan sumber utuh dan file hasil baru.')
    if not installed():raise ValueError('Model peningkatan detail lokal belum lengkap; hasil ditahan.')
    from fractions import Fraction
    info=probe(source);native_frames=int(info['nb_read_frames'])
    rate=Fraction(info['avg_frame_rate'])
    duration=native_frames/float(rate)
    frames=round(duration*30) if expected_frames is None else expected_frames
    if (rate not in (16,30) or not .5<=duration<=3.35 or type(frames) is not int
            or not 15<=frames<=93 or frames/30>duration+1e-6):
        raise ValueError('Batas durasi finishing lokal tidak valid.')
    width,height=(1920,1080) if int(info['width'])>int(info['height']) else (1080,1920)
    video_filter=FILTER.replace('1080:1920',f'{width}:{height}')
    fingerprints={p.name:digest(p) for p in assets()}
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='clipforge-graphics-') as work:
        work=Path(work);inputs=work/'input';outputs=work/'output';inputs.mkdir();outputs.mkdir()
        # Preserve every native frame exactly once. The old 30 -> 16 -> 30
        # roundtrip dropped real motion and duplicated other frames twice.
        subprocess.run(['ffmpeg','-v','error','-i',str(source),'-vsync','0',
            '-threads','2',str(inputs/'%06d.png')],capture_output=True,check=True,timeout=120)
        env=os.environ.copy();env['VK_ICD_FILENAMES']='/usr/share/vulkan/icd.d/nvidia_icd.json'
        unit='clipforge-graphics-'+uuid4().hex
        args=['systemd-run','--user','--scope','--quiet','--unit='+unit,'-p','MemoryMax=4G',
            '-p','MemorySwapMax=2G','-p','CPUQuota=200%',str(assets()[0]),'-i',str(inputs),
            '-o',str(outputs),'-m',str(RUNTIME/'models'),'-n','realesrgan-x4plus','-s','4',
            '-t','96','-g','0','-j','1:1:1','-f','png']
        with generation_gpu(timeout=2400):
            from facebook_visual_quality import unload_models
            unload_models()
            try:
                subprocess.run(args,env=env,capture_output=True,check=True,timeout=900)
            except BaseException:
                subprocess.run(['systemctl','--user','stop',unit+'.scope'],capture_output=True,timeout=20)
                raise
        sources=sorted(inputs.glob('*.png'));enhanced=sorted(outputs.glob('*.png'))
        if len(sources)!=native_frames or [p.name for p in sources]!=[p.name for p in enhanced]:
            raise ValueError('Finishing kehilangan frame; hasil ditahan.')
        from PIL import Image
        for path in enhanced:
            with Image.open(path) as image:
                if image.size!=(int(info['width'])*4,int(info['height'])*4):
                    raise ValueError('Ukuran super-resolution tidak valid.')
            if not layout_preserved(inputs/path.name,path):
                raise ValueError('Super-resolution membuat pecahan tile atau mengubah struktur; hasil ditahan.')
        subprocess.run(['ffmpeg','-v','error','-y','-filter_threads','2','-framerate',str(rate),
            '-i',str(outputs/'%06d.png'),'-vf',video_filter,'-frames:v',str(frames),'-an',
            '-c:v','libx264','-preset','fast','-crf','17','-threads','2','-pix_fmt','yuv420p',
            '-movflags','+faststart',str(output)],capture_output=True,check=True,timeout=240)
    final=probe(output)
    if ((final['width'],final['height'])!=(width,height) or final['avg_frame_rate']!='30/1'
            or int(final['nb_read_frames'])!=frames):
        raise ValueError('Finishing mengubah durasi atau kehilangan frame; tidak boleh padding gambar diam.')
    receipt=dict(version=VERSION,engine='local_realesrgan_x4plus',models=fingerprints,
        source_sha256=digest(source),output_sha256=digest(output),frames=frames,width=width,height=height,
        native_frames=native_frames,native_fps=str(rate),temporal_blending=False,
        filter=video_filter,independent_visual_qc_required=True,publication_allowed=False)
    from deployment_runtime import write_json
    write_json(output.with_suffix('.graphics.json'),receipt)
    return receipt
