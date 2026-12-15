"""One reviewed first comment plus pin for an uploaded YouTube Short."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import logging
import os
import re
import tempfile
from pathlib import Path

VERSION = 1
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (60, 300, 1800)
VIDEO_QUESTIONS = (
    'Menurutmu bagian mana dari cerita ini yang paling menegangkan sampai konflik berakhir?',
    'Menurutmu, pengajaran praktis paling dalam dari cerita ini yang membuat penonton penasaran?',
    'Menurutmu bagian mana cerita ini yang membuat penonton mulai merasa ingin tahu lebih dalam tentang akhir ceritanya.',
)


def comment_text(video_id: str, title: str = '', description: str = '') -> str:
    digest = hashlib.sha256((f'{video_id}|{title}|{description}').encode('utf-8')).hexdigest()
    return VIDEO_QUESTIONS[int(digest[:2], 16) % len(VIDEO_QUESTIONS)]


def initial_row(video_id: str, text: str, caption: str) -> dict:
    return dict(version=VERSION, video_id=video_id, comment_text=text,
        caption_sha256=hashlib.sha256(caption.encode('utf-8')).hexdigest(), status='pending',
        comment_submission_started=False, comment_id='', comment_confirmed=False,
        pin_submission_started=False, pinned=False, attempts=0, next_retry_at=None,
        last_error='', created_at=None, updated_at=None, completed_at=None)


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
                raise ValueError('Worker komentar YouTube sedang berjalan. Coba lagi sesaat.') from exc
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def read(self):
        if not self.path.exists():
            return dict(version=VERSION, videos={})
        data = json.loads(self.path.read_text())
        if data.get('version') != VERSION or not isinstance(data.get('videos'), dict):
            raise ValueError('Ledger komentar YouTube tidak valid; aksi ditahan.')
        return data

    def save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix='.youtube-video-comment-', dir=self.path.parent)
        try:
            with os.fdopen(descriptor, 'w') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


_STORE = Store(Path(os.environ.get('YOUTUBE_VIDEO_COMMENT_STATE_PATH', '/app/data/youtube_video_comment.json')))


def publish(video_id: str, *, comment_text: str, caption: str, checkpoint, action) -> dict:
    """Idempotent publish: intent persisted before external writes, reconciled after."""
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):
        raise ValueError('Identitas video YouTube tidak valid.')
    with _STORE.exclusive():
        data = _STORE.read()
        row = dict(data['videos'].get(video_id) or initial_row(video_id, comment_text, caption))
        expected_sha = hashlib.sha256(caption.encode('utf-8')).hexdigest()
        if (str(row.get('version') or '') != str(VERSION)
                or str(row.get('video_id') or '') != video_id
                or str(row.get('comment_text') or '') != comment_text
                or str(row.get('caption_sha256') or '') != expected_sha):
            raise ValueError('Identitas Short/jawaban komentar berubah; aksi ditahan.')
        if str(row.get('status') or '') == 'pinned' and row.get('comment_confirmed'):
            return dict(status='pinned', comment_id=str(row.get('comment_id') or ''),
                        pinned=True, comment_confirmed=True, attempts=int(row.get('attempts') or 0),
                        completed_at=row.get('completed_at'))
        data['videos'][video_id] = row
        row['version'] = VERSION
        row['video_id'] = video_id
        row['comment_text'] = comment_text
        row['caption_sha256'] = expected_sha
        row['status'] = 'publishing'
        verify_only=int(row.get('attempts') or 0)>=MAX_ATTEMPTS
        row['attempts'] = min(int(row.get('attempts') or 0) + 1,MAX_ATTEMPTS)
        _STORE.save(data)

        def local_checkpoint(**updates):
            row.update(updates)
            if row.get('comment_observed') and re.fullmatch(r'Ug[A-Za-z0-9_-]{10,200}',row.get('comment_id','')):
                row['comment_confirmed']=True
            _STORE.save(data)

        try:
            result = action(comment_text=comment_text, checkpoint=local_checkpoint,state=dict(row,verify_only=verify_only))
            if (result.get('video_id')!=video_id or result.get('comment_text')!=comment_text
                    or not re.fullmatch(r'Ug[A-Za-z0-9_-]{10,200}',result.get('comment_id',''))
                    or result.get('comment_confirmed') is not True or result.get('pinned') is not True
                    or row.get('comment_id') and row['comment_id']!=result['comment_id']):
                raise ValueError('Bukti identitas atau sematan komentar Short belum lengkap.')
        except Exception as exc:
            row['status']='needs_review' if row.get('comment_submission_started') and not row.get('comment_confirmed') else 'retry'
            row['last_error']=str(exc)[:500]
            row['next_retry_at']=(datetime.now(timezone.utc)+timedelta(seconds=BACKOFF_SECONDS[min(row['attempts']-1,len(BACKOFF_SECONDS)-1)])).isoformat()
            _STORE.save(data)
            raise
        row['comment_id'] = str(result.get('comment_id') or row.get('comment_id') or '')
        row['comment_confirmed'] = True
        row['pin_submission_started'] = True
        row['pinned'] = bool(result.get('pinned'))
        row['status'] = 'pinned' if row['pinned'] else 'commented'
        row['completed_at'] = datetime.now(timezone.utc).isoformat()
        row['next_retry_at'] = None
        row['last_error'] = ''
        _STORE.save(data)
        return dict(status=row['status'], comment_id=row['comment_id'], pinned=row['pinned'],
                    comment_confirmed=True, attempts=int(row.get('attempts') or 0), completed_at=row.get('completed_at'))


def mark_failed(video_id: str, error: str, *, submission_started: bool = False) -> None:
    with _STORE.exclusive():
        data = _STORE.read()
        row = dict(data['videos'].get(video_id) or initial_row(video_id, '', ''))
        row['status'] = 'needs_review' if submission_started and not row.get('comment_confirmed') else 'retry'
        row['last_error'] = str(error)[:500]
        row['next_retry_at'] = (datetime.now(timezone.utc) + timedelta(seconds=BACKOFF_SECONDS[
            min(int(row.get('attempts') or 0), len(BACKOFF_SECONDS) - 1)])).isoformat()
        data['videos'][video_id] = row
        _STORE.save(data)
