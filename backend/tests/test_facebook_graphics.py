from contextlib import nullcontext
from pathlib import Path
import subprocess

from PIL import Image
import pytest

import facebook_graphics as graphics
import facebook_visual_quality as quality


@pytest.fixture(params=[(96,160),(160,96)])
def source(tmp_path,request):
    path=tmp_path/'source.mp4'
    width,height=request.param
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc2=size={width}x{height}:rate=30:duration=1',
        '-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(path)],check=True)
    return path


@pytest.mark.parametrize('missing_frame',[False,True])
def test_finishing_preserves_real_frame_count_or_holds(source,tmp_path,monkeypatch,missing_frame):
    runtime=tmp_path/'runtime';(runtime/'models').mkdir(parents=True)
    monkeypatch.setattr(graphics,'RUNTIME',runtime)
    for path in graphics.assets():path.write_bytes(b'local model fixture')
    monkeypatch.setattr(graphics,'generation_gpu',lambda **kwargs:nullcontext())
    monkeypatch.setattr(quality,'unload_models',lambda:None)
    run=subprocess.run
    def command(args,**kwargs):
        if args[0]=='systemd-run':
            inputs=Path(args[args.index('-i')+1]);outputs=Path(args[args.index('-o')+1])
            for i,path in enumerate(sorted(inputs.glob('*.png'))):
                if missing_frame and i==1:continue
                with Image.open(path) as image:
                    image.resize((image.width*4,image.height*4)).save(outputs/path.name)
            return subprocess.CompletedProcess(args,0)
        return run(args,**kwargs)
    monkeypatch.setattr(graphics.subprocess,'run',command)
    output=tmp_path/'finished.mp4';original=graphics.digest(source)
    if missing_frame:
        with pytest.raises(ValueError,match='kehilangan frame'):graphics.finish(source,output)
        assert not output.exists()
    else:
        result=graphics.finish(source,output)
        info=graphics.probe(output)
        source_info=graphics.probe(source)
        expected=(1920,1080,30) if source_info['width']>source_info['height'] else (1080,1920,30)
        assert (info['width'],info['height'],int(info['nb_read_frames']))==expected
        assert result['publication_allowed'] is False
        assert result['native_frames']==30  # No 30 -> 16 -> 30 loss of real frames.
        assert result['temporal_blending'] is False
    assert graphics.digest(source)==original


def test_missing_ai_upscaler_never_becomes_plain_resize(source,tmp_path,monkeypatch):
    monkeypatch.setattr(graphics,'RUNTIME',tmp_path/'missing')
    with pytest.raises(ValueError,match='belum lengkap'):graphics.finish(source,tmp_path/'output.mp4')


def test_tile_layout_corruption_is_rejected(tmp_path):
    original=Image.new('RGB',(96,96),'black');original.paste('white',(0,0,48,96))
    original.save(tmp_path/'in.png')
    original.resize((384,384)).save(tmp_path/'good.png')
    altered=Image.new('RGB',(384,384),'white');altered.paste('black',(0,0,192,384));altered.save(tmp_path/'bad.png')
    assert graphics.layout_preserved(tmp_path/'in.png',tmp_path/'good.png')
    assert not graphics.layout_preserved(tmp_path/'in.png',tmp_path/'bad.png')


def test_native_16fps_finishing_uses_all_native_frames_without_blending(tmp_path, monkeypatch):
    source=tmp_path/'native.avi'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=96x160:rate=16:duration=1.0625',
                    '-c:v','mjpeg','-threads','1',str(source)],check=True,capture_output=True)
    runtime=tmp_path/'runtime';(runtime/'models').mkdir(parents=True)
    monkeypatch.setattr(graphics,'RUNTIME',runtime)
    for path in graphics.assets():path.write_bytes(b'local model fixture')
    monkeypatch.setattr(graphics,'generation_gpu',lambda **kwargs:nullcontext())
    monkeypatch.setattr(quality,'unload_models',lambda:None)
    run=subprocess.run
    def command(args,**kwargs):
        if args[0]=='systemd-run':
            inputs=Path(args[args.index('-i')+1]);outputs=Path(args[args.index('-o')+1])
            assert len(list(inputs.glob('*.png')))==17
            for path in inputs.glob('*.png'):
                with Image.open(path) as image:image.resize((384,640)).save(outputs/path.name)
            return subprocess.CompletedProcess(args,0)
        return run(args,**kwargs)
    monkeypatch.setattr(graphics.subprocess,'run',command)
    result=graphics.finish(source,tmp_path/'output.mp4',expected_frames=30)
    assert result['frames']==30 and result['native_frames']==17 and result['native_fps']=='16'
