"""Embed a verified cover in an unsubmitted Short without changing its clock.

This repairs cover availability, never editorial approval or publication holds.
The caller must own the upload-admission locks or recheck remote reservations.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

VERSION = 1


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format',
                                               '-of','json',str(path)],timeout=30))


def audio_hash(path):
    # Hash decoded PCM, not container headers, so an altered audio track cannot
    # hide behind unchanged codec/duration metadata.
    return subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(path),'-map','0:a:0',
        '-acodec','pcm_s16le','-f','hash','-hash','sha256','-'],timeout=120).decode().strip()


def embed(media, sidecar, *, may_replace, backup_dir=None):
    if sidecar.get('thumbnail_strategy') != 'rendered_video_frame':
        return None
    compliance = sidecar.get('shorts_policy_compliance') or {}
    if (sidecar.get('output_format') != 'vertical_short'
            or compliance.get('embedded_cover_frame_retained_as_fallback') is not True
            or compliance.get('thumbnail_strategy') != 'custom_upload_with_rendered_frame_fallback'):
        raise ValueError('Kontrak frame cover sumber belum terbukti.')
    media=Path(media).resolve(); original=sha(media)
    if (sidecar.get('provenance') or {}).get('output_sha256') != original:
        raise ValueError('Hash MP4 berubah; cover tidak boleh ditimpa.')
    poster=media.with_name(media.stem+'_thumb.jpg')
    if not poster.is_file():
        raise ValueError('Artwork cover terpilih belum tersedia.')
    from PIL import Image, ImageStat
    with Image.open(poster) as image:
        if image.size != (1080,1920) or max(ImageStat.Stat(image.convert('RGB').resize((54,96))).stddev)<8:
            raise ValueError('Artwork cover kosong atau ukuran tidak valid.')
    info=probe(media)
    video=next((s for s in info['streams'] if s['codec_type']=='video'),{})
    if not any(s['codec_type']=='audio' for s in info['streams']):
        raise ValueError('Audio sumber hilang.')
    duration=float(info['format']['duration'])
    frames=int(video.get('nb_frames',0)); rate=video.get('avg_frame_rate','0/1')
    if ((video.get('width'),video.get('height'))!=(1080,1920) or not math.isfinite(duration)
            or not 20<=duration<=180 or frames<=0 or rate!='30/1'):
        raise ValueError('Geometri atau clock Short tidak valid.')
    if not may_replace():
        raise ValueError('Media sudah dipegang antrean upload; cover tidak diubah.')
    original_audio=audio_hash(media); poster_hash=sha(poster)
    with tempfile.TemporaryDirectory(prefix='.cover-repair-',dir=media.parent) as work:
        rendered=Path(work)/media.name
        # Replace only the first second's picture. No frame insertion, audio
        # replacement, or subtitle-clock shift is performed.
        subprocess.run(['ffmpeg','-v','error','-y','-filter_complex_threads','2','-i',str(media),
            '-loop','1','-i',str(poster),'-filter_complex',
            "[1:v]scale=1080:1920,setsar=1[poster];[0:v][poster]overlay=enable='lt(t,1)':shortest=1[v]",
            '-map','[v]','-map','0:a:0','-map_metadata','0','-frames:v',str(frames),
            '-c:v','libx264','-preset','fast','-crf','18','-threads','2','-pix_fmt','yuv420p',
            '-c:a','copy','-movflags','+faststart',str(rendered)],check=True,capture_output=True,timeout=360)
        check=probe(rendered);stream=next(s for s in check['streams'] if s['codec_type']=='video')
        if (int(stream.get('nb_frames',0))!=frames or stream['avg_frame_rate']!=rate
                or abs(float(check['format']['duration'])-duration)>.1
                or audio_hash(rendered)!=original_audio):
            raise ValueError('Perbaikan cover mengubah clock atau audio; file asli dipertahankan.')
        subprocess.run(['ffmpeg','-v','error','-xerror','-threads','1','-i',str(rendered),'-f','null','-'],
                       check=True,capture_output=True,timeout=180)
        evidence=dict(version=VERSION,method='poster_in_existing_first_second',
            start_seconds=0,end_seconds=1,selected_seconds=.5,
            original_sha256=original,output_sha256=sha(rendered),poster_sha256=poster_hash,
            frame_count=frames,fps=30,duration_seconds=float(check['format']['duration']),
            audio_pcm_sha256=original_audio,full_decode_passed=True,clock_preserved=True,
            editorial_approval_changed=False,publication_hold_changed=False)
        if sha(media)!=original or sha(poster)!=poster_hash or not may_replace():
            raise ValueError('Identitas atau reservasi upload berubah selama repair; hasil ditahan.')
        if backup_dir is not None:
            backup=Path(backup_dir);backup.mkdir(parents=True,exist_ok=True)
            target=backup/media.name
            if target.exists() and sha(target)!=original:
                raise ValueError('Backup repair sudah dimiliki versi lain.')
            if not target.exists():shutil.copyfile(media,target)
            (backup/(media.stem+'.json')).write_text(json.dumps(sidecar,ensure_ascii=False,indent=2))
        updated=deepcopy(sidecar)
        updated.update(thumbnail_strategy='embedded_shorts_cover_frame',
            embedded_cover_window_seconds=1,thumbnail_frame_seconds=.5,thumbnail_keyframe_seconds=.5,
            embedded_cover_frame_evidence=evidence)
        updated['shorts_policy_compliance']['thumbnail_strategy']='custom_upload_with_embedded_frame_fallback'
        updated['provenance']['output_sha256']=evidence['output_sha256']
        if isinstance(updated.get('thumbnail_curiosity'),dict):
            updated['thumbnail_curiosity'].update(source_video_sha256=evidence['output_sha256'],
                cover_origin_video_sha256=original)
        # Exposure/crop/semantic review stays exactly as recorded. Cover
        # availability must never synthesize a QC pass or a human checkbox.
        temporary=Path(work)/'sidecar.json'
        temporary.write_text(json.dumps(updated,ensure_ascii=False,indent=2)+'\n')
        os.replace(rendered,media)
        os.replace(temporary,media.with_suffix('.json'))
        sidecar.clear();sidecar.update(updated)
    return evidence
