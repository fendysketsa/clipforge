"""Isolated Facebook workspace, durable uploads, and shared-browser session routes."""
from __future__ import annotations

from datetime import datetime, timezone
from contextlib import nullcontext
import json
import logging
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import uuid
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

import facebook_browser as browser
import facebook_strategy as strategy
import facebook_monetization as monetization
import facebook_activity as activity
import facebook_originals as originals
import facebook_stories as stories
import facebook_runner
import facebook_autopilot
import facebook_creative as creative
import facebook_motion as motion
import facebook_cleanup
import facebook_story_catalogue as fiction
import facebook_storytelling as storytelling
import facebook_trends
import facebook_destinations as destinations
import facebook_identity
from source_download import redact as redact_diagnostic


class FacebookJobInput(BaseModel):
    url: str = Field(default='', max_length=2000)
    source_file: str = Field(default='', max_length=255)
    niche: Literal['tech_daily', 'digital_simple', 'life_story'] = 'tech_daily'
    max_duration: int = Field(default=38, ge=26, le=55)
    top: int = Field(default=1, ge=1, le=3)
    rights: Literal['owned', 'permission_no_credit']
    rights_evidence: str = Field(min_length=20, max_length=2000)
    creator_perspective: str = Field(default='', max_length=4000)
    allow_reprocess_source: bool = False


class FacebookUploadInput(BaseModel):
    job_id: str
    clip_url: str
    kind: Literal['reel','story'] = 'reel'
    destination_id: str | None = Field(default=None,pattern=r'^[a-z][a-z0-9_-]{0,31}$')


class FacebookAutopilotInput(BaseModel):
    enabled: bool
    series: str | None = Field(default=None,max_length=32)
    extra_story_enabled: bool | None = None
    extra_story_time: str | None = Field(default=None,max_length=5)
    trends_enabled: bool | None = None
    render_style: Literal['cinematic_3d','animated_2d'] | None = None
    long_story_enabled: bool | None = None


class FacebookOriginalInput(BaseModel):
    request_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    topic: str | None = Field(default=None,max_length=140)
    series: str | None = Field(default=None,max_length=32)
    custom_topic: str | None = Field(default=None,max_length=900)
    style: str | None = Field(default=None,max_length=32)
    destination_id: str | None = Field(default=None,pattern=r'^[a-z][a-z0-9_-]{0,31}$')
    shot_count: Literal[6,7] | None = None
    format: Literal['informative','adaptive'] | None = None
    references: list[str] | None = Field(default=None,max_length=6)


class FacebookDestinationInput(BaseModel):
    id: str = Field(pattern=r'^[a-z][a-z0-9_-]{0,31}$')
    label: str = Field(min_length=1,max_length=80)
    profile_url: str = Field(max_length=300)
    niche: str = Field(min_length=10,max_length=300)
    theme_keys: list[Literal['horror','nostalgia','comedy','digital_life']] = Field(min_length=1,max_length=4)


class FacebookRotationInput(BaseModel):
    enabled: bool


class FacebookVerifyInput(BaseModel):
    video_url: str


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def retry_block_reason(row):
    if row.get('submission_started') or row.get('upload_confirmed') or row.get('video_url'):
        return 'Post mungkin sudah dikirim. Cocokkan remote; upload ulang diblokir.'
    if row.get('recovery_status')=='skipped':
        return 'Story lama dilewati otomatis sebelum pernah dikirim. Catatan dan file tetap dipertahankan.'
    if row.get('status') != 'failed':
        return 'Retry hanya tersedia untuk upload yang gagal sebelum Post.'
    if row.get('attempts', 1) >= 3:
        return 'Batas tiga percobaan tercapai. Periksa kendala sebelum melanjutkan.'
    return None


def start_background(target, *args):
    threading.Thread(target=target, args=args, daemon=True).start()


class Store:
    def __init__(self, path: Path):
        self.path, self.lock = path, threading.RLock()
        # Corrupt persisted records must never become an empty duplicate ledger.
        self.data = json.loads(path.read_text()) if path.exists() else {'schema': 1, 'uploads': {}, 'session': {}}
        if self.data.get('schema') != 1 or not isinstance(self.data.get('uploads'), dict):
            raise RuntimeError('Data Facebook tidak valid; ledger dipertahankan untuk pemeriksaan.')

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='.facebook-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(self.data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def update(self, identifier: str, **changes):
        with self.lock:
            self.data['uploads'][identifier].update(**changes, updated_at=now())
            self.save()


def install(app, api):
    stores: dict[str, Store] = {}
    stores_lock = threading.Lock()

    def store() -> Store:
        path = api.JOBS_PATH.parent / 'facebook_workspace.json'
        with stores_lock:
            if str(path) not in stores:
                stores[str(path)] = Store(path)
            return stores[str(path)]

    def session_check(open_login=False):
        data = store()
        with api.social_upload_turn():
            with data.lock:
                previous = dict(data.data.get('session') or {})
                known_pages=[dict(row) for row in (data.data.get('destinations') or {}).values() if row.get('verified')]
            expected=previous.get('verified_profile_id','')
            if expected and known_pages:
                with browser.connection() as context:
                    active=browser.active_user(context)
                    page=next((row for row in known_pages if row.get('profile_id')==active and row.get('owner_id')==expected),None)
                    if page and browser.logged_user(context)==expected:
                        facebook_identity.switch(context,previous.get('profile_name') or page.get('owner_switch_label'),expected)
            result = browser.check_session(open_login=open_login,
                expected_profile=previous.get('verified_profile_id', ''))
        with data.lock:
            if result.get('account_verified'):
                result['verified_profile_id'] = result['profile_id']
            elif previous.get('verified_profile_id'):
                result['verified_profile_id'] = previous['verified_profile_id']
            data.data['session'] = result
            data.save()
        return result

    def cleanup_local():
        try:
            return facebook_cleanup.cleanup_once(api,store())
        except Exception as exc:
            # A filesystem/ledger failure must never demote a confirmed remote
            # upload to an ambiguous submission or trigger another Post.
            logging.getLogger(__name__).warning('Facebook local cleanup deferred: %s',type(exc).__name__)
            return dict(cleaned_uploads=0,removed_files=0,freed_bytes=0,deferred=1,
                        errors=[dict(error=type(exc).__name__)])

    def retire_upload_clip(row):
        """Autopilot productions whose upload was discarded leave no stuck card."""
        if not row.get('autopilot_key'):
            return
        with api.jobs_lock:
            job = api.jobs.get(row.get('job_id'))
            if not job:
                return
            remaining = [clip for clip in job.clips if clip.url != row.get('clip_url')]
            if len(remaining) == len(job.clips):
                return
            if remaining:
                api.jobs[job.id] = job.model_copy(update=dict(clips=remaining, updated_at=now()))
            else:
                api.jobs.pop(job.id, None)
            try:
                api.save_jobs_unlocked()
            except Exception:
                api.jobs[job.id] = job

    def discard_upload(identifier, reason=''):
        """Delete a failed/unconfirmed upload so it never blocks the lane."""
        data = store()
        with data.lock:
            row = data.data['uploads'].pop(identifier, None)
            if not row:
                return None
            for run in data.data.get('autopilot_runs', {}).values():
                if (run.get('upload_id') == identifier or
                        (row.get('autopilot_key') and run.get('key') == row.get('autopilot_key'))):
                    if run.get('status') not in {'completed', 'dropped', 'cancelled'}:
                        run.update(status='dropped', updated_at=now(),
                            message=reason or 'Upload gagal atau tidak terverifikasi; entri dihapus.')
            data.save()
        retire_upload_clip(row)
        return row

    def destination_browser(row):
        data=store()
        with data.lock:
            target=destinations.row_destination(data.data,row,ready=True)
            owner=dict(data.data.get('session') or {})
        return facebook_identity.using(target,owner) if target['kind']=='page' else browser.connection()
    api.facebook_destination_browser=destination_browser

    def qc(job, clip):
        issues = []
        data=store()
        with data.lock:
            planned=data.data.get('autopilot_runs',{}).get(job.request.facebook_autopilot_key) or {}
        if fiction.retired(planned) or fiction.retired(clip.title or job.source_title or ''):
            issues.append('Tema Pak RT/ronda dinonaktifkan operator untuk publikasi berikutnya.')
        if job.request.target_platform != 'facebook':
            issues.append('Hanya render khusus Facebook yang dapat diunggah di ruang ini.')
        if job.status != 'completed':
            issues.append('Produksi belum selesai.')
        if job.request.publication_review_required or job.request.review_only:
            issues.append('Publication hold masih aktif.')
        if (not job.request.confirm_source_rights or not job.request.facebook_source_rights
                or len(job.request.source_rights_evidence.split()) < 6):
            issues.append('Bukti kepemilikan/izin tanpa atribusi belum lengkap.')
        path = api.output_path_from_url(clip.url)
        if path is None or not path.is_file() or not path.resolve().is_relative_to(api.OUTPUTS_DIR.resolve()):
            return {'decision': 'HOLD', 'issues': [*issues, 'File hasil tidak ditemukan.']}
        encoded_duration=None
        sidecar=api.clip_sidecar_payload(clip)
        source_plan=sidecar.get('original_demo') if job.request.facebook_autopilot_key else None
        try:
            probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                '-show_format', '-of', 'json', str(path)], timeout=20))
            issues.extend(strategy.media_issues(probe,storytelling_plan=source_plan))
            encoded_duration=float(probe['format']['duration']) if not strategy.media_issues(probe,storytelling_plan=source_plan) else None
        except Exception:
            issues.append('Media encoded belum dapat diverifikasi.')
        facebook = sidecar.get('facebook') or {}
        if facebook.get('version') != strategy.VERSION:
            issues.append('Profil render Facebook belum terverifikasi.')
        if (facebook.get('watermark') or {}).get('style_version') != 2:
            issues.append('Watermark Short yang sama belum terverifikasi.')
        render = sidecar.get('render_quality_qc') or {}
        if render.get('quality_gate_passed') is not True or render.get('blocking') is True:
            issues.append('QC render belum lulus.')
        if job.request.facebook_source_rights == 'permission_no_credit':
            readiness = sidecar.get('monetization_readiness') or {}
            if not api.monetization_readiness_is_eligible(sidecar, readiness):
                issues.append('Transformasi editorial materi berizin belum cukup terverifikasi.')
        if clip.context_recut_required or clip.religious_review_required or clip.narrative_arc_complete is not True:
            issues.append('Konteks atau akhir ucapan belum aman.')
        automatic = bool(job.request.facebook_autopilot_key and originals.automatic_pass(path,job.id,clip.url))
        if job.request.facebook_autopilot_key and not automatic:
            issues.append('QC independen produksi otomatis belum memberikan PASS_UPLOAD untuk file ini.')
        elif not clip.is_correct and not automatic:
            issues.append('Tonton preview lalu tandai hasil sudah diperiksa.')
        caption = str(facebook.get('caption') or '')
        if not caption or not strategy.public_caption(caption):
            issues.append('Caption Facebook belum tersedia.')
        if any(marker in caption.lower() for marker in ['http://', 'https://', 'www.', 'sumber:', 'source:', 'credit:']):
            issues.append('Caption publik masih mengandung sumber atau tautan.')
        try:profile=storytelling.settings(source_plan or {})
        except ValueError:profile=None  # media_issues already records the invalid-profile hold.
        return {'decision': 'HOLD' if issues else 'PASS_UPLOAD', 'issues': issues,
                'caption': caption, 'sha256': api.file_sha256(path),
                'checked_at': now(), 'duration_target': profile['target_seconds'] if profile else 30,
                'max_seconds': profile['max_seconds'] if profile else 55,
                'encoded_duration_seconds': encoded_duration,
                'monetization': monetization.clip_assessment(job)}

    def run_upload(identifier):
        data = store()
        with api.social_upload_turn():
            with data.lock:
                row = dict(data.data['uploads'][identifier])
                if row['status'] != 'queued' or row.get('submission_started'):
                    return
            try:
                # Share the cooldown with YouTube/TikTok; the durable Facebook
                # ledger additionally provides the same interval for all lanes.
                import time
                remaining = api.social_upload_cooldown_remaining()
                if remaining:
                    time.sleep(min(600, remaining))
                with data.lock:
                    if data.data['uploads'][identifier]['status'] != 'queued':return
                    duplicate=next((other for key,other in data.data['uploads'].items()
                        if key!=identifier and row.get('sha256') and other.get('sha256')==row['sha256']
                        and (other.get('upload_confirmed') or other.get('submission_started') or other.get('video_url'))),None)
                if duplicate:
                    discard_upload(identifier, 'Video yang sama sudah dikirim; duplikat dihapus.')
                    return
                job, clip, _ = api.find_job_clip(row['job_id'], row['clip_url'])
                audit = qc(job, clip)
                if row.get('kind')=='story' and (audit.get('encoded_duration_seconds') or 0)>55:
                    raise RuntimeError('Facebook Story menerima video hingga 55 detik. Pilih Reel untuk video ini.')
                if audit['issues'] or audit.get('sha256') != row['sha256']:
                    raise RuntimeError('; '.join(audit['issues']) or 'File berubah sejak masuk antrean.')
                data.update(identifier, status='running', started_at=now(), message='Memeriksa akun dan menyiapkan Reel.')
                if row.get('autopilot_key') and not facebook_autopilot.config(data.data.get('autopilot'))['enabled']:
                    raise RuntimeError('Otomasi dijeda sebelum publikasi; file dipertahankan.')
                if row.get('autopilot_key'):
                    account=((data.data.get('destinations') or {}).get(row.get('destination_id'),{}).get('monetization')
                             if row.get('destination_id','main')!='main' else data.data.get('monetization')) or {}
                    if (account.get('program') or {}).get('state')=='restricted' or (account.get('policy') or {}).get('state')=='restricted':
                        raise RuntimeError('Pembatasan Facebook masih aktif; publikasi otomatis ditahan.')
                upload_function = browser.upload_story if row.get('kind') == 'story' else browser.upload
                with data.lock:
                    target=destinations.row_destination(data.data,row,ready=True)
                    owner=dict(data.data.get('session') or {})
                page_target=target if target['kind']=='page' else None
                with facebook_identity.using(target,owner) if page_target else nullcontext():
                    result = upload_function(api.output_path_from_url(clip.url), row['caption'], row['profile_id'],
                        lambda **changes: data.update(identifier, **changes),
                        **({'destination':page_target} if page_target else {}))
                if result.get('upload_confirmed') is True:
                    data.update(identifier, **result, finished_at=now())
                    cleanup_local()
                else:
                    discard_upload(identifier, result.get('message') or 'Upload tidak terkonfirmasi; entri dihapus.')
            except Exception as exc:
                discard_upload(identifier, str(exc)[:500])

    def workspace_config():
        data = store()
        with data.lock:
            status = dict(data.data.get('session') or {})
        return dict(version=strategy.VERSION,target_email=browser.TARGET_EMAIL,
            target_seconds=storytelling.DEFAULT_PROFILE['target_seconds'],max_seconds=storytelling.MAX_REEL_SECONDS,
            shot_seconds=storytelling.SHOT_SECONDS,
            shared_browser=api.social_browser_is_shared(),session=status,
            niches=[{'key':key,**value} for key,value in strategy.NICHES.items()],
            story_styles=[dict(key=key,label=value['label'],description=value['concept'])
                          for key,value in stories.STYLES.items() if key!='horor_lucu'],
            login_note='Facebook memerlukan sesi akun terverifikasi dan dapat meminta login ulang.')

    @app.get('/api/facebook/config')
    def config():
        status=workspace_config()['session']
        return {'version': strategy.VERSION, 'monetization_version': monetization.VERSION,
                'autopilot_version': facebook_autopilot.VERSION, 'activity_version': activity.VERSION,
                'background_browser_policy': 'on_demand',
                'bonus_priority_version': 1,
                'creative_policy_version': creative.VERSION, 'creative_strategy': creative.brief(),
                'local_cleanup_version': facebook_cleanup.VERSION,
                'terminal_cleanup_version': facebook_cleanup.TERMINAL_VERSION,
                'educational_motion_version': motion.VERSION,
                'originals_request_version': 1,
                'original_renderer': originals.motlab.capabilities(),
                'upload_retry_policy_version': 1,
                'autonomous_recovery_version': 1,
                'education_catalogue_version': originals.education.VERSION,
                'story_catalogue_version': stories.VERSION,
                'trend_discovery_version': facebook_trends.VERSION,
                'production_engine': originals.production.capabilities(),
                'story_styles': [dict(key=key,label=value['label'],description=value['concept'])
                                 for key,value in stories.STYLES.items() if key != 'horor_lucu'],
                'topic_bank': fiction.catalogue(),
                'target_email': browser.TARGET_EMAIL,
                'target_seconds': storytelling.DEFAULT_PROFILE['target_seconds'], 'max_seconds': storytelling.MAX_REEL_SECONDS,
                'shot_seconds':storytelling.SHOT_SECONDS,
                'original_storytelling': dict(storytelling.DEFAULT_PROFILE,genres=list(storytelling.GENRES),shot_counts=list(storytelling.SHOT_COUNTS)),
                'manual_clip_max_seconds':55,'story_max_seconds':55,
                'shared_browser': api.social_browser_is_shared(),
                'session': status, 'niches': [{'key': key, **value} for key, value in strategy.NICHES.items()],
                'caption_style': 'Frasa putih stabil, dua baris; caption posting singkat dan kontekstual.',
                'login_note': 'Satu browser menyimpan sesi tiap platform. Facebook tetap memerlukan login awal '
                              'dan dapat meminta verifikasi ulang.',
                'publication_policy': 'Klip manual memerlukan preview; produksi asli otomatis memerlukan QC independen. '
                                      'Post yang belum terkonfirmasi ditahan.'}

    def monetization_snapshot():
        data = store()
        with data.lock:
            saved = data.data.get('monetization')
            snapshot = dict(saved) if saved else monetization.parse_pages({})
            if not saved:
                snapshot['checked_at'] = None
            snapshot['check_state'] = data.data.get('monetization_check', 'idle')
            snapshot['last_error'] = data.data.get('monetization_error')
            snapshot['confirmed_local_uploads'] = sum(bool(row.get('upload_confirmed'))
                for row in data.data['uploads'].values() if row.get('destination_id','main')=='main')
            snapshot['actions']=monetization.actions(snapshot)
        return snapshot

    def run_monetization_check():
        data = store()
        try:
            with api.social_upload_turn():
                with data.lock:
                    expected = (data.data.get('session') or {}).get('verified_profile_id', '')
                snapshot = monetization.collect(expected)
            with data.lock:
                data.data.update(monetization=snapshot, monetization_check='idle', monetization_error=None)
                data.save()
        except Exception:
            with data.lock:
                # Keep the previous dated evidence; failed transport is not a
                # revoked invitation, lost bonus, or new zero-dollar balance.
                data.data.update(monetization_check='failed', monetization_error=
                    'Pemeriksaan belum berhasil. Bukti terakhir dipertahankan; periksa sesi lalu coba lagi.')
                data.save()

    @app.get('/api/facebook/monetization')
    def get_monetization():
        return monetization_snapshot()

    @app.post('/api/facebook/monetization/check')
    def check_monetization():
        data = store()
        with data.lock:
            if data.data.get('monetization_check') == 'running':
                return monetization_snapshot()
            data.data.update(monetization_check='running', monetization_error=None)
            data.save()
        start_background(run_monetization_check)
        return monetization_snapshot()

    @app.post('/api/facebook/session/check')
    def check():
        return session_check()

    @app.post('/api/social/login')
    def login():
        # The launcher only ensures Chrome is ready; the explicit Facebook
        # session action below opens login when the account needs it.
        try:
            subprocess.run(api.build_youtube_cdp_refresh_command(), timeout=40,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except Exception:
            pass
        return session_check(open_login=True)

    @app.get('/api/facebook/jobs')
    def list_jobs():
        with api.jobs_lock:
            rows = [job for job in api.jobs.values() if job.request.target_platform == 'facebook']
        result = []
        for job in sorted(rows, key=lambda row: row.created_at, reverse=True)[:40]:
            enriched = api.enrich_job_for_display(job)
            clips=[]
            for clip in enriched.clips:
                payload=api.clip_sidecar_payload(clip)
                item=dict(clip_url=clip.url,caption=str((payload.get('facebook') or {}).get('caption') or ''))
                has_screenplay = payload.get('screenplay_file') == 'naskah-shot.txt'
                original = payload.get('original_demo') or {}
                has_sources = bool(original.get('documentary') or (original.get('adaptive') or {}).get('references'))
                if has_screenplay or has_sources:
                    media=api.output_path_from_url(clip.url)
                    if media:
                        for enabled, filename, field in ((has_screenplay,'naskah-shot.txt','screenplay_url'),
                                                         (has_sources,'source-plan.json','source_plan_url')):
                            artifact = media.with_name(filename)
                            if enabled and artifact.is_file() and artifact.resolve().parent == media.parent.resolve():
                                item[field] = api.clip_url(artifact)
                clips.append(item)
            result.append(dict(job=enriched,results=clips))
        return result

    @app.post('/api/facebook/jobs')
    def create(request: FacebookJobInput):
        if bool(request.url.strip()) == bool(request.source_file.strip()):
            raise HTTPException(400, 'Pilih satu video URL atau file yang sudah diunggah.')
        if len(request.rights_evidence.split()) < 6:
            raise HTTPException(400, 'Jelaskan bukti hak audio dan visual minimal enam kata.')
        if request.url:
            if not api.normalize_youtube_video_url(request.url):
                raise HTTPException(400, 'Gunakan URL YouTube yang valid atau unggah video sendiri.')
        return api.create_job(api.ClipJobRequest(
            target_platform='facebook', facebook_niche=request.niche,
            facebook_source_rights=request.rights, url=request.url.strip(), source_file=request.source_file,
            min_duration=25, max_duration=request.max_duration, top=request.top,
            confirm_source_rights=True, source_rights_evidence=request.rights_evidence,
            creator_perspective=request.creator_perspective, require_creative_commons=False,
            allow_reprocess_source=request.allow_reprocess_source,
            auto_upload_youtube=False, caption_font_size=11, caption_position='bottom',
        ))

    @app.post('/api/facebook/qc')
    def inspect(request: FacebookUploadInput):
        job, clip, _ = api.find_job_clip(request.job_id, request.clip_url)
        return qc(job, clip)

    @app.get('/api/facebook/uploads')
    def uploads():
        data = store()
        with data.lock:
            titles={r.get('job_id'):r.get('title') for r in data.data.get('autopilot_runs',{}).values()}
            return sorted([{**row,'title':row.get('title') or titles.get(row['job_id']) or row.get('clip_name'),
                            'can_retry':retry_block_reason(row) is None,
                            'retry_block_reason':retry_block_reason(row)}
                           for row in data.data['uploads'].values()],
                          key=lambda row: row['created_at'], reverse=True)

    @app.post('/api/facebook/uploads')
    def enqueue(request: FacebookUploadInput):
        return enqueue_media(request.job_id,request.clip_url,request.kind,request.destination_id)

    def enqueue_media(job_id,clip_url,kind='reel',destination_id=None):
        data = store()
        with data.lock:
            # Completed uploads remain idempotent after their local media is
            # deleted. Do not require QC/file access to return that identity.
            for row in data.data['uploads'].values():
                if (row['job_id'], row['clip_url']) == (job_id, clip_url):
                    if destination_id and row.get('destination_id','main')!=destination_id:
                        raise HTTPException(409,'Video ini sudah terikat pada tujuan lain; buat video baru yang berbeda.')
                    return dict(row)
            job, clip, _ = api.find_job_clip(job_id,clip_url)
            planned=data.data.get('autopilot_runs',{}).get(job.request.facebook_autopilot_key) or {}
            bound=planned.get('destination_id',destination_id or 'main')
            if destination_id and planned and destination_id!=bound:
                raise HTTPException(409,'Tujuan video sudah terikat sejak produksi; tidak dipindahkan.')
            try:target=destinations.row_destination(data.data,{**planned,'destination_id':bound},ready=bound!='main')
            except ValueError as exc:raise HTTPException(409,str(exc)) from exc
            audit = qc(job, clip)
            if kind=='story' and (audit.get('encoded_duration_seconds') or 0)>55:
                raise HTTPException(409,'Facebook Story menerima video hingga 55 detik. Pilih Reel untuk video ini.')
            if audit['issues']:
                raise HTTPException(409, '; '.join(audit['issues']))
            # Both exact source and hash are durable idempotency identities.
            for row in data.data['uploads'].values():
                if row['sha256'] == audit['sha256'] or (row['job_id'], row['clip_url']) == (job.id, clip.url):
                    if row.get('destination_id','main')!=target['id']:
                        raise HTTPException(409,'File yang sama sudah terikat ke akun/Page lain; upload lintas tujuan ditahan.')
                    return dict(row)
            status = data.data.get('session') or {}
            try:
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(status.get('checked_at', ''))).total_seconds()
                fresh = 0 <= age < 600
            except (ValueError, TypeError):
                fresh = False
            if not fresh or not status.get('account_verified') or not status.get('verified_profile_id'):
                raise HTTPException(409, 'Periksa sesi Facebook dan verifikasi email akun target terlebih dahulu.')
            identifier = uuid.uuid4().hex
            row = dict(id=identifier, job_id=job.id, clip_url=clip.url, clip_name=clip.name,
                       kind=kind, title=clip.title or job.source_title or clip.name,
                       autopilot_key=job.request.facebook_autopilot_key,
                       duration_seconds=audit.get('encoded_duration_seconds'),
                       sha256=audit['sha256'], caption=audit['caption'], status='queued',
                       target_email=browser.TARGET_EMAIL, profile_id=target['profile_id'],
                       owner_id=target['owner_id'],destination_id=target['id'],destination_label=target['label'],
                       submission_started=False, upload_confirmed=False, video_url=None,
                       attempts=1,
                       created_at=now(), updated_at=now(), message='Menunggu browser bersama.')
            data.data['uploads'][identifier] = row
            data.save()
        start_background(run_upload, identifier)
        return dict(row)

    @app.post('/api/facebook/uploads/{identifier}/retry')
    def retry(identifier: str):
        data = store()
        with data.lock:
            row = dict(data.data['uploads'].get(identifier) or {})
        if not row:
            raise HTTPException(404, 'Upload tidak ditemukan.')
        reason = retry_block_reason(row)
        if reason:
            raise HTTPException(409, reason)
        job, clip, _ = api.find_job_clip(row['job_id'], row['clip_url'])
        audit = qc(job, clip)
        if audit['issues'] or audit.get('sha256') != row['sha256']:
            raise HTTPException(409, '; '.join(audit['issues']) or 'Identitas file berubah.')
        status = session_check()
        if not status.get('account_verified') or status.get('profile_id') != row.get('owner_id',row['profile_id']):
            raise HTTPException(409, 'Akun target belum terverifikasi.')
        with data.lock:
            current = data.data['uploads'][identifier]
            if retry_block_reason(current):
                raise HTTPException(409, 'Status upload berubah; periksa antrean.')
            data.update(identifier, status='queued', attempts=current.get('attempts', 1) + 1,
                        finished_at=None, message='Mengulang file yang sama; belum pernah menekan Post.')
        start_background(run_upload, identifier)
        return dict(data.data['uploads'][identifier])

    @app.post('/api/facebook/uploads/{identifier}/verify-remote')
    def reconcile(identifier: str, request: FacebookVerifyInput):
        data = store()
        with data.lock:
            row = dict(data.data['uploads'].get(identifier) or {})
        if not row:
            raise HTTPException(404, 'Upload tidak ditemukan.')
        url = browser.story_url(request.video_url,row['profile_id']) if row.get('kind')=='story' else browser.reel_url(request.video_url)
        if not url:
            raise HTTPException(400, 'Gunakan permalink https://www.facebook.com/reel/ID/.')
        if row.get('kind')=='story':
            allowed={value for value in [row.get('remote_story_url'), *(row.get('candidate_video_urls') or [])] if value}
            # A submitted Story without a captured remote ID can still be
            # reconciled from a permalink under the same profile. The live
            # identity check below remains mandatory; no ID is invented.
            if allowed and url not in allowed:
                raise HTTPException(409, 'Story harus cocok dengan ID respons publikasi yang tersimpan.')
        with data.lock:
            target=None
            if row.get('destination_id','main')!='main':
                try:target=destinations.row_destination(data.data,row,ready=True)
                except ValueError as exc:raise HTTPException(409,str(exc)) from exc
            owner=dict(data.data.get('session') or {})
        with api.social_upload_turn(), (facebook_identity.using(target,owner)
                if target else browser.connection()) as context:
            status = facebook_identity.identity(context,target) if target else browser.session(context, expected_profile=row['profile_id'])
            verify = browser.verify_story if row.get('kind')=='story' else browser.verify_remote
            verified = status.get('account_verified') and verify(context, url, row['caption'], row['profile_id'])
        if not verified:
            raise HTTPException(409, 'Akun dan identitas posting remote belum cocok.')
        data.update(identifier, status='completed', upload_confirmed=True, video_url=url,
                    message='Identitas Reel berhasil direkonsiliasi.', finished_at=now())
        cleanup_local()
        return dict(data.data['uploads'][identifier])

    runner = facebook_runner.Runner(api,store,session_check,enqueue_media,retry,
        lambda identifier,url:reconcile(identifier,FacebookVerifyInput(video_url=url)),
        cleanup=cleanup_local,refresh_monetization=run_monetization_check,
        discard=discard_upload)

    def office_snapshot():
        data=store()
        with data.lock:
            enabled=facebook_autopilot.config(data.data.get('autopilot'))['enabled']
            activity_work=[]
            for key,row in data.data.get('uploads',{}).items():
                if row.get('status') in {'queued','running'} and not row.get('upload_confirmed'):
                    activity_work.append(dict(id='facebook-upload:'+key,kind='upload',state=row['status'],
                        title=row.get('title') or 'Facebook '+key[:8],job_id=row.get('job_id'),upload_id=key,
                        stage='Mengirim ke Facebook' if row['status']=='running' else 'Antrean Facebook'))
            upload_jobs={row.get('job_id') for row in activity_work}
            for key,row in data.data.get('autopilot_runs',{}).items():
                if row.get('job_id') in upload_jobs or row.get('status') not in {'reserved','rendering','qc','ready','queued','running','qc_wait'}:
                    continue
                pending=row['status'] in {'reserved','ready','queued'}
                activity_work.append(dict(id='facebook-run:'+key,kind='production',
                    state='queued' if pending else 'blocked',title=row.get('topic') or 'Produksi Facebook '+key[:8],
                    job_id=row.get('job_id'),stage='Menunggu QC' if row['status']=='qc_wait' else
                    'Menunggu produksi' if pending else 'Menunggu status pekerjaan'))
            active={str(row.get('job_id') or key) for key,row in data.data.get('autopilot_runs',{}).items()
                    if row.get('status') in {'reserved','rendering','qc','ready','queued','running'}}
            active.update(str(row.get('job_id') or key) for key,row in data.data.get('uploads',{}).items()
                          if row.get('status') in {'queued','running'})
            detail=data.data.get('autopilot_message') or 'Menunggu jadwal atau hasil pemeriksaan Facebook.'
            qc_wait=[row for row in data.data.get('autopilot_runs',{}).values() if row.get('status')=='qc_wait']
            failed_uploads=[row for row in data.data.get('uploads',{}).values()
                            if row.get('status') in {'failed','needs_review'} and not row.get('upload_confirmed')
                            and row.get('recovery_status')!='skipped']
            skipped_uploads=sum(row.get('recovery_status')=='skipped' for row in data.data.get('uploads',{}).values())
            unknown_posts=sum(bool(row.get('status')=='needs_review' or row.get('submission_started')
                or row.get('video_url') or row.get('remote_story_url')) for row in failed_uploads)
            if qc_wait and not active:
                latest=max(qc_wait,key=lambda row:str(row.get('updated_at') or row.get('created_at') or ''))
                detail=f"Menunggu QC independen untuk {len(qc_wait)} video. " + str(latest.get('message') or 'Bukti pemeriksaan belum lengkap.')
        detail=redact_diagnostic(originals.qc.safe_error_detail(RuntimeError(str(detail))))[:400]
        running=bool(runner.thread and runner.thread.is_alive())
        return dict(enabled=enabled,worker_running=running,active_count=len(active),
            activity_available=True,activity_work=activity_work,
            qc_wait_count=len(qc_wait), failed_upload_count=len(failed_uploads), unknown_post_count=unknown_posts,
            skipped_upload_count=skipped_uploads, autonomous_recovery_version=1,
            state='disabled' if not enabled else 'degraded' if not running else 'working' if active else 'waiting',
            detail=detail if enabled else 'Otomasi Facebook dijeda oleh pengaturan operator.')

    def ensure_office_worker():
        data=store()
        with data.lock:
            enabled=facebook_autopilot.config(data.data.get('autopilot'))['enabled']
        if not enabled or runner.stop.is_set():
            return False
        return runner.start()

    api.facebook_office_snapshot=office_snapshot
    api.ensure_facebook_office_worker=ensure_office_worker
    def request_facebook_recovery():
        if not runner.enabled():return False
        runner.start()
        runner.wakeup.set()
        return True
    api.request_facebook_recovery=request_facebook_recovery

    @app.post('/api/facebook/storage/cleanup')
    def cleanup_storage():
        return cleanup_local()

    @app.get('/api/facebook/autopilot')
    def autopilot_status():
        return runner.state()

    @app.get('/api/facebook/workspace')
    def workspace(include_config: bool = False):
        """One read-only refresh for the creation/upload screen.

        Keep permanent upload evidence on disk. Static catalogues and Studio
        earnings are unnecessary in the frequently refreshed work queue.
        """
        automatic=runner.state(include_catalogue=False)
        for key in ('series_catalog','topic_bank','story_styles','production_engine','activity','bonus_priority'):
            automatic.pop(key,None)
        result=dict(productions=list_jobs(),uploads=uploads(),autopilot=automatic)
        if include_config:
            result['config']=workspace_config()
        else:
            with store().lock:result['session']=dict(store().data.get('session') or {})
        return result

    @app.get('/api/facebook/trends')
    def trends_status():
        path=api.JOBS_PATH.parent/'facebook_trends.json'
        try:return json.loads(path.read_text())
        except FileNotFoundError:return dict(version=facebook_trends.VERSION,state='awaiting_discovery')

    @app.get('/api/facebook/destinations')
    def destination_status():
        data=store()
        with data.lock:return destinations.status(data.data)

    @app.post('/api/facebook/trends/refresh')
    def refresh_trends():
        return facebook_trends.refresh(api.JOBS_PATH.parent/'facebook_trends.json',force=True)

    @app.post('/api/facebook/destinations')
    def register_destination(request:FacebookDestinationInput):
        if request.id=='main':raise HTTPException(409,'Identitas profil utama tidak diganti melalui Page.')
        try:url=destinations.canonical_profile_url(request.profile_url)
        except ValueError as exc:raise HTTPException(422,str(exc)) from exc
        data=store()
        with data.lock:
            owner=(data.data.get('session') or {}).get('verified_profile_id')
            if not owner:raise HTTPException(409,'Verifikasi akun pemilik dahulu.')
            old=(data.data.get('destinations') or {}).get(request.id)
            if old:
                if old['profile_url']!=url or old['label']!=request.label:
                    raise HTTPException(409,'Tujuan sudah terikat; gunakan ID tujuan baru untuk Page lain.')
                if (data.data.get('destination_rotation') or {}).get('enabled'):
                    others=[row for key,row in destinations.targets(data.data).items() if key!=request.id and row.get('enabled')]
                    if any(set(row['theme_keys']).intersection(request.theme_keys) for row in others):
                        raise HTTPException(409,'Tema tiap tujuan harus berbeda.')
                old.update(niche=request.niche,theme_keys=request.theme_keys);data.save()
                return destinations.status(data.data)
            data.data.setdefault('destinations',{})[request.id]=dict(id=request.id,label=request.label,
                kind='page',profile_url=url,owner_id=owner,niche=request.niche,
                theme_keys=request.theme_keys,verified=False,enabled=False,profile_id=None)
            data.save()
        return destination_status()

    @app.post('/api/facebook/destinations/{identifier}/verify')
    def verify_destination(identifier:str):
        data=store()
        with data.lock:
            try:target=destinations.destination(data.data,identifier)
            except ValueError as exc:raise HTTPException(404,str(exc)) from exc
            if target['kind']!='page':raise HTTPException(409,'Gunakan pemeriksaan sesi untuk profil utama.')
            owner=dict(data.data.get('session') or {})
            owner['profile_id']=owner.get('verified_profile_id') or owner.get('profile_id')
        try:
            with api.social_upload_turn(),browser.connection() as context:
                verified=facebook_identity.bind_page(context,target,owner)
        except Exception as exc:raise HTTPException(409,str(exc)) from exc
        with data.lock:
            current=data.data['destinations'][identifier]
            if current['profile_url']!=target['profile_url']:raise HTTPException(409,'Tujuan berubah saat verifikasi.')
            current.update(verified,enabled=True)
            data.data['session']['profile_name']=verified['owner_switch_label']
            data.save()
        return destination_status()

    @app.post('/api/facebook/destinations/rotation')
    def destination_rotation(request:FacebookRotationInput):
        data=store()
        with data.lock:
            ready=[row for row in destinations.targets(data.data).values() if row.get('enabled') and row.get('verified')]
            if request.enabled:
                if len(ready)<2:raise HTTPException(409,'Dua tujuan harus terverifikasi sebelum rotasi aktif.')
                if not facebook_autopilot.config(data.data.get('autopilot'))['trends_enabled']:
                    raise HTTPException(409,'Aktifkan pencarian tren untuk rotasi dengan niche berbeda.')
                seen=set()
                for row in ready:
                    if seen.intersection(row['theme_keys']):raise HTTPException(409,'Tema tiap tujuan harus berbeda.')
                    seen.update(row['theme_keys'])
            rotation=data.data.setdefault('destination_rotation',{})
            rotation.update(enabled=request.enabled)
            rotation.setdefault('last_reserved_id','main')
            data.save()
        return destination_status()

    @app.post('/api/facebook/destinations/{identifier}/monetization/check')
    def destination_monetization(identifier:str):
        data=store()
        with data.lock:
            try:target=destinations.destination(data.data,identifier,ready=True)
            except ValueError as exc:raise HTTPException(409,str(exc)) from exc
            owner=dict(data.data.get('session') or {})
        if target['kind']!='page':raise HTTPException(409,'Gunakan pemeriksaan monetisasi profil utama.')
        try:
            with api.social_upload_turn(),facebook_identity.using(target,owner):
                snapshot=monetization.collect(target['profile_id'],destination=target)
        except Exception as exc:raise HTTPException(409,str(exc)) from exc
        with data.lock:
            snapshot['confirmed_local_uploads']=sum(bool(row.get('upload_confirmed')) for row in data.data['uploads'].values()
                if row.get('destination_id','main')==identifier)
            data.data['destinations'][identifier]['monetization']=snapshot;data.save()
        return snapshot

    @app.post('/api/facebook/originals')
    def original(request: FacebookOriginalInput):
        try:
            row=runner.request_original(request.request_id,request.topic,request.series,
                request.custom_topic,request.style,
                **{key:value for key,value in dict(destination_id=request.destination_id,shot_count=request.shot_count,
                                                   format=request.format,references=request.references).items()
                   if value is not None})
        except ValueError as exc:raise HTTPException(409,str(exc)) from exc
        start_background(runner.process_requested,row['key'])
        return row

    @app.post('/api/facebook/autopilot')
    def autopilot_settings(request: FacebookAutopilotInput):
        data=store()
        with data.lock:
            settings={**facebook_autopilot.config(data.data.get('autopilot')),'enabled':request.enabled}
            if request.series is not None:settings['series']=request.series
            if request.trends_enabled is not None:settings['trends_enabled']=request.trends_enabled
            if request.render_style is not None:settings['render_style']=request.render_style
            if request.long_story_enabled is not None:settings['long_story_enabled']=request.long_story_enabled
            if request.extra_story_enabled is not None:settings['extra_story_enabled']=request.extra_story_enabled
            if request.extra_story_time is not None:settings['extra_story_time']=request.extra_story_time
            try:settings=facebook_autopilot.config(settings)
            except ValueError as exc:raise HTTPException(422,str(exc)) from exc
            if (data.data.get('destination_rotation') or {}).get('enabled') and not settings['trends_enabled']:
                raise HTTPException(409,'Rotasi dengan niche berbeda memerlukan pencarian tren aktif.')
            data.data['autopilot']=settings
            data.save()
        return runner.state()

    @app.get('/api/facebook/activity')
    def weekly_activity():
        data=store()
        with data.lock:return data.data.get('activity') or activity.parse('')

    @app.post('/api/facebook/activity/check')
    def check_activity():
        # The worker owns periodic refresh; this endpoint starts a read only.
        start_background(runner.refresh_activity)
        return weekly_activity()

    @app.on_event('shutdown')
    def stop_autopilot():
        runner.stop.set()

    @app.on_event('startup')
    def resume():
        data = store()
        pending = []
        with data.lock:
            if data.data.get('monetization_check') == 'running':
                data.data.update(monetization_check='failed', monetization_error=
                    'Pemeriksaan terhenti saat restart. Jalankan pemeriksaan lagi; bukti sebelumnya tetap tersimpan.')
            for identifier, row in data.data['uploads'].items():
                if row['status'] == 'running' or (row['status'] == 'queued' and row.get('submission_started')):
                    row.update(status='needs_review', message='Runtime direstart; periksa remote sebelum tindakan berikutnya.')
                elif row['status'] == 'queued':
                    pending.append(identifier)
            data.save()
        for identifier in pending:
            start_background(run_upload, identifier)
        start_background(session_check)
        runner.start()

    # Expose only the durable cooldown to the existing two upload lanes.
    def cooldown(current):
        data = store()
        with data.lock:
            rows = list(data.data['uploads'].values())
        remaining = 0.0
        for row in rows:
            if row.get('finished_at'):
                finished = datetime.fromisoformat(row['finished_at'])
                remaining = max(remaining, (finished - current).total_seconds() + 45)
        return max(0.0, min(600, remaining))
    api.facebook_upload_cooldown = cooldown
    def protected(job_id, clip_urls=None):
        data = store()
        with data.lock:
            return any(row['job_id'] == job_id and row['status'] in {'queued', 'running', 'needs_review'}
                       and (clip_urls is None or row['clip_url'] in clip_urls)
                       for row in data.data['uploads'].values()) or any(
                           row.get('job_id')==job_id and row.get('status') in facebook_autopilot.ACTIVE
                           for row in data.data.get('autopilot_runs',{}).values())
    api.facebook_upload_protected = protected
    def output_urls():
        data=store()
        with data.lock:
            return [row['clip_url'] for row in data.data['uploads'].values()
                    if row.get('clip_url') and (row.get('local_cleanup') or {}).get('state') not in ('deleted','missing')]
    api.facebook_output_urls=output_urls
