"""Durable YouTube-only Community scheduler; owned by normal backend startup."""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool
from typing import Literal

import youtube_community_content as content
import youtube_community_engagement as engagement
import channel_safety

VERSION = 1
CATCH_UP_VERSION = 1
ENGAGEMENT_LIKE_DELAY_MINUTES = 15
ENGAGEMENT_COMMENT_DELAY_MINUTES = 25
TARGET_ID = 'UCAOZF9Qzj6DYoXKtLnP4UUQ'
TARGET_HANDLE = 'ryuundy88'
TARGET_URL = f'https://www.youtube.com/@{TARGET_HANDLE}/community'
ZONE = ZoneInfo('Asia/Jakarta')
DEFAULTS = dict(enabled=True, interval_days=3, post_time='07:00', timezone='Asia/Jakarta', auto_engagement=True)
log = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def parse(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError('Jadwal Community harus memiliki zona waktu.')
    return stamp


def settings(saved=None):
    result = {**DEFAULTS, **(saved or {})}
    if (type(result['enabled']) is not bool or type(result['auto_engagement']) is not bool or type(result['interval_days']) is not int
            or result['interval_days'] not in (1, 3)
            or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', str(result['post_time']))
            or result['timezone'] != 'Asia/Jakarta'):
        raise ValueError('Pengaturan Community tidak valid; publikasi ditahan.')
    return result


def following_slot(config, current):
    local = current.astimezone(ZONE)
    hour, minute = map(int, config['post_time'].split(':'))
    return (local + timedelta(days=config['interval_days'])).replace(
        hour=hour, minute=minute, second=0, microsecond=0).isoformat()


def catch_up_hours(data, current):
    saved = data.get('catch_up')
    if saved:
        return saved['interval_hours']
    original_day = parse(data['next_due_at']).astimezone(ZONE).date()
    return max(0, (current.astimezone(ZONE).date() - original_day).days)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.lock_path = self.path.with_suffix('.lock')

    @contextmanager
    def exclusive(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open('a') as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('Worker Community sedang bekerja. Coba lagi sesaat.') from exc
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def read(self):
        if not self.path.exists():
            return dict(version=VERSION, config=dict(DEFAULTS), posts={},
                        next_due_at=following_slot(DEFAULTS, now()))
        data = json.loads(self.path.read_text())
        if (data.get('version') != VERSION or not isinstance(data.get('posts'), dict)
                or not isinstance(data.get('config'), dict)):
            raise ValueError('Ledger Community tidak valid; jangan hapus identitas remote.')
        settings(data['config'])
        parse(data['next_due_at'])
        if 'catch_up' in data:
            recovery = data['catch_up']
            if (not isinstance(recovery, dict) or type(recovery.get('interval_hours')) is not int
                    or recovery['interval_hours'] < 1 or not isinstance(recovery.get('not_before'), str)):
                raise ValueError('Jadwal susulan Community tidak valid; publikasi ditahan.')
            parse(recovery['not_before'])
        for key, row in data['posts'].items():
            if not re.fullmatch(r'[a-f0-9]{24}', key) or not isinstance(row, dict):
                raise ValueError('Identitas slot Community tidak valid.')
        return data

    def save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix='.youtube-community-', dir=self.path.parent)
        try:
            with os.fdopen(descriptor, 'w') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class Runner:
    def __init__(self, api, store, *, publisher=None, verifier=None, finder=None, engager=None):
        self.api, self.store = api, store
        if publisher is None or verifier is None:
            import youtube_community_browser as browser
            publisher = publisher or browser.publish
            verifier = verifier or browser.verify
            finder = finder or browser.find_published
        self.publisher, self.verifier = publisher, verifier
        self.finder = finder
        self.engager = engager
        self.stop = threading.Event()
        self.thread = None
        self.start_lock = threading.Lock()
        self.message = ''

    def history(self, data):
        return sorted((row for row in data['posts'].values() if row.get('status') == 'published'),
                      key=lambda row: row['published_at'])

    def image_path(self, key):
        return self.api.OUTPUTS_DIR / 'youtube-community' / key / 'post.png'

    def public_row(self, row):
        result = {key: value for key, value in row.items()
                  if key not in {'image_path', 'thumbnail_path'}}
        key = row['id']
        revision = row.get('image_sha256', '')[:16]
        result['image_url'] = f'/outputs/youtube-community/{key}/post.png?v={revision}' if revision else ''
        result['thumbnail_url'] = f'/outputs/youtube-community/{key}/post-thumbnail.png?v={revision}' if revision else ''
        return result

    def state(self):
        data = self.store.read()
        posts = sorted(data['posts'].values(), key=lambda row: row['due_at'], reverse=True)
        next_post = next((row for row in posts if row['due_at'] == data['next_due_at']
                          and row['status'] not in {'published', 'rescheduled'}), None)
        recovery = data.get('catch_up') or {}
        next_attempt = max(parse(data['next_due_at']), parse(recovery.get('not_before', data['next_due_at'])))
        if next_post and next_post.get('retry_at') and not next_post.get('submission_started'):
            next_attempt = max(next_attempt, parse(next_post['retry_at']))
        return dict(version=VERSION, platform='youtube', target_handle=TARGET_HANDLE,
                    target_channel_id=TARGET_ID, target_url=TARGET_URL,
                    config=settings(data['config']), next_due_at=data['next_due_at'],
                    catch_up_version=CATCH_UP_VERSION, next_attempt_at=next_attempt.isoformat(),
                    catch_up_interval_hours=catch_up_hours(data, now()),
                    scheduler_running=bool(self.thread and self.thread.is_alive()),
                    message=self.message, reference_count=len(content.TOPICS),
                    duplicate_guard=True, original_images=True,
                    image_style_version=content.RENDER_POLICY_VERSION,
                    engagement_version=engagement.VERSION,
                    engagement_automation=dict(available=self.engager is not None,
                        mode='connected_integration' if self.engager is not None else 'draft_only',
                        reason='' if self.engager is not None else
                        'Integrasi resmi untuk like, komentar, dan sematan Community belum terhubung. Draf komentar dapat disalin dan dipasang melalui YouTube.'),
                    engagement_duplicate_guard=True,
                    next_post=self.public_row(next_post) if next_post else None,
                    posts=[self.public_row(row) for row in posts[:50]])

    def prepare_locked(self, data):
        key = hashlib.sha256((TARGET_ID + '|' + data['next_due_at']).encode()).hexdigest()[:24]
        row = data['posts'].get(key)
        if row and not row.get('submission_started') and 'engagement' not in row:
            row['engagement'] = engagement.plan(row['content'])
            self.store.save(data)
        if row and row.get('image_sha256'):
            upgrade = row.get('render_policy_version', 1) < content.RENDER_POLICY_VERSION
            if upgrade and not row.get('submission_started'):
                # Refresh only locally prepared graphics. Caption, schedule,
                # slot identity, attempts and all remote evidence stay intact.
                row.update(content.render(row['content'], self.image_path(key)))
                self.store.save(data)
                return row
            image = self.image_path(key)
            if image.is_file():
                if hashlib.sha256(image.read_bytes()).hexdigest() != row['image_sha256']:
                    raise ValueError('Gambar berubah sejak disiapkan; publikasi ditahan.')
                if image.with_name('post-thumbnail.png').is_file():
                    return row
            if row.get('submission_started'):
                raise ValueError('Aset kiriman belum terkonfirmasi hilang; cocokkan remote terlebih dahulu.')
        if row is None:
            pending = {old.get('topic_key') for old in data['posts'].values()
                       if old.get('submission_started') and not old.get('upload_confirmed')}
            planned = content.plan(self.history(data), excluded=pending)
            row = dict(id=key, due_at=data['next_due_at'], created_at=now().isoformat(),
                       topic_key=planned['key'], title=planned['title'],
                       caption=planned['caption'], content=planned, status='rendering',
                       attempts=0, submission_started=False, upload_confirmed=False,
                       post_url='', target_channel_id=TARGET_ID)
            row['engagement'] = engagement.plan(planned)
            data['posts'][key] = row
            self.store.save(data)
        row.update(content.render(row['content'], self.image_path(key)), status='ready')
        self.store.save(data)
        return row

    def prepare(self):
        with self.store.exclusive():
            data = self.store.read()
            return self.public_row(self.prepare_locked(data))

    def configure(self, updates):
        if updates.get('auto_engagement') is True and self.engager is None:
            raise ValueError('Interaksi Community otomatis belum didukung integrasi yang terhubung. Gunakan draf komentar melalui YouTube.')
        with self.store.exclusive():
            data = self.store.read()
            previous = settings(data['config'])
            config = settings({**previous, **updates})
            if any(config[key] != previous[key] for key in ('interval_days', 'post_time')):
                for row in data['posts'].values():
                    if row['due_at'] == data['next_due_at'] and not row.get('submission_started'):
                        row['status'] = 'rescheduled'
                data['next_due_at'] = following_slot(config, now())
                data.pop('catch_up', None)
            data['config'] = config
            self.store.save(data)
        return self.state()

    def advance_calendar(self, data, slot, current, last_submission):
        hours = catch_up_hours(data, current)
        next_due = following_slot(settings(data['config']), slot)
        resume_at = last_submission + timedelta(hours=hours)
        data['next_due_at'] = next_due
        if hours and parse(next_due) <= max(current, resume_at):
            data['catch_up'] = {'interval_hours': hours, 'not_before': resume_at.isoformat()}
        else:
            data.pop('catch_up', None)

    def complete(self, data, row, result, current):
        from youtube_community_browser import valid_post_url
        if (not row.get('submission_started') or result.get('upload_confirmed') is not True or not valid_post_url(result.get('post_url', ''))
                or result.get('target_channel_id') != TARGET_ID
                or any(other['id'] != row['id'] and other.get('post_url') == result['post_url']
                       for other in data['posts'].values())):
            raise ValueError('Bukti posting Community belum lengkap; jangan kirim ulang.')
        row.update(status='published', upload_confirmed=True, post_url=result['post_url'],
                   published_at=current.isoformat(), message='Posting terkonfirmasi di channel target.')
        if row.get('engagement', {}).get('version') == engagement.VERSION:
            row['engagement']['post_url'] = result['post_url']
        if row['due_at'] == data['next_due_at']:
            self.advance_calendar(data, parse(row['due_at']), current, current)
        self.store.save(data)

    def reconcile(self, key, post_url=''):
        from youtube_community_browser import valid_post_url
        with self.store.exclusive():
            data = self.store.read()
            row = data['posts'].get(key)
            if not row or not row.get('submission_started'):
                raise ValueError('Hanya kiriman yang pernah dicoba dapat dicocokkan.')
            if row.get('upload_confirmed'):
                return self.public_row(row)
            candidate = post_url or row.get('post_url', '')
            if not valid_post_url(candidate):
                raise ValueError('Masukkan URL posting YouTube yang tepat untuk dicocokkan.')
            with self.api.social_upload_turn():
                result = self.verifier(candidate, row['caption'])
            self.complete(data, row, result, now())
            return self.public_row(row)

    def tick(self, current=None):
        live_tick = current is None
        current = current or now()
        with self.store.exclusive():
            data = self.store.read()
            if not data['config']['enabled']:
                pending = next((row for row in data['posts'].values()
                                if row['due_at'] == data['next_due_at'] and not row.get('submission_started')
                                and row.get('render_policy_version', 1) < content.RENDER_POLICY_VERSION), None)
                if pending:
                    self.prepare_locked(data)
                self.message = 'Otomasi Community dijeda.'
                return
            if channel_safety.emergency_stop_active():
                self.message = channel_safety.EMERGENCY_STOP_REASON
                return
            checked_remote = False
            for old in data['posts'].values():
                if old.get('submission_started') and not old.get('upload_confirmed'):
                    if old.get('status') != 'needs_review':
                        old['status'] = 'needs_review'
                        self.store.save(data)
                    can_verify = old.get('post_url') or self.finder is not None
                    if (can_verify and not checked_remote
                            and (not old.get('verification_retry_at') or current >= parse(old['verification_retry_at']))):
                        checked_remote = True
                        try:
                            with self.api.social_upload_turn():
                                if old.get('post_url'):
                                    result = self.verifier(old['post_url'], old['caption'])
                                else:
                                    known_urls = {row.get('post_url') for row in data['posts'].values()}
                                    result = self.finder(old['caption'], known_urls)
                            if result:
                                self.complete(data, old, result, now() if live_tick else current)
                                self.message = 'Posting sebelumnya berhasil diverifikasi di YouTube. Jadwal dilanjutkan.'
                                return
                        except Exception as exc:
                            old['message'] = str(exc)[:500]
                        old['verification_retry_at'] = (current + timedelta(minutes=30)).isoformat()
                        self.store.save(data)
                    if old['due_at'] == data['next_due_at']:
                        slot = parse(old['due_at'])
                        if current < parse(following_slot(settings(data['config']), slot)):
                            self.message = 'Menunggu pencocokan posting sebelumnya atau jadwal berikutnya.'
                            return
                        submitted_at = parse(old['submitted_at']) if old.get('submitted_at') else current
                        self.advance_calendar(data, slot, current, submitted_at)
                        self.store.save(data)
            row = self.prepare_locked(data)
            if current < parse(data['next_due_at']):
                self.message = 'Gambar dan caption siap. Menunggu jadwal WIB.'
                return
            if (recovery := data.get('catch_up')) and current < parse(recovery['not_before']):
                self.message = f"Jadwal susulan menunggu jeda {recovery['interval_hours']} jam."
                return
            if row.get('attempts', 0) >= 3:
                self.message = 'Tiga percobaan sebelum Post gagal. Periksa sesi YouTube.'
                return
            if row.get('retry_at') and current < parse(row['retry_at']):
                return
            path = self.image_path(row['id'])
            content.validate(row['content'])
            if row['caption'] != row['content']['caption'] or hashlib.sha256(path.read_bytes()).hexdigest() != row['image_sha256']:
                raise ValueError('Gambar/caption berubah sejak disiapkan; publikasi ditahan.')
            row.update(status='publishing', attempts=row['attempts'] + 1)
            self.store.save(data)

            def before_submit():
                # Must reach disk before clicking Post, including uncertain network outcomes.
                row.update(submission_started=True, submitted_at=(now() if live_tick else current).isoformat())
                self.store.save(data)

            def remote_identity(url):
                row['post_url'] = url
                self.store.save(data)

            try:
                with self.api.social_upload_turn():
                    result = self.publisher(path, row['caption'], before_submit=before_submit,
                                            remote_identity=remote_identity)
                self.complete(data, row, result, now() if live_tick else current)
                self.message = 'Posting Community terkonfirmasi.'
            except Exception as exc:
                row.update(status='needs_review' if row['submission_started'] else 'retry_wait',
                           message=str(exc)[:500], retry_at=(current + timedelta(minutes=30)).isoformat())
                self.store.save(data)
                self.message = row['message']

    def process_engagement_once(self, current=None):
        """Publication and its calendar are never retried by a comment failure."""
        current = current or now()
        with self.store.exclusive():
            data = self.store.read()
            config = settings(data['config'])
            if (not config['enabled'] or not config['auto_engagement']
                    or channel_safety.strike_guard_active() or channel_safety.emergency_stop_active()):
                return 0
            if self.engager is None:
                self.message='Interaksi Community menunggu integrasi yang mendukung izin YouTube; draf komentar tetap tersedia.'
                return 0
            candidates = sorted(data['posts'].values(), key=lambda row: row.get('published_at', ''))
            for row in candidates:
                state = row.get('engagement') or {}
                if (row.get('status') != 'published' or not row.get('upload_confirmed')
                        or state.get('version') != engagement.VERSION
                        or state.get('status') not in {'pending', 'running', 'retry', 'needs_review'}
                        or state.get('attempts', 0) >= engagement.MAX_ATTEMPTS and state.get('status') != 'running'
                        or state.get('next_retry_at') and current < parse(state['next_retry_at'])):
                    continue
                published_at = None
                if row.get('published_at'):
                    try:
                        published_at = parse(row['published_at'])
                    except (TypeError, ValueError):
                        published_at = None
                liked = bool(state.get('liked'))
                comment_done = bool(state.get('comment_confirmed')) and bool(state.get('pinned'))
                if published_at is None:
                    like_ready = True
                    comment_ready = True
                else:
                    like_ready = current >= published_at + timedelta(minutes=ENGAGEMENT_LIKE_DELAY_MINUTES)
                    comment_ready = current >= published_at + timedelta(minutes=ENGAGEMENT_COMMENT_DELAY_MINUTES)
                if not liked and not like_ready:
                    continue
                if liked and not comment_done and not comment_ready:
                    continue
                if liked and comment_done:
                    continue
                if not liked and not comment_done and comment_ready:
                    phase = 'full'
                elif not liked:
                    phase = 'like'
                else:
                    phase = 'comment'
                try:
                    engagement.validate(row)
                except ValueError as exc:
                    state.update(status='held', last_error=str(exc))
                    self.store.save(data)
                    continue
                verify_only = state.get('attempts', 0) >= engagement.MAX_ATTEMPTS
                state.update(attempts=min(state.get('attempts', 0) + 1, engagement.MAX_ATTEMPTS), status='running')
                self.store.save(data)

                def checkpoint(**updates):
                    state.update(updates)
                    self.store.save(data)  # Must persist before any external write.

                try:
                    action = self.engager
                    with self.api.social_upload_turn():
                        payload = deepcopy(row)
                        payload['engagement']['verify_only'] = verify_only
                        try:
                            proof = action(payload, checkpoint=checkpoint, phase=phase)
                        except TypeError:
                            proof = action(payload, checkpoint=checkpoint)
                    if phase == 'like':
                        if (proof.get('post_url') != row['post_url']
                                or proof.get('target_channel_id') != TARGET_ID
                                or proof.get('liked') is not True):
                            raise ValueError('Like posting belum terverifikasi lengkap.')
                    else:
                        if (proof.get('post_url') != row['post_url']
                                or proof.get('target_channel_id') != TARGET_ID
                                or proof.get('comment_text') != state['comment_text']
                                or state.get('comment_id') and proof.get('comment_id') != state['comment_id']
                                or not re.fullmatch(r'Ug[A-Za-z0-9_-]{10,200}', proof.get('comment_id', ''))
                                or not all(proof.get(key) is True for key in ('liked', 'comment_confirmed', 'pinned'))):
                            raise ValueError('Like, identitas komentar, dan sematan belum terverifikasi lengkap.')
                    if phase == 'like':
                        checkpoint(status='pending', liked=True, last_error='',
                            next_retry_at=None)
                    else:
                        checkpoint(status='completed', liked=True, comment_confirmed=True, pinned=True,
                            comment_id=proof['comment_id'], completed_at=now().isoformat(),
                            next_retry_at=None, last_error='')
                    return 1
                except Exception as exc:
                    uncertain = state.get('comment_submission_started') and not state.get('comment_confirmed')
                    checkpoint(status='needs_review' if uncertain else 'retry', last_error=str(exc)[:500],
                        next_retry_at=(current + timedelta(seconds=engagement.BACKOFF_SECONDS[
                            min(state['attempts'] - 1, len(engagement.BACKOFF_SECONDS) - 1)])).isoformat())
                    return 0
        return 0

    def loop(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                self.message = str(exc)[:500]
                log.warning('YouTube Community ditahan: %s', type(exc).__name__)
            try:
                self.process_engagement_once()
            except Exception as exc:
                log.warning('Aksi setelah publikasi Community ditunda: %s', type(exc).__name__)
            self.stop.wait(60)

    def start(self):
        with self.start_lock:
            if self.thread and self.thread.is_alive():
                return
            self.stop.clear()
            self.thread = threading.Thread(target=self.loop, name='youtube-community', daemon=True)
            self.thread.start()


class CommunitySettings(BaseModel):
    enabled: StrictBool
    interval_days: Literal[1, 3] = 3
    post_time: str = Field(default='07:00', pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    auto_engagement: StrictBool = True


class CommunityVerify(BaseModel):
    post_url: str = Field(default='', max_length=300)


def install(app, api):
    workers = {}
    lock = threading.Lock()

    def runner():
        path = api.JOBS_PATH.parent / 'youtube_community.json'
        with lock:
            if str(path) not in workers:
                workers[str(path)] = Runner(api, Store(path))
            return workers[str(path)]

    @app.get('/api/youtube/community')
    def status():
        try:
            return runner().state()
        except (ValueError, KeyError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post('/api/youtube/community/settings')
    def configure(request: CommunitySettings):
        try:
            return runner().configure(request.model_dump(exclude_unset=True))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post('/api/youtube/community/preview')
    def preview():
        try:
            return runner().prepare()
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post('/api/youtube/community/posts/{key}/verify')
    def verify(key: str, request: CommunityVerify):
        try:
            return runner().reconcile(key, request.post_url)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.on_event('startup')
    def startup():
        runner().start()

    @app.on_event('shutdown')
    def shutdown():
        for worker in workers.values():
            worker.stop.set()
