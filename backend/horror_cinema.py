"""Opt-in original ten-minute horror cinema, using the existing local engines."""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse
import wave

VERSION = 1
MARKER = 'PROFIL PRODUKSI: horor_sinematik_lokal_v1'
COMMAND = re.compile(r'^\s*/horor(?:\s|$)', re.I)
_ACTIVE = ContextVar('horror_cinema_active', default=False)
STYLE = ('Original mature stylized 3D horror animated film, grounded proportions and expressive acting; '
         'cinematic widescreen composition, motivated practical lighting, deep teal moonlit shadows, '
         'restrained warm tungsten highlights, readable faces and silhouette detail, tactile weathered '
         'surfaces, coherent connected geometry, subtle volumetric haze. No comic panels, collage, '
         'floating portraits, excessive darkness, gore or text inside artwork.')
DEFAULT_PREMISE = ('Pintu Ketujuh. Seorang teknisi radio dewasa bernama Saka menerima rekaman suara '
    'mendiang kakaknya dari stasiun pemancar yang sudah ditutup. Bersama penjaga arsip bernama Mira, '
    'ia masuk untuk mematikan pemancar sebelum pukul tiga. Setiap kali suara di radio dijawab, '
    'satu pintu baru muncul di lorong. Nomor pintu mengarah ke malam kecelakaan kakaknya. '
    'Bangun misteri melalui bekas jelaga, pita yang diputar terbalik, dan satu kursi kosong yang '
    'selalu berpindah. Klimaks mengungkap bahwa suara itu meniru rasa bersalah Saka; ia harus '
    'memilih menyelamatkan Mira atau mengejar suara kakaknya. Akhiri konflik utama dengan tuntas '
    'dan sisakan satu tanda mengusik yang sudah ditanam sejak awal. Cerita fiksi orisinal, '
    'seram dan dramatis, sekitar 10 menit, tanpa komedi atau kekerasan grafis.')
DIRECTION = ('Build dread through spatially coherent blocking and offscreen threat, negative space, '
             'slow motivated push-ins, over-shoulder reaction/reverse shots and inserts of story props. '
             'Reveal the threat in stages; preserve geography, light direction and screen direction. '
             'Use concrete small bodily actions that the local image-conditioned model can perform. '
             'Keep the horror sincere and dramatic; no random comedy, constant jump scares or filler.')
BEATS = (
    (0, 30, 'cold_open', 'An impossible event and an immediate personal risk.'),
    (30, 90, 'orientation', 'Establish the protagonist, an emotional stake and the location.'),
    (90, 180, 'warning', 'Demonstrate a precise supernatural rule and plant a physical clue.'),
    (180, 270, 'breach', 'A motivated choice breaks the rule and causes a consequence.'),
    (270, 390, 'escalation', 'Three distinct, causally linked threats worsen the situation.'),
    (390, 465, 'false_escape', 'A plausible escape fails because of an earlier clue.'),
    (465, 555, 'climax', 'The planted clue reveals the truth; a costly choice resolves the threat.'),
    (555, 600, 'payoff', 'Complete the emotional arc, then one earned unsettling final image.'),
)


def selected(script):
    return bool(COMMAND.match(script or '') or re.search(r'^'+re.escape(MARKER)+r'\s*$', script or '', re.M))


def active():
    return _ACTIVE.get()


def mark(script):
    return script if re.search(r'^'+re.escape(MARKER)+r'\s*$',script,re.M) else MARKER+'\n'+script


@contextmanager
def context(enabled=True):
    token=_ACTIVE.set(enabled)
    try:yield
    finally:_ACTIVE.reset(token)


def capabilities():
    return dict(version=VERSION,command='/horor',target_seconds=600,aspect='16:9',
        output_width=1920,output_height=1080,visual_style='stylized_3d_horror',
        motion='local_image_conditioned_subject_motion',paid_fallback=False,still_fallback=False,
        checkpointed_segments=True,local_visual_preflight=True,publication_review_required=True,
        reference_assets_reused=False,lip_sync=False)


def local_planner(config):
    if config.enabled and urlparse(config.base_url).hostname not in {
            '127.0.0.1','localhost','::1','host.docker.internal'}:
        raise ValueError('Horor sinematik lokal memerlukan model penulis lokal; provider berbayar tidak dipilih otomatis.')


def planner_config(config):
    """Use an installed local writer for this request without changing settings."""
    if not config.enabled:return config
    if urlparse(config.base_url).hostname in {'127.0.0.1','localhost','::1','host.docker.internal'}:
        return config
    from dataclasses import replace
    from facebook_visual_quality import call
    models=call('/api/tags').get('models',[])
    candidates=[m for m in models if 'embed' not in m.get('name','').casefold()
                and '-vl' not in m.get('name','').casefold() and 0<m.get('size',0)<=5*1024**3]
    if not candidates:raise ValueError('Model penulis lokal belum terpasang; cerita ditahan tanpa memakai provider berbayar.')
    candidates.sort(key=lambda m:(0 if 'llama3.2-id' in m['name'] else 1 if 'llama3.2' in m['name'] else 2,m['size']))
    return replace(config,base_url='http://127.0.0.1:11434/v1',api_key='',model=candidates[0]['name'],timeout=max(300,config.timeout))


def complete(config,messages):
    """Keep even transport-error retries on local services, without API fallback."""
    local_planner(config)
    if urlparse(config.base_url).port==11434:
        from urllib.request import Request,urlopen
        from gpu_lease import generation_gpu
        from facebook_visual_quality import unload_models
        body=dict(model=config.model,messages=messages,stream=False,format='json',keep_alive=0,
            options=dict(num_ctx=16384,num_predict=10000,num_thread=3,temperature=.65,repeat_penalty=1.12))
        request=Request(config.base_url.rstrip('/').removesuffix('/v1')+'/api/chat',
            data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with generation_gpu(timeout=2400):
            unload_models()
            try:
                with urlopen(request,timeout=max(360,config.timeout)) as stream:
                    response=json.loads(stream.read(2*1024*1024))
                if response.get('done_reason')=='length':
                    raise ValueError('Naskah lokal terpotong batas token; jangan diterima sebagai cerita utuh.')
                return response['message']['content']
            finally:unload_models()
    from llm import _completion_request
    return _completion_request(config,messages,json_mode=True,temperature=.65)


def outline_direction():
    return ('MODE HOROR SINEMATIK LOKAL: cerita fiksi ORISINAL sekitar 10 menit, 24-30 adegan, '
        '1050-1350 kata narasi/dialog Indonesia. '+STYLE+' '+DIRECTION+' '
        'Gunakan alur berikut sebagai fungsi dramatis, bukan judul wajib: '+
        json.dumps([dict(start=a,end=b,beat=c,purpose=d) for a,b,c,d in BEATS])+'. '
        'Jangan menyalin Warung Setan, Indra/Rani, sendok terkutuk atau dialog referensi. '
        'Jangan mengaku cerita nyata; jangan jadikan anak kecil sebagai korban. '
        'Tiap adegan memuat aksi yang terlihat, sebab-akibat, properti yang berubah keadaan, dan '
        'satu informasi baru. Bunyi ketukan/langkah/pintu hanya muncul jika ada peristiwa pemicunya.\n')


def direct(storyboard):
    words=sum(len(scene.narration.split()) for scene in storyboard.scenes)
    if not 18<=len(storyboard.scenes)<=36 or not 950<=words<=1650:
        raise ValueError('Naskah horor 10 menit belum cukup utuh: perlu 18-36 adegan dan 950-1650 kata; tidak dipanjangkan dengan gambar diam.')
    storyboard.art_bible=(STYLE+' '+storyboard.art_bible)[:850]
    storyboard.director_bible=(DIRECTION+' '+storyboard.director_bible)[:1100]
    for scene in storyboard.scenes:
        scene.voice_rate=scene.voice_rate or '-8%'
        scene.voice_pitch=scene.voice_pitch or '-2Hz'
        scene.on_screen_text=''
        scene.transition='match_action' if scene.narrative_role!='orientation' else 'cinematic_dissolve'
        scene.director_direction=DIRECTION+' '+scene.director_direction
    return storyboard


def measured_timing(durations):
    speech=sum(durations)
    if not 480<=speech<=680:
        raise ValueError(f'Narasi horor terukur {speech:.1f} detik belum cocok untuk 10 menit; revisi naskah, tanpa freeze atau potong suara.')
    return 600.0


def prepared_script(outline,work_dir,config,expand):
    """Resume the same accepted draft rather than asking the writer again."""
    from deployment_runtime import write_json
    from facebook_visual_quality import digest
    root=Path(work_dir);stamp=root/'horror-script-checkpoint.json';path=root/'production_script.txt'
    key=hashlib.sha256(outline.encode()).hexdigest()
    if stamp.is_file():
        saved=json.loads(stamp.read_text())
        if saved.get('outline_sha256')!=key or not path.is_file() or saved.get('sha256')!=digest(path):
            raise ValueError('Checkpoint naskah horor berubah; produksi ditahan agar cerita tidak berganti saat dilanjutkan.')
        return path.read_text(),saved['expansion']
    text,expansion=expand(outline,config,target_duration=600)
    text=text.strip()+'\n'
    temporary=path.with_suffix('.txt.part');temporary.write_text(text);temporary.replace(path)
    write_json(stamp,dict(version=VERSION,outline_sha256=key,sha256=digest(path),expansion=expansion))
    return text,expansion


def voice_cache(scene,scene_dir):
    import os
    from long_animate import scene_voice
    voice=scene_voice(scene)
    options={key:os.environ.get(key,'') for key in ('LONG_ANIMATE_VOICE_MODE','LONG_ANIMATE_VOICE',
        'LONG_ANIMATE_VOICE_MALE','LONG_ANIMATE_VOICE_FEMALE','LONG_ANIMATE_VOICE_RATE',
        'LONG_ANIMATE_VOICE_PITCH','LONG_ANIMATE_VOICE_VOLUME','LONG_ANIMATE_TTS_PROFILE',
        'CINEMATIC_TTS_PROVIDER','LONG_ANIMATE_ESPEAK_SPEED')}
    identity=dict(version=VERSION,narration=scene.narration,dialogue=scene.dialogue_turns,
        voice=voice,rate=scene.voice_rate,pitch=scene.voice_pitch,options=options)
    return Path(scene_dir)/f'horror-voice-{scene.index:02}.json',json.loads(json.dumps(identity))


def cached_voice(scene,scene_dir):
    from facebook_visual_quality import digest
    stamp,key=voice_cache(scene,scene_dir)
    try:
        saved=json.loads(stamp.read_text());path=Path(scene_dir)/saved['file']
        if Path(saved['file']).name!=saved['file'] or saved['identity']!=key or digest(path)!=saved['sha256']:return None
        for name,value in saved['performance'].items():setattr(scene,name,value)
        return scene,path,saved['seconds']
    except (OSError,KeyError,TypeError,ValueError):return None


def save_voice(scene,scene_dir,path,seconds):
    from facebook_visual_quality import digest
    from deployment_runtime import write_json
    stamp,key=voice_cache(scene,scene_dir)
    performance={name:getattr(scene,name) for name in ('voice_provider','voice_gender','voice_name','speech_words')}
    write_json(stamp,dict(identity=key,file=Path(path).name,sha256=digest(path),seconds=seconds,performance=performance))


def render_motion(shot,image_path,scene_dir,progress=None):
    from long_animate import _focused_video_generation_prompt
    from facebook_3d_motion import render_shot
    output=Path(scene_dir)/f'horror-{shot.index:03}.mp4'
    prompt=_focused_video_generation_prompt(shot)
    # Put the action before continuity prose so the bounded native request
    # retains the performance. The source image supplies the original design.
    prompt=(f'{shot.animation_direction} {prompt} '+DIRECTION)[:1480]
    seed=int(hashlib.sha256((shot.visual_prompt+str(shot.index)).encode()).hexdigest()[:8],16)%2147483647
    receipt=render_shot(image_path,output,prompt,round(shot.duration*30),seed,progress=progress)
    from deployment_runtime import write_json
    write_json(output.with_suffix('.neural.json'),receipt)
    shot.motion_provider='local_wan_vace_horror_3d'
    return output


def checked_image(shot,path,art_bible,reference=None,approved_source=None,progress=None,variant=''):
    import shutil
    from facebook_film import generate_image
    from facebook_visual_quality import checked_asset, digest
    from long_animate import _focused_image_generation_prompt
    prompt=(STYLE+' '+_focused_image_generation_prompt(shot))[:5000]
    seed=int(hashlib.sha256((art_bible+str(shot.index)+variant).encode()).hexdigest()[:8],16)%2147483647
    from deployment_runtime import write_json
    if approved_source:
        marker=Path(path).with_suffix('.approved-source.json');checksum=digest(approved_source)
        try:previous=json.loads(marker.read_text()).get('sha256')
        except (OSError,ValueError):previous=None
        if previous!=checksum or not Path(path).is_file():
            shutil.copy2(approved_source,path);write_json(marker,dict(sha256=checksum))
    else:checksum=None
    report=checked_asset(path,prompt,prompt,seed,lambda text,value:generate_image(text,path,value,'16:9'),
        reference=reference,reuse_existing=bool(approved_source),progress=progress,
        contract=dict(aspect='16:9',approved_source_sha256=checksum))
    write_json(Path(path).with_suffix('.horror-visual.json'),dict(prompt=prompt,reference=str(reference) if reference else None,report=report))
    shot.qa_score=report['result']['confidence'];shot.qa_attempts=1
    return 'local_z_image_horror_3d'


def soundscape(storyboard,shots,scene_dir,duration,transition):
    """Original local room tone and story-motivated cues; no stock download."""
    import numpy as np
    from long_animate import StoryAudioAsset,StorySoundCue,_compiled_visible_moment
    root=Path(scene_dir);rate=48000
    def asset(path,title,kinds=()):
        return StoryAudioAsset(path,title,'ClipForge local synthesis','Original procedural audio','',
            'local://horror-cinema',moods=('suspense',),kinds=kinds,max_duration=1.3,mix_gain=.13)
    bed=root/'horror-room-tone.wav'
    with wave.open(str(bed),'wb') as stream:
        stream.setparams((1,2,rate,0,'NONE','not compressed'))
        rng=np.random.default_rng(2317)
        for start in range(0,int(duration)+1,5):
            count=round(min(5,max(0,duration-start))*rate)
            if not count:break
            t=start+np.arange(count)/rate
            intensity=np.interp(t,[0,30,90,180,270,390,465,530,550,555,590,600],
                [.2,.15,.22,.3,.45,.6,.25,.75,.05,.35,.1,0])
            noise=rng.normal(0,1,count);noise=np.convolve(noise,np.ones(97)/97,mode='same')
            envelope=np.minimum(t/3,1)*np.minimum((duration-t)/3,1)
            audio=(.06*np.sin(2*np.pi*49*t)+.025*np.sin(2*np.pi*73.4*t)+.08*noise)*intensity*envelope
            stream.writeframes((np.clip(audio,-.3,.3)*32767).astype('<i2').tobytes())
    cursor=0.;cues=[];last=-20.;seen_scenes=set()
    for shot in shots:
        visible=_compiled_visible_moment(shot.visual_prompt) or ''
        text=(shot.narration+' '+visible).casefold()
        kind=next((name for name,pattern in [('knock',r'ketuk|knock'),('creak',r'berderit|creak'),
            ('footstep',r'langkah kaki|footstep'),('sting',r'terungkap|menampakkan|reveal')] if re.search(pattern,text)),None)
        if kind and shot.scene_index not in seen_scenes and cursor-last>=18 and len(cues)<18:
            effect=root/f'horror-{kind}.wav'
            if not effect.is_file():
                t=np.arange(round(1.3*rate))/rate;rng=np.random.default_rng(412)
                if kind in {'knock','footstep'}:
                    audio=sum(.22*np.sin(2*np.pi*85*(t-o))*np.exp(-np.maximum(t-o,0)*25)*(t>=o) for o in (0,.3,.65))
                else:
                    audio=.12*np.sin(2*np.pi*(180*t+45*t*t))*np.sin(np.pi*t/1.3)**2+.015*rng.normal(size=len(t))
                with wave.open(str(effect),'wb') as stream:
                    stream.setparams((1,2,rate,0,'NONE','not compressed'));stream.writeframes((audio*32767).astype('<i2').tobytes())
            cues.append(StorySoundCue(time=cursor+.15,kind=kind,asset=asset(effect,'Original '+kind,(kind,))))
            last=cursor
            seen_scenes.add(shot.scene_index)
        cursor+=shot.duration-transition
    return asset(bed,'Original evolving horror room tone'),cues
