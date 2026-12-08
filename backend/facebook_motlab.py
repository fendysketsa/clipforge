"""Facebook's measured semantic object timeline exported through staryone Motlab."""
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.request import Request, urlopen

from PIL import Image, ImageStat

import facebook_motion as motion
import facebook_education as education
import facebook_stories as stories
from motlab_story_renderer import render_canvas_with_motlab, require_motlab_runtime

VERSION = 1
ENGINE = 'motlab'
SCENE = Path(__file__).resolve().parent / 'motlab/facebook-scene.mjs'
STORY_SCENE = SCENE.with_name('story-scene.mjs')
FLUX_MODEL = '@cf/black-forest-labs/flux-1-schnell'
PLATE_NAME = 'background-plate.jpg'


def capabilities():
    return dict(version=VERSION, engine=ENGINE, package='@motlab/cli', package_version='0.3.0',
                upstream='staryone/motlab', fps=30, native_canvas=True,
                timeline_source='measured_tts_frames', legacy_checkpoints_preserved=True)


def background_plate(plan, project):
    provider = os.environ.get('FACEBOOK_CINEMATIC_IMAGE_PROVIDER', 'local').strip().lower() or 'local'
    if provider == 'local':
        return {}
    if provider != 'cloudflare_flux':
        raise ValueError('Provider gambar Facebook tidak dikenal.')
    account = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    token = os.environ.get('CLOUDFLARE_API_TOKEN', '').strip()
    if not re.fullmatch(r'[a-f0-9]{32}', account, re.I) or not token:
        raise ValueError('Kredensial Cloudflare FLUX belum tersedia.')
    scene = plan['production']['scenes'][0]
    setting = {'neutral':'a quiet neighbourhood', 'home':'a family home',
               'school':'a school corridor', 'office':'a small office',
               'canteen':'a school canteen', 'street':'a neighbourhood street'}.get(
                   scene['setting'], scene['setting'])
    prompt = (
        f'Original hand-painted Indonesian animated-film distant environment: {setting}, '
        f'{scene["time_of_day"]}. Portrait framing, empty foreground and middle area reserved for '
        'separately animated characters. Muted cinematic palette, visible soft light direction. '
        'No people, no animals, no lettering, no logos, no text. Background only.'
    )
    receipt = project / 'background-plate.json'
    target = project / PLATE_NAME
    key = hashlib.sha256(f'{FLUX_MODEL}\n{prompt}'.encode()).hexdigest()
    try:
        cached = json.loads(receipt.read_text())
        if cached.get('key') == key and cached.get('sha256') == sha(target):
            return cached
    except (OSError, ValueError):
        pass
    request = Request(
        f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{FLUX_MODEL}',
        headers={'Authorization':f'Bearer {token}', 'Content-Type':'application/json'},
        data=json.dumps({'prompt':prompt, 'steps':6}).encode(),
    )
    try:
        with urlopen(request, timeout=60) as response:
            data = json.loads(response.read(12*1024*1024))
        image_bytes = base64.b64decode(data['result']['image'], validate=True)
        with Image.open(io.BytesIO(image_bytes)) as image:
            if min(image.size) < 512 or max(image.size) > 4096:
                raise ValueError('Ukuran pelat latar di luar batas.')
            plate = image.convert('RGB')
            if max(ImageStat.Stat(plate.resize((64,64))).stddev) < 8:
                raise ValueError('Pelat latar kosong.')
            plate.save(target, quality=90)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError('Cloudflare FLUX gagal menyiapkan pelat latar Facebook.') from exc
    cached = dict(key=key, provider='cloudflare_flux', model=FLUX_MODEL, asset=PLATE_NAME, sha256=sha(target))
    from deployment_runtime import write_json
    write_json(receipt, cached)
    return cached


def write_project(plan, cues, length, folder, state, *, local_only=False):
    if (not math.isfinite(length) or not 0 < length <= 55
            or plan.get('motion_version') != motion.VERSION):
        raise ValueError('Timeline animasi Facebook Motlab belum valid.')
    project = folder / 'motlab_project'
    project.mkdir(parents=True, exist_ok=True)
    # All poses come from the existing deterministic semantic model. The canvas
    # draws vectors directly; there are no raster slides or executable AI code.
    if plan.get('education'):
        scene_at = lambda index: education.scene(plan, index / motion.FPS)
    elif plan.get('story'):
        scene_at = lambda index: stories.scene(plan, index / motion.FPS)
    else:
        scene_at = lambda index: motion.scene(plan, index / motion.FPS, state)
    frames = [scene_at(i) for i in range(math.ceil(length * motion.FPS))]
    payload = dict(version=VERSION, width=1080, height=1920, fps=motion.FPS,
                   durationSeconds=length, title=plan['title'], topic=plan['topic'],
                   captionFontSize=plan.get('caption_font_size', 48),
                   captionCues=[dict(start=a, end=b, text=text) for a, b, text in cues],
                   frames=frames)
    if local_only:
        payload['localCinematic'] = True
    if plan.get('education'):
        education.verify_plan(plan)
        payload['education']=plan['education']
        shutil.copyfile(SCENE.with_name('education-scene.mjs'),project/'education-scene.mjs')
    elif plan.get('story'):
        stories.verify_plan(plan)
        payload['story']=plan['story']
        shutil.copyfile(STORY_SCENE,project/'story-scene.mjs')
    plate = background_plate(plan, project) if plan.get('action_tracks') and not local_only else {}
    if plate:
        payload['backgroundPlate'] = plate
    manifest = project / 'film.json'
    manifest.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
    shutil.copyfile(SCENE, project / 'scene.mjs')
    page = project / 'film.html'
    page.write_text('<!doctype html><html lang="id"><meta charset="utf-8">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'self\' data: blob:; '
        'script-src \'self\'; style-src \'unsafe-inline\'">'
        '<title>Facebook original</title><style>html,body{margin:0}canvas{display:block}</style>'
        '<canvas id="c" width="1080" height="1920"></canvas>'
        '<script type="module" src="scene.mjs"></script></html>')
    (project / 'project.json').write_text(json.dumps(dict(fps=30, scenes=['film.html'], audio=[])))
    stamp={**capabilities(), 'manifest_sha256':sha(manifest),
                  'scene_sha256':sha(project / 'scene.mjs'), 'frame_count':len(frames),
                  'captions_stable':True, 'independent_qc_required':True}
    if plan.get('education'):stamp['education_scene_sha256']=sha(project/'education-scene.mjs')
    if plan.get('story'):stamp['story_scene_sha256']=sha(project/'story-scene.mjs')
    if plate:stamp['background_plate'] = plate
    return page,stamp


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect_directed_media(media):
    """Measure encoded picture freezes/black frames and post-mix audio peaks."""
    result = subprocess.run(
        ['ffmpeg','-hide_banner','-nostats','-v','info','-threads','1','-i',str(media),
         '-vf','scale=270:480,blackdetect=d=0.025:pix_th=0.08:pic_th=0.98,freezedetect=n=-55dB:d=1.5',
         '-af','volumedetect','-f','null','-'],
        check=True,capture_output=True,text=True,timeout=180,
    )
    log = result.stderr
    peaks = re.findall(r'max_volume:\s*(-?[\d.]+)\s*dB', log)
    peak = float(peaks[-1]) if peaks else None
    if 'black_start:' in log or 'freeze_start:' in log:
        raise ValueError('QC menemukan frame gelap atau gambar membeku pada hasil Facebook.')
    if peak is None or not -30 <= peak <= -.1:
        raise ValueError('QC menemukan audio terlalu pelan atau mendekati clipping pada hasil Facebook.')
    return dict(black_intervals=0, frozen_intervals=0, max_audio_dbfs=peak)


def render(plan, cues, length, folder, state, progress, *, local_only=False):
    page, stamp = write_project(plan, cues, length, folder, state, local_only=local_only)
    output = folder / 'motlab_silent.mp4'
    def report(percent, stage, message):
        progress(40 + max(0, min(40, (percent - 82) * 6)), stage, message)
    if plan.get('production'):
        stamp['scene_cache']=render_scenes(plan,page,output,folder,report,local_only=local_only)
    else:
        render_canvas_with_motlab(page=page, output=output, duration=length,
            width=1080, height=1920, scene_dir=folder, progress=report)
    return output, stamp


def render_scenes(plan,page,output,folder,progress,*,local_only=False):
    """Render/reuse exact scene chunks; a changed scene never rerenders its peers."""
    from deployment_runtime import write_json
    payload=json.loads((page.parent/'film.json').read_text())
    count=len(payload['frames']);records=[]
    for index,stage in enumerate(plan['stages']):
        start=math.ceil(stage['start']*motion.FPS)
        end=math.ceil(plan['stages'][index+1]['start']*motion.FPS) if index<3 else count
        if not 0<=start<end<=count:raise ValueError('Batas frame adegan tidak valid.')
        chunk=folder/f'scene-{index+1:03}';chunk.mkdir(exist_ok=True)
        media=chunk/'scene.mp4';receipt=chunk/'render.json'
        value={**payload,'frames':payload['frames'][start:end],
               'durationSeconds':(end-start)/motion.FPS,'timelineOffsetSeconds':start/motion.FPS}
        value['story']={'version':stories.VERSION}
        # Include only the scene's caption cues, so repairing one scene's visual
        # data does not invalidate the cache of all other scenes.
        value['captionCues']=[c for c in payload['captionCues'] if c['start']<end/motion.FPS and c['end']>start/motion.FPS]
        identity=hashlib.sha256(json.dumps(dict(payload=value,
            renderer=sha(page.parent/'scene.mjs'),story_renderer=sha(page.parent/'story-scene.mjs')),
            sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        cached={}
        try:cached=json.loads(receipt.read_text())
        except (OSError,ValueError):pass
        reuse=media.is_file() and cached.get('identity')==identity and cached.get('media_sha256')==sha(media)

        def verify_chunk():
            subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i',str(media),'-f','null','-'],
                check=True,capture_output=True,timeout=60)

        if local_only and reuse and cached.get('decoded') is not True:
            try:
                verify_chunk()
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                reuse=False
            else:
                cached.update(decoded=True,repair_attempted=cached.get('repair_attempted') is True)
                write_json(receipt,cached)
        if not reuse:
            write_json(chunk/'film.json',value)
            for name in ('film.html','scene.mjs','story-scene.mjs','project.json'):
                shutil.copyfile(page.parent/name,chunk/name)
            if value.get('backgroundPlate'):
                shutil.copyfile(page.parent/PLATE_NAME, chunk/PLATE_NAME)
            def render_chunk():
                render_canvas_with_motlab(page=chunk/'film.html',output=media,duration=value['durationSeconds'],
                    width=1080,height=1920,scene_dir=chunk,progress=progress)
                if local_only:
                    verify_chunk()

            repaired = cached.get('identity')==identity and cached.get('repair_attempted') is True
            if local_only and repaired and cached.get('decoded') is False:
                raise ValueError('Adegan lokal sudah memakai satu percobaan perbaikan; media ditahan.')
            try:
                render_chunk()
            except (ValueError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if not local_only or repaired:
                    raise
                repaired=True
                write_json(receipt,dict(identity=identity,repair_attempted=True,decoded=False))
                render_chunk()
            cached=dict(identity=identity,media_sha256=sha(media))
            if local_only:
                cached.update(decoded=True, repair_attempted=repaired)
            write_json(receipt,cached)
        records.append(dict(scene_id=f'SCENE_{index+1:03}',**cached))
    # Generated paths only; use a relative concat list, never model-provided paths.
    manifest=folder/'scenes-concat.txt'
    manifest.write_text(''.join(f"file 'scene-{i+1:03}/scene.mp4'\n" for i in range(4)))
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','1','-i',str(manifest),
                    '-c','copy',str(output)],check=True,capture_output=True,timeout=120)
    return records


def verify_evidence(folder, stamp):
    project = folder / 'motlab_project'
    if (not isinstance(stamp, dict) or any(stamp.get(k) != v for k, v in capabilities().items())
            or stamp.get('manifest_sha256') != sha(project / 'film.json')
            or stamp.get('scene_sha256') != sha(project / 'scene.mjs')
            or stamp.get('captions_stable') is not True):
        raise ValueError('Bukti render Motlab Facebook berubah atau belum lengkap.')
    manifest=json.loads((project/'film.json').read_text())
    if manifest.get('education') and stamp.get('education_scene_sha256')!=sha(project/'education-scene.mjs'):
        raise ValueError('Bukti render animasi edukasi berubah.')
    if manifest.get('story') and stamp.get('story_scene_sha256')!=sha(project/'story-scene.mjs'):
        raise ValueError('Bukti render cerita topik berubah.')
    plate = manifest.get('backgroundPlate')
    if plate and (stamp.get('background_plate') != plate or plate.get('sha256') != sha(project/PLATE_NAME)):
        raise ValueError('Bukti pelat latar FLUX berubah.')
    production=any(f.get('production_scene') for f in manifest.get('frames',[]))
    if production:
        records=stamp.get('scene_cache')
        if not isinstance(records,list) or len(records)!=4:
            raise ValueError('Bukti render per adegan belum lengkap.')
        for i,record in enumerate(records):
            path=folder/f'scene-{i+1:03}'
            receipt=json.loads((path/'render.json').read_text())
            if (record.get('scene_id')!=f'SCENE_{i+1:03}' or receipt.get('identity')!=record.get('identity')
                    or record.get('media_sha256')!=sha(path/'scene.mp4')):
                raise ValueError('Cache media adegan berubah.')
