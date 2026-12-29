"""One persisted Facebook production lane, owned by normal backend startup."""
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import threading
import uuid

import facebook_activity as activity
import facebook_autopilot as policy
import facebook_originals as originals
import facebook_creative as creative
import facebook_documentary as documentary
import facebook_adaptive as adaptive
import facebook_stories as stories
import facebook_browser as browser
import facebook_monetization as monetization
import facebook_recovery as recovery
import facebook_production as production
import facebook_story_catalogue as fiction
import facebook_storytelling as storytelling
import facebook_trends
import facebook_destinations as destinations


def now():return datetime.now(timezone.utc).isoformat()


def age(value):
    try:return (datetime.now(timezone.utc)-datetime.fromisoformat(value)).total_seconds()
    except (ValueError,TypeError):return float('inf')


class Runner:
    def __init__(self,api,store,session_check,enqueue,retry,reconcile=None,cleanup=None,refresh_monetization=None):
        self.api,self.store,self.session_check=api,store,session_check
        self.enqueue,self.retry=enqueue,retry
        self.reconcile=reconcile
        self.cleanup=cleanup
        self.refresh_monetization=refresh_monetization
        self.stop=threading.Event();self.lock=threading.Lock();self.activity_lock=threading.Lock();self.thread=None
        self.start_lock=threading.Lock()
        self.wakeup=threading.Event()

    def state(self,include_catalogue=True):
        data=self.store()
        with data.lock:
            result=policy.snapshot(data.data.get('autopilot'),data.data.get('autopilot_runs',{}),
                list(data.data['uploads'].values()),data.data.get('activity'),monetization=data.data.get('monetization'))
            result.update(scheduler_running=bool(self.thread and self.thread.is_alive()),
                destinations=destinations.status(data.data),
                heartbeat=data.data.get('autopilot_heartbeat'),message=data.data.get('autopilot_message'),
                activity_error=data.data.get('activity_error'))
            if include_catalogue:
                result.update(production_engine=production.capabilities(),
                    series_catalog=originals.series_catalogue(),topic_bank=fiction.catalogue(),
                    story_styles=[dict(key=key,label=value['label'],description=value['concept'])
                                  for key,value in stories.STYLES.items() if key != 'horor_lucu'])
            return result

    def update(self,key,**values):
        data=self.store()
        with data.lock:
            data.data['autopilot_runs'][key].update(**values,updated_at=now())
            data.data['autopilot_heartbeat']=now()
            data.save()

    def note(self,message):
        data=self.store()
        with data.lock:
            changed=data.data.get('autopilot_message')!=message
            data.data.update(autopilot_message=message,autopilot_heartbeat=now())
            if changed:data.save()

    def enabled(self):
        data=self.store()
        with data.lock:return policy.config(data.data.get('autopilot'))['enabled'] and not self.stop.is_set()

    def has_production_capacity(self):
        with self.api.jobs_lock:
            active = sum(job.status in {'queued', 'running'} and job.request.target_platform == 'facebook'
                         for job in self.api.jobs.values())
        return active < self.api.MAX_CONCURRENT_FACEBOOK_JOBS

    def request_original(self,request_id,topic=None,series=None,custom_topic=None,style=None,
                         destination_id=None,shot_count=None,format=None,references=()):
        """Reserve one new source; repeated HTTP requests keep the same identity."""
        key='requested:'+request_id
        data=self.store()
        intent=dict(topic=topic,series=series,custom_topic=custom_topic,style=style)
        if destination_id is not None:intent['destination_id']=destination_id
        if shot_count not in (None,*storytelling.SHOT_COUNTS):raise ValueError('Pilih enam atau tujuh shot.')
        if shot_count is not None:intent['shot_count']=shot_count
        if format is not None:
            if format not in (documentary.FORMAT,adaptive.FORMAT) or style is not None or shot_count is not None:
                raise ValueError('Jenis video ini memakai storyboard dan durasi yang mengikuti isi naskah.')
            intent['format'] = format
            custom_topic = (adaptive.idea_text(custom_topic) if format == adaptive.FORMAT
                            else documentary.topic_text(custom_topic))
        if references:
            if format != adaptive.FORMAT:
                raise ValueError('Pilih Otomatis dari ide untuk memakai referensi video.')
            references = adaptive.reference_urls(references)
            intent['references'] = references
        fingerprint=hashlib.sha256(json.dumps(intent,sort_keys=True).encode()).hexdigest()
        def existing():
            row=data.data.setdefault('autopilot_runs',{}).get(key)
            if row and row.get('request_fingerprint',fingerprint)!=fingerprint:
                raise ValueError('Identitas permintaan sudah digunakan untuk video lain.')
            return dict(row) if row else None
        with data.lock:
            if found:=existing():return found
        if not self.lock.acquire(blocking=False):
            with data.lock:
                if found:=existing():return found
            raise ValueError('Worker Facebook sedang bekerja; tunggu proses yang aktif.')
        try:
            with data.lock:
                rows=data.data.setdefault('autopilot_runs',{})
                if found:=existing():return found
                if not self.enabled():raise ValueError('Aktifkan otomasi Facebook terlebih dahulu.')
                target=destinations.choose(data.data,destination_id)
                if any(r.get('status') in policy.ACTIVE for r in rows.values()):
                    raise ValueError('Masih ada produksi atau unggahan yang harus diselesaikan.')
                if not self.has_production_capacity():
                    raise ValueError('Menunggu kapasitas produksi Facebook Studio.')
                snapshot=destinations.account_snapshot(data.data,target['id'])
                if any((snapshot.get(k) or {}).get('state')=='restricted' for k in ('program','policy')):
                    raise ValueError('Pembatasan Facebook masih aktif; publikasi ditahan.')
                if any(age(u.get('created_at'))<3*3600 for u in data.data['uploads'].values()):
                    raise ValueError('Jeda tiga jam antarunggahan Facebook belum selesai.')
                recent_rows=sorted(rows.values(),key=lambda r:r.get('created_at',''))[-7:]
                if custom_topic is not None:
                    if format is None:
                        custom_topic=stories.normalize_topic(custom_topic)
                    series=stories.SERIES_KEY
                if series is None:
                    saved_policy=data.data.get('autopilot') or {}
                    configured=policy.config(saved_policy)['series']
                    # A request naming a legacy fixture topic keeps its own bank
                    # only when the operator never chose a series explicitly.
                    # An explicit series still rejects cross-series topics.
                    series=configured
                    if (topic is not None and configured == stories.SERIES_KEY
                            and topic not in originals.topic_keys(configured)
                            and topic in originals.topic_keys('digital')):
                        series='digital'
                available=originals.topic_keys(series)
                seed=key
                picked=None
                if format == adaptive.FORMAT:
                    plan = adaptive.draft(seed, custom_topic, references)
                    topic = plan['topic']
                elif format == documentary.FORMAT:
                    plan = documentary.draft(seed, custom_topic)
                    topic = plan['topic']
                elif series==stories.SERIES_KEY:
                    if custom_topic is None:
                        if topic is not None and topic not in available:
                            raise ValueError('Topik tidak tersedia pada bank otomatis.')
                        if topic is None:
                            picked=self.pick_story(seed, list(rows.values()),target=target)
                            custom_topic=picked['text'];style=style or picked['style']
                        else:
                            custom_topic=topic
                            style=style or next((r['style'] for r in stories.DEFAULT_TOPICS
                                                 if r['text']==custom_topic),None)
                    plan=stories.plan(seed,'reel',custom_topic,style=style)
                    plan['editorial']=picked['editorial'] if picked else fiction.for_topic(custom_topic,list(rows.values()))
                    plan.update(self.story_settings('reel',plan['editorial'],shot_count=shot_count or 6))
                    if shot_count is not None and not plan.get('storytelling'):
                        raise ValueError('Pilihan jumlah shot tersedia untuk Reel cerita ilustrasi.')
                    if not production.automatic_candidate(plan['custom_topic']):
                        raise ValueError('Topik memerlukan bukti sumber atau engine aksi lain.')
                    topic='story'
                else:
                    if shot_count is not None:raise ValueError('Pilihan jumlah shot tersedia untuk Reel cerita ilustrasi.')
                    if topic is not None and topic not in available:
                        raise ValueError('Topik animasi tidak tersedia.')
                    if topic is None:
                        recent={r.get('topic') for r in recent_rows}
                        topic=creative.choose_topic(seed,available,recent)
                    plan=originals.plan(seed,'reel',topic=topic,series=series)
                current=policy.local_now();start,end=policy.week(current)
                row=dict(key=key,kind='reel',due_at=current.isoformat(),day=current.date().isoformat(),
                    week_start=start,week_end=end,due=True,content_seed=seed,title=plan['title'],topic=topic,series=series,
                     production_version=production.CURRENT_VERSION if format else
                         plan.get('production_version') if plan.get('story') else None,
                    custom_topic=plan.get('custom_topic'),style=(plan.get('story') or {}).get('style'),
                    editorial=plan.get('editorial'),
                    storytelling=plan.get('storytelling'),
                    status='reserved',job_id=uuid.uuid4().hex,created_at=now(),updated_at=now(),
                    progress_percent=0,message='Reel cerita topik baru dicatat; menunggu worker Facebook.'
                    if plan.get('story') else 'Reel animasi baru dicatat; menunggu worker Facebook.')
                row['request_fingerprint']=fingerprint
                if format:
                    row.update(format=format, message='Pertanyaan informatif dicatat; menunggu pencarian sumber.')
                if format == adaptive.FORMAT:
                    row.update(references=list(references),message='Ide dicatat; menunggu penulisan naskah utuh.')
                destinations.reserve(data.data,row,target)
                rows[key]=row;data.save()
                return dict(row)
        finally:self.lock.release()

    def process_requested(self,key):
        # The Facebook scheduler and this action share a lock so an operator
        # request can never start a second render or Post.
        with self.lock:
            data=self.store()
            with data.lock:row=dict(data.data.get('autopilot_runs',{}).get(key) or {})
            if row.get('status')=='reserved' and not row.get('attempts'):
                try:self.process(key)
                finally:self.wakeup.set()

    def consume_requested(self):
        """Normal startup consumes durable operator requests exactly once."""
        if not self.enabled():return
        folder=self.api.JOBS_PATH.parent/'facebook_requests'
        for path in sorted(folder.glob('*.json')):
            # Ignore unrelated files. The filename is the idempotency key,
            # never an arbitrary path to media or an upload destination.
            try:
                if len(path.stem)!=32 or uuid.UUID(path.stem).hex!=path.stem:continue
                request=json.loads(path.read_text())
                row=self.request_original(path.stem,request.get('topic'),request.get('series'),
                    request.get('custom_topic'),request.get('style'),
                    **{field:request[field] for field in ('format','references') if request.get(field)})
            except ValueError as exc:
                self.note(str(exc));return
            # Reservation is already durable. If interrupted here, tick()
            # resumes the same row instead of creating another source/Post.
            path.unlink(missing_ok=True)
            self.process_requested(row['key'])
            return

    def studio_refresh_hours(self):
        try:return min(24,max(1,float(os.environ.get('FACEBOOK_STUDIO_REFRESH_HOURS','6'))))
        except ValueError:return 6

    def studio_refresh(self):
        """Refresh Studio evidence only while idle; durable attempts bound browser IO.

        The bonus priority and the weekly task card both come from Facebook's
        Professional Dashboard. Stale evidence must not silently stay in use,
        but neither may an idle scheduler open tabs on every loop iteration.
        """
        if not self.enabled():return
        data=self.store()
        with data.lock:
            session=data.data.get('session') or {}
            if not session.get('account_verified'):return
            if any(row.get('status') in {'queued','running'} for row in data.data['uploads'].values()):return
            if any(row.get('status') in policy.ACTIVE for row in data.data.get('autopilot_runs',{}).values()):return
            interval=self.studio_refresh_hours()*3600
            current=datetime.now(timezone.utc)
            def due(key):
                try:return (current-datetime.fromisoformat(data.data[key])).total_seconds()>=interval
                except (KeyError,TypeError,ValueError):return True
            activity_due=due('activity_attempt_at')
            monetization_due=bool(self.refresh_monetization) and data.data.get('monetization_check')!='running' and due('monetization_attempt_at')
            # Persist before browser IO so a crash cannot cause a tight retry loop.
            if activity_due:data.data['activity_attempt_at']=now()
            if monetization_due:data.data['monetization_attempt_at']=now()
            if activity_due or monetization_due:data.save()
        if activity_due:self.refresh_activity()
        if monetization_due:
            try:self.refresh_monetization()
            except Exception:pass

    def refresh_activity(self):
        data=self.store()
        if not self.activity_lock.acquire(blocking=False):return
        try:
            with data.lock:
                profile=(data.data.get('session') or {}).get('verified_profile_id','')
                data.data['activity_attempt_at']=now();data.save()
            with self.api.social_upload_turn():result=activity.collect(profile)
            with data.lock:data.data.update(activity=result,activity_error=None);data.save()
            return result
        except Exception as exc:
            with data.lock:data.data['activity_error']=originals.qc.safe_error_detail(exc);data.save()
        finally:self.activity_lock.release()

    def synchronize(self):
        data=self.store()
        with data.lock:
            changed='autopilot_runs' not in data.data
            for key,row in data.data.setdefault('autopilot_runs',{}).items():
                upload=data.data['uploads'].get(row.get('upload_id'))
                if not upload:continue
                locally_closed=(upload.get('recovery_status')=='skipped' and upload.get('kind')=='story'
                    and upload.get('status')=='needs_review' and not upload.get('video_url')
                    and not upload.get('remote_story_url') and not upload.get('candidate_video_urls'))
                if locally_closed:
                    # Local terminal disposition; never re-open an unprovable post.
                    if row.get('status')!='dropped':
                        row.update(status='dropped',updated_at=now(),
                            message='Story tanpa bukti identitas remote ditutup; tidak ada pengiriman ulang.')
                        changed=True
                    continue
                values=dict(status=upload['status'],message=upload.get('message'),
                    upload_confirmed=upload.get('upload_confirmed') is True,video_url=upload.get('video_url'))
                if any(row.get(key)!=value for key,value in values.items()):row.update(values);changed=True
            if changed:data.save()

    def pick_story(self, seed, history, *, target=None):
        data=self.store()
        with data.lock:settings=policy.config(data.data.get('autopilot'))
        if settings['trends_enabled']:
            snapshot=facebook_trends.refresh(self.api.JOBS_PATH.parent/'facebook_trends.json')
            return facebook_trends.choose(seed,sorted(history,key=lambda r:r.get('created_at','')),
                snapshot,originals.director_config(),render_style=settings['render_style'],
                allowed_themes=target['theme_keys'] if target and (target['id']!='main' or
                    (data.data.get('destination_rotation') or {}).get('enabled')) else None)
        try:return fiction.choose(seed, history)
        except ValueError:return fiction.choose(seed, history, originals.director_config())

    def story_settings(self, kind, editorial, *, shot_count=6):
        data=self.store()
        with data.lock:settings=policy.config(data.data.get('autopilot'))
        animated=settings['render_style']=='animated_2d'
        # long_story_enabled was the opt-in to two-minute Reels. The minute
        # profile is the default for new illustrated fiction Reels.
        return dict(production_version=production.VERSION if animated else production.CURRENT_VERSION,
            storytelling=None if animated else storytelling.profile(kind,editorial,shot_count))

    def retire_unwanted(self):
        """Withdraw only unsubmitted plans; all remote identities remain intact."""
        data=self.store();cancelled=[]
        with data.lock:
            for key,row in data.data.setdefault('autopilot_runs',{}).items():
                if not fiction.retired(row) or row.get('editorial_retired') or row.get('status')=='completed':continue
                upload=data.data['uploads'].get(row.get('upload_id'))
                if (row.get('submission_started') or row.get('submission_accepted') or row.get('upload_confirmed')
                        or row.get('video_url') or row.get('remote_story_url') or row.get('candidate_video_urls')
                        or (row.get('upload_id') and not upload)):continue
                if upload:
                    if (upload.get('submission_started') is not False or upload.get('status')=='running'
                            or upload.get('upload_confirmed') or upload.get('video_url')
                            or upload.get('remote_story_url') or upload.get('candidate_video_urls')):continue
                    upload.update(status='cancelled',recovery_status='skipped',finished_at=now(),
                        message='Tema Pak RT dinonaktifkan operator sebelum Post; jangan dikirim ulang.')
                row.update(status='cancelled',editorial_retired=True,updated_at=now(),
                    message='Rencana Pak RT/ronda dihentikan; jadwal berikutnya memilih cerita baru.')
                cancelled.append(row.get('job_id'))
            if cancelled:data.save()
        for job_id in cancelled:
            if job_id:
                self.api.cancelled_job_ids.add(job_id)
                with self.api.jobs_lock:exists=job_id in self.api.jobs
                if exists:self.api.set_job(job_id,status='cancelled',finished_at=now(),
                    error='Rencana cerita lama dihentikan sesuai arahan operator.')
        return len(cancelled)

    def process(self,key):
        api=self.api;data=self.store()
        with data.lock:row=dict(data.data['autopilot_runs'][key])
        if fiction.retired(row):
            self.retire_unwanted()
            return
        if row['status'] == 'ready':
            self.dispatch_ready(row)
            return
        job_id=row['job_id'];folder=api.OUTPUTS_DIR/'facebook_autopilot'/job_id
        clip_url=f'/outputs/facebook_autopilot/{job_id}/facebook_original.mp4'
        media=folder/'facebook_original.mp4'
        self.update(key,attempts=row.get('attempts',0)+1)
        def progress(percent,stage,message):
            if job_id in api.cancelled_job_ids or not self.enabled():
                raise InterruptedError('Produksi Facebook dijeda atau dihentikan.')
            api.set_job(job_id,status='running',progress_percent=percent,progress_stage=stage,progress_detail=message)
            self.update(key,status='rendering',progress_percent=percent,message=message)
        try:
            with data.lock:destinations.row_destination(data.data,row)
            with api.jobs_lock:
                job=api.jobs.get(job_id)
                if not job:
                    request=api.ClipJobRequest(target_platform='facebook',facebook_niche='digital_simple',
                        facebook_autopilot_key=key,facebook_source_rights='owned',
                        confirm_source_rights=True,source_rights_evidence=
                        'Naskah dan animasi demonstrasi diproduksi asli di ClipForge; narasi neural memakai layanan proyek, tanpa footage atau musik pihak lain.',
                        max_duration=(row.get('storytelling') or {}).get('max_seconds',55),auto_upload_youtube=False)
                    api.jobs[job_id]=api.ClipJob(id=job_id,status='queued',request=request,
                        created_at=row['created_at'],updated_at=now(),source_title=row['title'],source_uploader='Produksi asli RYUUNDY')
                    api.save_jobs_unlocked()
            valid_existing=False
            if media.is_file() and media.with_suffix('.json').is_file():
                try:
                    meta=json.loads(media.with_suffix('.json').read_text())
                    valid_existing=meta.get('media_sha256')==originals.qc.sha256(media)
                    if row.get('production_version'):
                        source=folder/'source-plan.json'
                        valid_existing=valid_existing and source.is_file() and meta.get('render_source_sha256')==originals.qc.sha256(source)
                        if row.get('repaired_scene_ids'):
                            rendered_plan=meta.get('original_demo') or {}
                            valid_existing=(valid_existing and rendered_plan.get('repair_attempted') is True
                                and rendered_plan.get('repaired_scene_ids')==row['repaired_scene_ids'])
                except (OSError,ValueError):pass
            if not valid_existing:
                if row.get('production_version')==production.VERSION:
                    originals.motlab.require_motlab_runtime()
                elif row.get('production_version')==production.CURRENT_VERSION:
                    originals.film.require_provider()
                source_plan=row.get('authored_plan')
                if not source_plan:
                    with data.lock:
                        history=list(data.data['autopilot_runs'].values())
                    previous=[r['script_sha256'] for r in history if r.get('script_sha256')]
                    format = row.get('format')
                    if format == adaptive.FORMAT:
                        draft = adaptive.draft(row['content_seed'],row.get('custom_topic'),row.get('references',()))
                    elif format == documentary.FORMAT:
                        draft = documentary.draft(row['content_seed'],row.get('custom_topic'))
                    else:
                        draft = originals.plan(row['content_seed'],row['kind'],
                            topic=row.get('topic'),series=row.get('series','digital'),
                            custom_topic=row.get('custom_topic'),style=row.get('style'))
                    if row.get('editorial'):draft['editorial']=row['editorial']
                    if row.get('storytelling'):draft['storytelling']=row['storytelling']
                    source_plan=originals.author(draft,
                        previous,**({'production_version':row['production_version']} if row.get('production_version') else {}),
                         **(dict(progress=progress,story_history=history) if format or row.get('storytelling') else {}))
                    with data.lock:history=list(data.data['autopilot_runs'].values())
                    fiction.validate_plan(source_plan,history)
                    self.update(key,authored_plan=source_plan,script_sha256=source_plan['script_sha256'],title=source_plan['title'])
                if row.get('repair_attempted'):
                    source_plan['repair_attempted']=True
                    if not source_plan.get('production'):source_plan['caption_font_size']=58
                with data.lock:history=list(data.data['autopilot_runs'].values())
                fiction.validate_plan(source_plan,history)
                with api.facebook_job_slots:
                    progress(1, 'rendering', 'Menyiapkan render Facebook Studio.')
                    media=originals.render(source_plan,folder,progress)
            sidecar=json.loads(media.with_suffix('.json').read_text())
            if job_id in api.cancelled_job_ids:raise InterruptedError('Produksi Facebook dibatalkan.')
            clip=api.ClipFile(name=media.name,url=clip_url,size_bytes=media.stat().st_size,
                title=sidecar['title'],thumbnail_url=clip_url.removesuffix('.mp4')+'_thumb.jpg',
                social_caption=sidecar['facebook']['caption'],narrative_arc_complete=True,
                context_recut_required=False,religious_review_required=False,is_correct=False,
                output_resolution='1080x1920',render_qc_passed=True)
            api.set_job(job_id,status='completed',clips=[clip],finished_at=now(),progress_percent=100,
                progress_stage='complete',progress_detail='Reel asli selesai; menunggu QC independen.',error=None)
            self.update(key,status='qc',progress_percent=90,message='Memeriksa visual, suara, konteks dan caption.',
                last_qc_at=now(),rendered_at=now(),qc_attempts=row.get('qc_attempts',0)+1,
                **recovery.qc_wait_changes(dict(qc_attempts=row.get('qc_attempts',0)+1),{}))
            if originals.automatic_pass(media,job_id,clip_url):
                record=json.loads(media.with_suffix('.auto-qc.json').read_text())
            else:
                record=originals.audit(media,job_id,clip_url,repair_attempted=row.get('repair_attempted') is True)
            decision=record.get('audit') or {}
            if decision.get('decision')=='REPAIR_ONCE' and not row.get('repair_attempted'):
                instructions=' '.join(decision.get('repair_instructions',[])).casefold()
                if sidecar.get('original_demo',{}).get('production') and record.get('scene_repairs'):
                    source_plan=production.repair(json.loads((folder/'source-plan.json').read_text()),
                         record['scene_repairs'],decision['repair_instructions'],originals.director_config())
                    self.update(key,repair_attempted=True,repair_instructions=decision['repair_instructions'],
                                authored_plan=source_plan,repaired_scene_ids=source_plan['repaired_scene_ids'])
                    with api.facebook_job_slots:
                        media=originals.render(source_plan,folder,progress)
                    clip=clip.model_copy(update={'size_bytes':media.stat().st_size})
                    api.set_job(job_id,status='completed',clips=[clip],progress_percent=100,finished_at=now())
                    record=originals.audit(media,job_id,clip_url,repair_attempted=True)
                elif ('caption' in instructions or 'subtitle' in instructions) and any(
                        word in instructions for word in ('larger','increase','too small','lebih besar','terlalu kecil')):
                    self.update(key,repair_attempted=True,repair_instructions=decision['repair_instructions'])
                    source_plan=json.loads((folder/'source-plan.json').read_text())
                    source_plan.update(repair_attempted=True,caption_font_size=58)
                    with api.facebook_job_slots:
                        media=originals.render(source_plan,folder,progress)
                    clip=clip.model_copy(update={'size_bytes':media.stat().st_size})
                    api.set_job(job_id,status='completed',clips=[clip],progress_percent=100,finished_at=now())
                    record=originals.audit(media,job_id,clip_url,repair_attempted=True)
                else:
                    record['audit']=originals.qc._decision(dict(source_job_id=job_id,source_clip_url=clip_url),
                        gates=decision['hard_gates'],checks=decision['ai_checks'],evidence=decision['evidence']+
                        ['Requested repair is outside the bounded generated-caption repair; source dropped.'])
            media.with_suffix('.auto-qc.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
            audit=record.get('audit') or {}
            if audit.get('decision')!='PASS_UPLOAD' or not originals.automatic_pass(media,job_id,clip_url):
                dropped=audit.get('decision')=='DROP_SOURCE'
                self.update(key,status='dropped' if dropped else 'qc_wait',progress_percent=90,
                    message=record.get('message') or '; '.join(audit.get('evidence',[]))[-500:] or 'QC belum memberikan izin upload.',
                    qc_decision=audit.get('decision'),qc_evidence=audit.get('evidence',[]),
                    qc_provider_http_status=record.get('provider_http_status'),
                    qc_provider_error=record.get('provider_error'),
                    **recovery.qc_wait_changes(dict(qc_attempts=row.get('qc_attempts',0)+1),record))
                if dropped:
                    api.set_job(job_id,status='failed',error='QC menolak sumber; video tidak diunggah.')
                return
            self.update(key,status='ready',progress_percent=100,message='QC lulus; menyiapkan publikasi Facebook.',
                 next_qc_at=None,recovery_action='qc_passed',qc_provider_model=record.get('provider_model'))
            self.dispatch_ready(row)
        except InterruptedError as exc:
            api.set_job(job_id,status='cancelled',finished_at=now(),error=str(exc))
            self.update(key,status='cancelled',message=str(exc))
        except Exception as exc:
            message=originals.qc.safe_error_detail(exc)
            from facebook_visual_quality import VisualInspectionUnavailable,VisualQualityRejected
            if isinstance(exc,VisualInspectionUnavailable):
                api.set_job(job_id,status='queued',progress_stage='visual_qc',progress_detail=message,error=None)
                self.update(key,status='qc_wait',message=message,last_qc_at=now(),
                    qc_attempts=row.get('qc_attempts',0)+1,
                    **recovery.qc_wait_changes(dict(qc_attempts=row.get('qc_attempts',0)+1),{}))
                return
            if isinstance(exc,VisualQualityRejected):
                api.set_job(job_id,status='failed',finished_at=now(),error=message)
                self.update(key,status='dropped',message=message,recovery_action='visual_repair_exhausted')
                return
            with api.jobs_lock:completed=bool(api.jobs.get(job_id) and api.jobs[job_id].status=='completed')
            if (not completed or isinstance(exc, originals.SourceRejected)
                    or row.get('attempts', 0) + 1 >= recovery.MAX_GENERATION_ATTEMPTS):
                api.set_job(job_id,status='failed',finished_at=now(),error=message)
            self.update(key,status='dropped' if isinstance(exc,originals.SourceRejected) else 'failed',message=message)

    def dispatch_ready(self, row):
        """Admit an independently approved file without repeating production or QC."""
        key, job_id = row['key'], row['job_id']
        if not self.enabled() or job_id in self.api.cancelled_job_ids:
            return
        data = self.store()
        try:
            with data.lock:
                target = destinations.row_destination(data.data, row)
                account = destinations.account_snapshot(data.data, target['id'])
                session = dict(data.data.get('session') or {})
            if any((account.get(name) or {}).get('state') == 'restricted' for name in ('program', 'policy')):
                raise RuntimeError('Pembatasan Facebook masih aktif; publikasi otomatis ditahan.')
            if not session.get('account_verified') and age(session.get('checked_at')) < 1800:
                raise RuntimeError(session.get('message') or 'Login Facebook diperlukan sebelum upload.')
            if not session.get('account_verified') or age(session.get('checked_at')) >= 600:
                session = self.session_check()
            if not session.get('account_verified'):
                raise RuntimeError(session.get('message') or 'Login Facebook diperlukan sebelum upload.')
            result = self.enqueue(job_id, f'/outputs/facebook_autopilot/{job_id}/facebook_original.mp4', row['kind'])
        except Exception as exc:
            self.update(key, last_dispatch_at=now(), message=originals.qc.safe_error_detail(exc))
            return
        self.update(key, status=result['status'], upload_id=result['id'], message=result.get('message'))

    def story_lane_ready(self,destination_id='main'):
        data=self.store()
        with data.lock:
            page=destination_id!='main'
            container=data.data.setdefault('story_audience_by_destination',{}) if page else data.data
            cache_key=destination_id if page else 'story_audience_recovery'
            cached=dict(container.get(cache_key) or {})
            profile=destinations.destination(data.data,destination_id).get('profile_id')
        if not profile:return False
        if cached.get('profile_id')==profile and age(cached.get('checked_at'))<1800:
            return cached.get('public_verified') is True
        # Persist the quiet period before browser IO, including failed probes.
        with data.lock:
            container[cache_key]=dict(profile_id=profile,checked_at=now(),public_verified=False)
            data.save()
        try:
            if page:
                with self.api.social_upload_turn(),self.api.facebook_destination_browser(dict(destination_id=destination_id,profile_id=profile)):
                    verified=browser.probe_story_audience(profile)
            else:
                with self.api.social_upload_turn():verified=browser.probe_story_audience(profile)
            with data.lock:
                container[cache_key]['public_verified']=verified is True
                data.save()
            return verified is True
        except Exception:return False

    def recover_uploads(self):
        """Include uploads without an autopilot run; preserve retry and Post identity."""
        data=self.store()
        with data.lock:uploads=[dict(row) for row in data.data['uploads'].values()]
        for row in uploads:
            closure=recovery.close_unresolved_story(row)
            if closure:
                with data.lock:
                    current=data.data['uploads'][row['id']]
                    if recovery.close_unresolved_story(current)!=closure:continue
                    data.update(row['id'],recovery_status='skipped',
                        recovery_action=closure['decision'],recovery_at=now(),
                        recovery_version=closure['version'],
                        message='Story sudah dikirim tanpa bukti identitas remote; kartu ditutup lokal tanpa pengiriman ulang.')
                    run=data.data['autopilot_runs'].get(str(current.get('autopilot_key') or '')) or {}
                    if run.get('status')=='needs_review' and run.get('upload_id')==row['id']:
                        run.update(status='dropped',finished_at=now(),updated_at=now(),
                            message='Story tanpa bukti identitas remote ditutup; tidak ada pengiriman ulang.')
                        data.data['autopilot_heartbeat']=now()
                        data.save()
                return True
            action=recovery.upload_plan(row)
            if action=='skip_expired_story':
                with data.lock:
                    current=data.data['uploads'][row['id']]
                    if recovery.upload_plan(current)!='skip_expired_story':continue
                    data.update(row['id'],recovery_status='skipped',recovery_action=action,
                        recovery_at=now(),recovery_version=recovery.VERSION)
                continue
            if (action=='verify_remote' and self.reconcile
                    and (row.get('auto_reconcile_attempts') or 0)<3
                    and age(row.get('last_reconcile_at'))>=1800):
                urls=([row['remote_story_url']] if row.get('kind')=='story' and row.get('remote_story_url')
                    else list(dict.fromkeys(([row['video_url']] if row.get('video_url') else [])
                        +list(row.get('candidate_video_urls') or []))))
                discover=row.get('kind','reel')=='reel' and row.get('existing_reel_urls') is not None
                # A Story can be published before Facebook returns its create
                # ID. Recover by reading the owner's active Story tray; the
                # caption/profile check still decides which URL is ours.
                discover_story=(row.get('kind')=='story' and row.get('submission_started')
                    and not row.get('remote_story_url'))
                if urls or discover or discover_story:
                    data.update(row['id'],last_reconcile_at=now(),recovery_action=action,
                                auto_reconcile_attempts=(row.get('auto_reconcile_attempts') or 0)+1)
                    if discover:
                        try:
                            with self.api.social_upload_turn(),(self.api.facebook_destination_browser(row)
                                    if row.get('destination_id','main')!='main' else browser.connection()) as context:
                                recent=browser.recent_reel_urls(context,row['profile_id'])
                            baseline=set(row['existing_reel_urls'])
                            urls=list(dict.fromkeys([url for url in recent if url not in baseline]+urls))
                            data.update(row['id'],candidate_video_urls=urls[:12])
                        except Exception:pass
                    if discover_story:
                        try:
                            with self.api.social_upload_turn(),(self.api.facebook_destination_browser(row)
                                    if row.get('destination_id','main')!='main' else browser.connection()) as context:
                                recent=browser.recent_story_urls(context,row['profile_id'])
                            urls=list(dict.fromkeys(recent+urls))
                            data.update(row['id'],candidate_video_urls=urls[:12])
                        except Exception:pass
                    for url in urls[:3]:
                        try:self.reconcile(row['id'],url);return True
                        except Exception:continue
            if age(row.get('finished_at'))<1800 or age(row.get('recovery_attempt_at'))<1800:continue
            retry=(action=='retry_transfer' or action=='wait_story_audience' and row.get('attempts',1)<3
                   and (self.story_lane_ready(row['destination_id']) if row.get('destination_id','main')!='main' else self.story_lane_ready()))
            if retry and self.enabled():
                # Reserve a failed-dispatch cooldown before rechecking QC/session.
                data.update(row['id'],recovery_attempt_at=now(),recovery_action=action)
                self.retry(row['id']);return True
        return False

    def _job_stalled(self,row):
        """True when an active run no longer has a live job behind it."""
        job_id=row.get('job_id')
        if not job_id:return False
        with self.api.jobs_lock:
            job=self.api.jobs.get(job_id)
            return job is None or getattr(job,'status',None) in {'cancelled','failed'}

    def tick(self):
        if not self.lock.acquire(blocking=False):return
        try:
            self.synchronize()
            self.retire_unwanted()
            if not self.enabled():
                self.note('Otomasi Facebook dijeda.');return
            data=self.store()
            with data.lock:
                runs={key:dict(row) for key,row in data.data['autopilot_runs'].items()}
            for row in runs.values():
                if (row.get('status') == 'ready' and not row.get('upload_id')
                        and age(row.get('last_dispatch_at')) >= 30):
                    self.dispatch_ready(row)
                    return
            # Retry only known pre-Post failures, never ambiguous submissions.
            for row in runs.values():
                if row.get('upload_id'):
                    # The upload ledger is the single owner of transfer and
                    # remote-verification cooldowns, including manual uploads.
                    continue
                if row.get('status') == 'qc_wait' and (row.get('qc_attempts') or 0) >= recovery.MAX_QC_ATTEMPTS:
                    message = 'Batas pemulihan QC tercapai; video tidak diunggah.'
                    with self.api.jobs_lock:
                        job = self.api.jobs.get(row['job_id'])
                    if job and job.status not in {'failed', 'cancelled'}:
                        self.api.set_job(job.id, status='failed', error=message, finished_at=now())
                    self.update(row['key'], status='failed', message=message,
                                recovery_action='qc_retry_exhausted', next_qc_at=None)
                    return
                if row.get('status') in {'reserved','rendering'} or (
                        row.get('status') in {'qc','qc_wait'} and recovery.qc_due(row)) or (
                        row.get('status')=='failed' and not recovery.generation_terminal(row)
                        and age(row.get('updated_at'))>=1800):
                    self.process(row['key']);return
                elif row.get('status') in {'queued','running'} and self._job_stalled(row):
                    # The job behind an active run was cancelled or lost (for
                    # example an operator cancel). Without this the run stays
                    # "active" forever and every later slot is blocked.
                    if row.get('attempts',0)>=recovery.MAX_GENERATION_ATTEMPTS:
                        self.update(row['key'],status='failed',
                            message='Produksi Facebook berhenti tanpa hasil; tidak diulang otomatis.')
                    else:
                        self.process(row['key'])
                    return
            if self.recover_uploads():
                return
            with data.lock:
                target=destinations.choose(data.data)
                snapshot=destinations.account_snapshot(data.data,target['id'])
                if (snapshot.get('program') or {}).get('state')=='restricted' or (snapshot.get('policy') or {}).get('state')=='restricted':
                    self.note('Facebook menunjukkan pembatasan; publikasi otomatis ditahan.');return
                uploads=list(data.data['uploads'].values())
                blocked_kinds={'story'} if any(recovery.upload_plan(u)=='wait_story_audience'
                    and u.get('destination_id','main')==target['id'] for u in uploads) else set()
                slot=policy.eligible(datetime.now(timezone.utc),data.data.get('autopilot'),
                    runs,uploads,monetization=snapshot,blocked_kinds=blocked_kinds,
                    **({'destination_id':target['id']} if target['id']!='main' else {}))
            if not slot:
                self.note('Menunggu jadwal berikutnya atau hasil proses yang sedang berjalan.');return
            if not self.has_production_capacity():
                self.note('Menunggu kapasitas produksi Facebook Studio.')
                return
            with data.lock:
                recent_rows=sorted(runs.values(),key=lambda r:r.get('created_at',''))[-7:]
                series=policy.config(data.data.get('autopilot'))['series']
            if series==stories.SERIES_KEY:
                picked=self.pick_story(slot['content_seed'],list(runs.values()),target=target)
                content=stories.plan(slot['content_seed'],slot['kind'],picked['text'],style=picked['style'])
                content['editorial']=picked['editorial']
                content.update(self.story_settings(slot['kind'],content['editorial']))
            else:
                recent={r.get('topic') for r in recent_rows}
                topic=creative.choose_topic(slot['content_seed'],originals.topic_keys(series),recent)
                content=originals.plan(slot['content_seed'],slot['kind'],topic=topic,series=series)
            with data.lock:
                if slot['key'] in data.data['autopilot_runs']:return
                row={**slot,'title':content['title'],'topic':content['topic'],'series':series,
                     'production_version':content.get('production_version') if content.get('story') else None,
                     'custom_topic':content.get('custom_topic'),
                     'style':(content.get('story') or {}).get('style'),
                     'editorial':content.get('editorial'),
                     'storytelling':content.get('storytelling'),
                     'status':'reserved','job_id':uuid.uuid4().hex,
                     'created_at':now(),'updated_at':now(),'progress_percent':0,
                     'message':'Slot Facebook dicatat; menyiapkan cerita topik.' if content.get('story')
                         else 'Slot Facebook dicatat; menyiapkan demonstrasi asli.'}
                destinations.reserve(data.data,row,target)
                data.data['autopilot_runs'][slot['key']]=row;data.save()
            self.process(slot['key'])
        finally:
            try:
                if self.cleanup:
                    self.cleanup()
            finally:
                self.lock.release()

    def loop(self):
        while not self.stop.is_set():
            self.wakeup.clear()
            try:
                self.retire_unwanted()
                self.consume_requested()
                self.tick()
                self.studio_refresh()
                data=self.store()
                with data.lock:trend_refresh=self.enabled() and policy.config(data.data.get('autopilot'))['trends_enabled']
                if trend_refresh:facebook_trends.refresh(self.api.JOBS_PATH.parent/'facebook_trends.json')
            except Exception as exc:self.note('Otomasi menunggu pemulihan: '+originals.qc.safe_error_detail(exc))
            self.wakeup.wait(30)

    def start(self):
        with self.start_lock:
            if self.thread and self.thread.is_alive():
                return False
            data=self.store()
            with data.lock:
                data.data.setdefault('autopilot',policy.config())
                data.data.setdefault('autopilot_runs',{})
                data.save()
            self.stop.clear();self.thread=threading.Thread(target=self.loop,daemon=True,name='facebook-autopilot');self.thread.start()
            return True
