"""Prepare the explicitly requested, unpublished two-minute original film.

This example does not alter scheduler settings or publication permissions.
"""
import argparse
import asyncio
import hashlib
import json
import re
import os
import shutil
from pathlib import Path
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed

import edge_tts
import numpy as np

RATE = 48000
DURATION = 120


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2))


def decode(path, speed=1.):
    command = ['ffmpeg', '-v', 'error', '-i', str(path)]
    if speed != 1.:
        command += ['-af', f'atempo={speed:.8f}']
    return np.frombuffer(subprocess.check_output(command +
        ['-ar', str(RATE), '-ac', '1', '-f', 'f32le', '-']), dtype='<f4').copy()


async def voices(folder, story):
    cache = folder / 'voices'
    cache.mkdir(exist_ok=True)
    semaphore = asyncio.Semaphore(2)

    async def turn_voice(turn):
        spec = story['voices'][turn['speaker']]
        identity = dict(text=turn['text'], **spec)
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        mp3 = cache / f"{turn['id']}.mp3"
        receipt = mp3.with_suffix('.json')
        if receipt.exists() and mp3.exists() and json.loads(receipt.read_text()).get('key') == key:
            return
        async with semaphore:
            for attempt in range(3):
                try:
                    data = bytearray()
                    words = []
                    communicator = edge_tts.Communicate(turn['text'], **spec, boundary='WordBoundary')
                    async for part in communicator.stream():
                        if part['type'] == 'audio':
                            data.extend(part['data'])
                        elif part['type'] == 'WordBoundary':
                            words.append(dict(text=part['text'], start=part['offset']/1e7,
                                              end=(part['offset']+part['duration'])/1e7))
                    if not data or not words:
                        raise RuntimeError('Suara neural atau waktu kata kosong.')
                    mp3.write_bytes(data)
                    audio = decode(mp3)
                    save(receipt, dict(key=key, **identity, words=words,
                        duration=len(audio)/RATE, neural=True, fallback=False,
                        sha256=hashlib.sha256(mp3.read_bytes()).hexdigest()))
                    print('VOICE', turn['id'], turn['speaker'], round(len(audio)/RATE, 2), flush=True)
                    return
                except Exception:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(1 + attempt)

    await asyncio.gather(*(turn_voice(turn) for turn in story['turns']))


def stamp(seconds):
    centiseconds = round(seconds * 100)
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    seconds, fraction = divmod(remainder, 100)
    return f'{hours}:{minutes:02}:{seconds:02}.{fraction:02}'


def caption_events(turn, receipt, start, speed, end):
    if turn.get('subtitle'):
        return [dict(start=start, end=end, text=turn['subtitle'])]
    words = [dict(w) for w in receipt['words']]
    position=0
    for word in words:
        match=re.search(re.escape(word['text']),turn['text'][position:],re.I)
        if match:
            left=position+match.start();right=position+match.end()
            punctuation=re.match(r'[,.!?;:]*',turn['text'][right:]).group()
            word['text']=turn['text'][left:right]+punctuation;position=right+len(punctuation)
    result = []
    group = []
    for index, word in enumerate(words):
        group.append(word)
        phrase = ' '.join(item['text'] for item in group)
        if len(group) >= 6 or len(phrase) >= 38 or word['text'].endswith(('.', '?', '!')) or index == len(words)-1:
            a = start + group[0]['start']/speed
            b = min(end, start + word['end']/speed + .10)
            if b-a < .55 and result and a-result[-1]['end'] < .25:
                result[-1]['text'] += ' ' + phrase
                result[-1]['end'] = b
            else:
                result.append(dict(start=a, end=max(a+.55, b), text=phrase))
            group = []
    for index, cue in enumerate(result):
        cue['end'] = min(cue['end'], result[index+1]['start'] if index+1 < len(result) else end)
    return result


def prepare(folder):
    folder.mkdir(parents=True,exist_ok=True)
    story_path=folder/'story.json'
    if not story_path.exists():
        shutil.copyfile(Path(__file__).with_name('assets')/'pocong-simpul-terakhir.json',story_path)
    story = json.loads(story_path.read_text())
    asyncio.run(voices(folder, story))
    measured = [json.loads((folder/'voices'/f"{t['id']}.json").read_text()) for t in story['turns']]
    total = sum(r['duration'] for r in measured)
    # Leave room for the opening knocks, scene transitions and physical action.
    speed = max(1., total/105.)
    if speed > 1.15:
        raise ValueError('Dialog terlalu panjang untuk dua menit; ringkas naskah sebelum render.')
    audio = [decode(folder/'voices'/f"{t['id']}.mp3", speed) for t in story['turns']]
    durations = [len(a)/RATE for a in audio]
    minimum_gaps = .23*(len(audio)-8)
    remainder = DURATION - sum(durations) - minimum_gaps
    weights = [1.8, 1, 3, 1.5, 1, 2, 3, 1.7]
    pauses = [remainder*w/sum(weights) for w in weights]
    timeline = np.zeros(DURATION*RATE, dtype=np.float32)
    scenes = []
    utterances = []
    cues = []
    cursor = 0.
    for scene_index in range(8):
        first = cursor
        selected = [i for i, t in enumerate(story['turns']) if t['scene'] == scene_index]
        cursor += pauses[scene_index]*.40
        for number, i in enumerate(selected):
            start = round(cursor*RATE)
            stop = start + len(audio[i])
            if stop > len(timeline):
                raise ValueError('Ucapan melampaui timeline; audio tidak dipotong.')
            timeline[start:stop] += audio[i]
            a, b = start/RATE, stop/RATE
            utterances.append(dict(**story['turns'][i], start=a, end=b))
            if story['turns'][i]['speaker']=='father':
                size=RATE//24
                padded=np.pad(audio[i],(0,(-len(audio[i]))%size))
                rms=np.sqrt(np.mean(padded.reshape(-1,size)**2,axis=1))
                utterances[-1]['mouth_envelope']=[round(float(x),4) for x in np.clip(rms/.15,0,1)]
            cues.extend(caption_events(story['turns'][i], measured[i], a, speed, b))
            cursor = b + (.23 if number < len(selected)-1 else 0)
        cursor += pauses[scene_index]*.60
        scenes.append(dict(start=first, end=cursor, index=scene_index))
    if abs(cursor-DURATION) > .001:
        raise ValueError('Durasi timeline tidak tepat dua menit.')
    scenes[-1]['end'] = DURATION
    with wave.open(str(folder/'dialogue.wav'), 'wb') as stream:
        stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(RATE)
        stream.writeframes((np.clip(timeline, -.99, .99)*32767).astype('<i2').tobytes())
    save(folder/'timing.json', dict(duration=DURATION, fps=12, scenes=scenes,
        utterances=utterances, captions=cues, measured_voice_seconds=total,
        tempo=speed, speech_truncated=False, publication_allowed=False))
    header = ('[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n'
        'WrapStyle: 0\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n'
        'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, '
        'Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, '
        'Alignment, MarginL, MarginR, MarginV, Encoding\n'
        'Style: Dialogue,DejaVu Sans,48,&H00FFFFFF,&H00FFFFFF,&H00101010,&H60000000,'
        '-1,0,0,0,100,100,0,0,1,3,1,2,80,80,190,1\n'
        'Style: Title,DejaVu Serif,56,&H00FFFFFF,&H00FFFFFF,&H00101010,&H60000000,'
        '0,0,0,0,100,100,1.5,0,1,2,0,8,80,80,120,1\n'
        'Style: Disclosure,DejaVu Sans,26,&H40FFFFFF,&H40FFFFFF,&H00101010,&H60000000,'
        '0,0,0,0,100,100,0,0,1,1,0,8,80,80,200,1\n\n[Events]\n'
        'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    lines = ['Dialogue: 0,0:00:00.10,0:00:03.60,Title,,0,0,0,,{\\fad(150,300)}Simpul Terakhir\n',
             'Dialogue: 0,0:00:00.10,0:00:03.60,Disclosure,,0,0,0,,{\\fad(150,300)}Cerita fiksi\n']
    lines += [f"Dialogue: 0,{stamp(c['start'])},{stamp(c['end'])},Dialogue,,0,0,0,,{c['text']}\n" for c in cues]
    (folder/'captions.ass').write_text(header + ''.join(lines))
    from cinematic_audio_mix import mix
    mixed = folder/'ambience.wav'
    shots = [dict(shot_id=f's{i}', start_frame=round(s['start']*30), end_frame=round(s['end']*30),
        performance=dict(sound_effects='fabric rustle' if i in (2,3,5,6) else 'wind')) for i,s in enumerate(scenes)]
    if mixed.exists():
        previous=json.loads(mixed.with_suffix('.mix.json').read_text())
        if (previous.get('source_sha256')!=hashlib.sha256((folder/'dialogue.wav').read_bytes()).hexdigest()
                or previous.get('output_sha256')!=hashlib.sha256(mixed.read_bytes()).hexdigest()):
            raise ValueError('Audio contoh berubah; gunakan folder versi baru untuk revisi.')
    else:
        mix(folder/'dialogue.wav', mixed, shots, 3600, mood='suspense')
    stereo = np.frombuffer(subprocess.check_output(['ffmpeg','-v','error','-i',str(mixed),
        '-f','f32le','-ar',str(RATE),'-ac','2','-']), dtype='<f4').reshape(-1,2).copy()
    # Original synthetic wooden knocks mark the opening and the closing callback.
    rng = np.random.default_rng(1842)
    knock_times = [.10,.49,.88] + [max(scenes[7]['start'], 116.0)+i*.46 for i in range(3)]
    for moment in knock_times:
        t = np.arange(round(.26*RATE))/RATE
        signal = (.10*np.sin(2*np.pi*165*t)*np.exp(-t*24) +
                  rng.normal(0,.05,len(t))*np.exp(-t*65)).astype(np.float32)
        a = round(moment*RATE)
        stereo[a:a+len(signal)] += signal[:,None]
    with wave.open(str(folder/'soundtrack.wav'), 'wb') as stream:
        stream.setnchannels(2); stream.setsampwidth(2); stream.setframerate(RATE)
        stream.writeframes((np.clip(stereo,-.99,.99)*32767).astype('<i2').tobytes())
    save(folder/'audio-receipt.json', dict(neural_voices=story['voices'], fallback=False,
        duration=DURATION, tempo=speed, truncated=False, original_music=True,
        original_knocks=knock_times, ducking='measured_speech_rms_with_release', publication_allowed=False))
    print(json.dumps(dict(seconds=DURATION, speech_seconds=total, tempo=speed, scenes=scenes)), flush=True)


def finish(folder):
    chunks = [folder/'render_chunks'/f'{i:03}.mp4' for i in range(24)]
    if not all(p.exists() for p in chunks):
        raise ValueError('Semua 24 bagian animasi harus selesai sebelum ekspor final.')
    output = folder/'Simpul-Terakhir-2-menit.mp4'
    identity=json.loads((folder/'render-source.json').read_text())
    native_fps=identity['fps'];hook_start=46*native_fps;hook_frames=round(1.25*native_fps)
    editing=folder/'finishing';editing.mkdir(exist_ok=True)
    def native_cut(source,target,start,count):
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(source),'-vf',
            f'trim=start_frame={start}:end_frame={start+count},setpts=PTS-STARTPTS',
            '-frames:v',str(count),'-an','-c:v','libx264','-crf','16','-preset','fast',
            '-threads','2','-pix_fmt','yuv420p',str(target)],check=True)
    # Assemble the short flash-forward first. A split/trim graph feeding both
    # branches into interpolation can retain the entire film in RAM.
    hook=editing/'hook.mp4';beginning=editing/'beginning.mp4'
    native_cut(chunks[9],hook,native_fps,hook_frames)
    native_cut(chunks[0],beginning,hook_frames,5*native_fps-hook_frames)
    listing=editing/'native-concat.txt'
    listing.write_text(''.join(f"file '{p.resolve()}'\n" for p in [hook,beginning,*chunks[1:]]))
    baseline=editing/'native-edited.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),
        '-c','copy','-movflags','+faststart',str(baseline)],check=True)
    interpolation=('minterpolate=fps=30:mi_mode=mci:mc_mode=obmc:me_mode=bidir:'
        'me=hexbs:mb_size=16:search_param=8:vsbmc=0:scd=fdiff:scd_threshold=8')
    key=hashlib.sha256(baseline.read_bytes()+interpolation.encode()).hexdigest()
    parts=editing/key[:12];parts.mkdir(exist_ok=True)
    def interpolate(index):
        target=parts/f'{index:03}.mp4'
        if target.exists():
            data=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames',
                '-select_streams','v:0','-show_entries','stream=nb_read_frames','-of','json',str(target)]))
            if data['streams'][0]['nb_read_frames']=='150':return target
            raise ValueError('Cached finishing chunk has an invalid frame count.')
        start=index*5*native_fps;left=max(0,start-native_fps//6)
        end=min(120*native_fps,start+5*native_fps+native_fps//3)
        seek=max(0,start-5*native_fps)
        offset=round((start-left)*30/native_fps)
        # Exact native-frame trimming after an integer-second seek avoids
        # fractional-seek drift. Adjacent context keeps motion continuous at
        # five-second cache boundaries; only the final tail uses end padding.
        filters=(f'trim=start_frame={left-seek}:end_frame={end-seek},setpts=PTS-STARTPTS,'
            f'tpad=stop_mode=clone:stop_duration=0.5,{interpolation},'
            f'trim=start_frame={offset}:end_frame={offset+150},setpts=PTS-STARTPTS')
        temporary=target.with_suffix('.part.mp4')
        subprocess.run(['ffmpeg','-v','error','-y','-ss',str(seek/native_fps),
            '-t',str((end-seek)/native_fps),'-i',str(baseline),'-filter_threads','1','-vf',filters,
            '-an','-c:v','libx264','-crf','16','-preset','fast','-threads','1',
            '-pix_fmt','yuv420p',str(temporary)],check=True,timeout=600)
        temporary.replace(target)
        return target
    with ThreadPoolExecutor(max_workers=4) as workers:
        futures=[workers.submit(interpolate,i) for i in range(24)]
        for count,future in enumerate(as_completed(futures),1):
            future.result()
            save(folder/'export-progress.json',dict(completed_parts=count,total_parts=24))
            print('EXPORT_PART',count,'/24',flush=True)
    listing=editing/'delivery-concat.txt'
    listing.write_text(''.join(f"file '{(parts/f'{i:03}.mp4').resolve()}'\n" for i in range(24)))
    filters=(f"scale=1080:1920:flags=lanczos,ass='{folder.resolve()/'captions.ass'}',"
        'fade=t=out:st=119.3:d=0.7')
    subprocess.run(['ffmpeg','-v','error','-y','-f','concat','-safe','0','-i',str(listing),
        '-i',str(folder/'soundtrack.wav'),'-vf',filters,
        '-af','loudnorm=I=-16:TP=-1.5:LRA=9,afade=t=out:st=119.35:d=0.65','-c:v','libx264','-crf','17','-preset','fast',
        '-threads','4','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-ar','48000',
        '-movflags','+faststart','-metadata','title=Simpul Terakhir - Cerita Fiksi',str(output)],check=True)
    probe = json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames',
        '-show_streams','-show_format','-of','json',str(output)]))
    video = next(s for s in probe['streams'] if s['codec_type']=='video')
    if int(video['nb_read_frames']) != 3600 or abs(float(probe['format']['duration'])-120) > .05:
        raise ValueError('Ekspor tidak memenuhi 120 detik / 3600 frame.')
    save(folder/'delivery.json',dict(title='Simpul Terakhir',fiction=True,
        output=output.name,sha256=hashlib.sha256(output.read_bytes()).hexdigest(),
        duration_seconds=float(probe['format']['duration']),width=video['width'],height=video['height'],
        frames=int(video['nb_read_frames']),native_animation_fps=native_fps,native_resolution=identity,delivery_fps=30,
        temporal_interpolation='motion_compensation_with_scene_cut_detection',
        visual_hook=dict(native_start_frame=hook_start,native_end_frame=hook_start+hook_frames,replaces_first_frames=hook_frames),
        actual_3d_geometry=True,publication_allowed=False,probe=probe))
    save(folder/'render-progress.json',dict(completed_chunks=24,total_chunks=24,seconds=120))
    print('FILM_EXPORTED',output,flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--finish', action='store_true')
    parser.add_argument('--render', action='store_true')
    parser.add_argument('--blender', type=Path)
    parser.add_argument('--native-fps',type=int,choices=(12,24),default=12)
    args = parser.parse_args()
    folder=args.folder.resolve()
    if args.render:
        binary=args.blender or shutil.which('blender')
        if not binary:
            binary=Path(__file__).resolve().parents[1]/'data/cinematic-runtime/blender-4.2.3-linux-x64/blender'
        if not Path(binary).is_file():
            raise ValueError('Blender runtime belum tersedia dari instalasi normal.')
        if not (folder/'timing.json').is_file():
            prepare(folder)
        environment=dict(os.environ,POCONG_RENDER_ENGINE='CYCLES')
        from gpu_lease import generation_gpu
        with generation_gpu(timeout=2400):
            from facebook_visual_quality import unload_models
            unload_models()
            with (folder/'render.log').open('a') as log:
                subprocess.run([str(binary),'-b','-t','4','-P',str(Path(__file__).with_name('pocong_film_worker.py')),
                    '--','--folder',str(folder),'--width','720','--height','1280','--fps',str(args.native_fps)],
                    env=environment,stdout=log,stderr=subprocess.STDOUT,check=True)
        finish(folder)
    else:
        (finish if args.finish else prepare)(folder)


if __name__ == '__main__':
    main()
