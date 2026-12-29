"""Bounded recovery decisions. Never approve QC or erase a Post checkpoint."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import math

QC_DELAYS=(300,900,3600,21600)
MAX_GENERATION_ATTEMPTS=3
MAX_QC_ATTEMPTS=len(QC_DELAYS)+1
VERSION=1
UNRESOLVED_STORY_AGE_SECONDS=6*3600


def generation_terminal(row):
    return row.get('status') == 'dropped' or (
        row.get('status') == 'failed' and (
            row.get('recovery_action') == 'qc_retry_exhausted'
            or (row.get('attempts') or 0) >= MAX_GENERATION_ATTEMPTS))


def post_evidence(row):
    return any(row.get(key) for key in ('submission_started', 'submission_accepted', 'upload_confirmed',
                                        'video_url', 'remote_story_url', 'candidate_video_urls'))


def retry_after_seconds(headers):
    raw=(headers or {}).get('Retry-After','')
    try:
        value=float(raw)
    except (TypeError,ValueError):
        try:value=(parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds()
        except (TypeError,ValueError,OverflowError):return 0
    return min(86400,max(0,int(value))) if math.isfinite(value) else 0


def qc_wait_changes(row,record,current=None):
    current=current or datetime.now(timezone.utc)
    count=max(1,int(row.get('qc_attempts',1)))
    delay=max(QC_DELAYS[min(count-1,len(QC_DELAYS)-1)],record.get('retry_after_seconds',0))
    return dict(next_qc_at=(current+timedelta(seconds=delay)).isoformat(),
        recovery_action='retry_qc_with_backoff',recovery_version=VERSION)


def qc_due(row,current=None):
    current=current or datetime.now(timezone.utc)
    value=row.get('next_qc_at')
    try:
        # Legacy rows are checked once after a ten-minute quiet period.
        due=datetime.fromisoformat(value) if value else datetime.fromisoformat(row['last_qc_at'])+timedelta(seconds=600)
        return current>=due
    except (ValueError,TypeError,KeyError):return not value


def close_unresolved_story(row,current=None):
    """Close a submitted Story whose remote identity cannot ever be proven.

    This is a local terminal disposition only. It never approves QC, deletes a
    Post, asserts a remote outcome, or authorizes sending the same file again.
    """
    current=current or datetime.now(timezone.utc)
    if (row.get('kind')!='story' or row.get('status')!='needs_review'
            or row.get('upload_confirmed') is not False or row.get('submission_started') is not True
            or row.get('video_url') or row.get('remote_story_url') or row.get('candidate_video_urls')):
        return None
    if row.get('recovery_status')=='skipped' or (
            row.get('recovery_version')==VERSION and row.get('recovery_action')=='UNRESOLVED_STORY_CLOSED'):
        return None
    try:
        stamp=datetime.fromisoformat(str(row.get('finished_at') or row.get('created_at') or ''))
        if stamp.tzinfo is None:stamp=stamp.replace(tzinfo=timezone.utc)
        if not row.get('last_reconcile_at') or (current-stamp).total_seconds()<UNRESOLVED_STORY_AGE_SECONDS:
            return None
        last=datetime.fromisoformat(str(row['last_reconcile_at']))
        if last.tzinfo is None:last=last.replace(tzinfo=timezone.utc)
        if last>current:return None
    except (ValueError,TypeError,KeyError):return None
    return dict(version=VERSION,decision='UNRESOLVED_STORY_CLOSED',
        reason='story_submitted_remote_identity_unproven',remote_action='none',
        upload_allowed=False,remote_outcome='unconfirmed')


def upload_plan(row,current=None):
    current=current or datetime.now(timezone.utc)
    if row.get('status') not in {'failed','needs_review'} or row.get('upload_confirmed'):
        return 'none'
    if row.get('recovery_status')=='skipped':
        return 'none'
    if row.get('status')=='needs_review' or post_evidence(row):
        return 'verify_remote'
    if row.get('submission_started') is not False:return 'inspect_failure'
    if row.get('recovery_status')=='skipped':return 'none'
    message=str(row.get('message') or '').casefold()
    audience=row.get('kind')=='story' and 'audiens publik story belum terbukti' in message
    if audience:
        try:
            if (current-datetime.fromisoformat(row['created_at'])).total_seconds()>=86400:
                return 'skip_expired_story'
        except (ValueError,TypeError,KeyError):pass
        return 'wait_story_audience'
    if row.get('attempts',1)>=3:return 'retry_exhausted'
    if any(word in message for word in ('timeout','timed out','err_address_unreachable','err_connection','koneksi','network')):
        return 'retry_transfer'
    return 'inspect_failure'
