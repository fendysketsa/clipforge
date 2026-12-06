from collections import Counter
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import api

WIB = ZoneInfo('Asia/Jakarta')
NOW = datetime(2099, 1, 1, 17, tzinfo=timezone.utc)  # Jan 2, 00:00 WIB.


@pytest.fixture(autouse=True)
def policy(monkeypatch):
    for key,value in {'YOUTUBE_SHORT_SCHEDULE_DAILY_LIMIT':'7','YOUTUBE_PUBLIC_DAILY_LIMIT':'9',
        'YOUTUBE_PUBLIC_MIN_GAP_HOURS':'1','YOUTUBE_CHANNEL_RECOVERY_MODE':'false',
        'YOUTUBE_SHORT_PUBLISH_SLOTS':'07:00,09:15,11:30,13:45,16:00,18:15,20:30',
        'YOUTUBE_LONG_PUBLISH_SLOTS':'05:00,23:00','YOUTUBE_PUBLISH_TIMEZONE':'Asia/Jakarta',
        'YOUTUBE_PUBLIC_PAUSE_UNTIL':'','YOUTUBE_SCHEDULE_MIN_LEAD_MINUTES':'30',
        'YOUTUBE_CRON_BUFFER_ENABLED':'true'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.setattr(api,'youtube_recent_publication_times',lambda **k:[])


def row(index, hour, **changes):
    moment = datetime(2099,1,2,int(hour),int(round((hour % 1) * 60)),tzinfo=WIB)
    values=dict(id=f'u{index}',source_job_id=f'j{index}',clip_url=f'/clip{index}.mp4',clip_name='clip_01.mp4',title='Clip',
        status='completed',created_at=NOW.isoformat(),updated_at=NOW.isoformat(),visibility='public',upload_confirmed=True,
        publish_at=moment.isoformat(),video_url=f'https://www.youtube.com/watch?v=video{index:06}',
        clip_sha256=f'hash-{index}',source_video_url=f'https://www.youtube.com/watch?v=source{index:05}')
    values.update(changes)
    return api.YouTubeUploadJob(**values)


def test_seventeen_shorts_produce_a_seven_seven_three_publication_queue():
    reserved=set();shorts=[]
    for _ in range(17):
        slot=api.youtube_next_publish_slot(long_form=False,now=NOW,reserved=reserved,short_reserved=shorts)
        reserved.add(slot);shorts.append(slot)
    assert sorted(Counter(when.astimezone(WIB).date() for when in shorts).values()) == [3,7,7]
    assert len(set(shorts))==17


def test_completed_and_future_shorts_on_the_same_wib_date_share_seven_slots(monkeypatch):
    uploads=[row(i,hour) for i,hour in enumerate([7,9,11,13,15,17,19])]
    uploads[0].publish_at=None
    uploads[0].finished_at=datetime(2099,1,2,7,tzinfo=WIB).isoformat()
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    slot=api.youtube_next_publish_slot(long_form=False,now=NOW+timedelta(hours=9))
    assert slot.astimezone(WIB).date().isoformat()=='2099-01-03'


def test_two_longs_do_not_consume_the_five_short_slots(monkeypatch):
    uploads=[row(50,5,clip_name='resume_cerita_1.mp4'),row(51,23,cron_daily_lane='long')]
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    assert len(api.youtube_short_publication_times([]))==0
    assert api.youtube_next_publish_slot(long_form=False,now=NOW).astimezone(WIB).hour==7


def test_alias_records_for_one_remote_video_reserve_one_slot(monkeypatch):
    original=row(0,7)
    alias=original.model_copy(update={'id':'alias','source_job_id':'copy'})
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in [original,alias]})
    assert len(api.youtube_short_publication_times([api.parsed_datetime(original.publish_at)]))==1
    assert api.youtube_short_publication_times([api.parsed_datetime(original.publish_at)],exclude_upload_ids={original.id})==[]


def test_failed_remote_save_remains_reserved_but_private_and_dry_run_do_not(monkeypatch):
    uploads=[row(0,7,status='failed'),row(1,10,visibility='private'),row(2,13,dry_run=True)]
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    assert len(api.youtube_short_publication_times([]))==1


def test_a_source_cannot_fill_two_short_slots_on_the_same_date(monkeypatch):
    original=row(0,7)
    monkeypatch.setattr(api,'youtube_uploads',{original.id:original})
    slot=api.youtube_next_publish_slot(long_form=False,now=NOW,source_url=original.source_video_url)
    assert slot.astimezone(WIB).date().isoformat()=='2099-01-03'
    assert 'Sumber' in api.youtube_short_schedule_issue(api.parsed_datetime(original.publish_at),source_url=original.source_video_url)


def test_reconcile_moves_only_the_eighth_short_and_keeps_remote_identity_and_longs(monkeypatch):
    uploads=[row(i,hour) for i,hour in enumerate([0,2.5,5,7.5,10,12.5,15,17.5])]
    long=row(99,23,clip_name='resume_cerita_1.mp4')
    uploads.append(long)
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    monkeypatch.setattr(api,'scheduled_auto_viral_job_ids',lambda:{r.source_job_id for r in uploads})
    queued=[]
    monkeypatch.setattr(api,'queue_youtube_upload_jobs',lambda rows:queued.extend(rows))
    changed=api.reconcile_youtube_cron_schedules()
    assert [r.id for r in changed]==['u6','u7']
    assert [r.video_url for r in changed]==[uploads[6].video_url,uploads[7].video_url]
    assert all(api.parsed_datetime(r.publish_at).astimezone(WIB).date().isoformat()=='2099-01-03'
               or api.parsed_datetime(r.publish_at) > api.parsed_datetime(uploads[int(r.id[1:])].publish_at)
               for r in changed)
    assert api.youtube_uploads[long.id].publish_at==long.publish_at
    assert len(queued)==len(changed) and all(api.YOUTUBE_RESTART_VERIFY_MARKER in row.logs for row in queued)


def test_an_explicit_eight_short_plan_is_rejected_before_any_mutation(monkeypatch):
    uploads=[row(i,hour) for i,hour in enumerate([7,9,11,13,15,17,19,21])]
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    monkeypatch.setattr(api,'scheduled_auto_viral_job_ids',lambda:{r.source_job_id for r in uploads})
    with pytest.raises(api.HTTPException,match='') as error:
        api.reconcile_youtube_cron_schedules({r.id:r.publish_at for r in uploads})
    assert error.value.status_code==409
    assert all(r.status=='completed' for r in api.youtube_uploads.values())


def test_identical_files_on_distinct_remote_ids_require_review_and_are_not_rescheduled(monkeypatch):
    uploads=[row(0,7),row(1,10,clip_sha256='hash-0')]
    monkeypatch.setattr(api,'youtube_uploads',{r.id:r for r in uploads})
    monkeypatch.setattr(api,'scheduled_auto_viral_job_ids',lambda:{r.source_job_id for r in uploads})
    with pytest.raises(api.HTTPException) as error:api.reconcile_youtube_cron_schedules()
    assert 'duplikat' in error.value.detail
    assert all(r.status=='completed' for r in api.youtube_uploads.values())


def test_daily_limit_cannot_be_configured_above_seven(monkeypatch):
    monkeypatch.setenv('YOUTUBE_SHORT_SCHEDULE_DAILY_LIMIT','999')
    assert api.youtube_short_schedule_daily_limit()==7


@pytest.mark.parametrize('terminal', ['deleted', 'old_deleted_log', 'released', 'archived', 'claim', 'budget'])
def test_schedule_reconcile_cannot_revive_terminal_remote_records(monkeypatch, terminal):
    stale = row(0, 7, status='failed', upload_confirmed=False,
        logs=['CRON_SCHEDULE_RECONCILE: old attempt', api.YOUTUBE_RESTART_VERIFY_MARKER])
    if terminal == 'deleted': stale.error = 'Studio reports VIDEO_STATUS_DELETED.'
    if terminal == 'old_deleted_log':
        stale.logs += ['USER_ERROR: VIDEO_STATUS_DELETED']
        stale.error = 'Locator.wait_for: Timeout 30000ms exceeded'
    if terminal == 'released': stale.logs += [api.YOUTUBE_RESTART_VERIFY_ABSENT_MARKER]
    if terminal == 'archived': stale.attention_archived_at = NOW.isoformat()
    if terminal == 'claim': stale.logs += ['CLAIMED_UPLOAD_ABORTED: claim']
    if terminal == 'budget': stale.schedule_recovery_attempted = True
    monkeypatch.setattr(api, 'youtube_uploads', {stale.id: stale})
    monkeypatch.setattr(api, 'scheduled_auto_viral_job_ids', lambda: {stale.source_job_id})
    monkeypatch.setattr(api, 'queue_youtube_upload_jobs', lambda _: pytest.fail('Terminal video was requeued'))
    before = stale.model_dump()
    assert api.reconcile_youtube_cron_schedules() == []
    assert api.youtube_uploads[stale.id].model_dump() == before


def test_schedule_metadata_recovery_has_one_durable_retry_even_after_error_changes(monkeypatch):
    stale = row(0, 7, status='failed', upload_confirmed=False,
        logs=['CRON_SCHEDULE_RECONCILE: previous attempt'], error='Date picker timed out')
    monkeypatch.setattr(api, 'youtube_uploads', {stale.id: stale})
    monkeypatch.setattr(api, 'scheduled_auto_viral_job_ids', lambda: {stale.source_job_id})
    queued = []
    monkeypatch.setattr(api, 'queue_youtube_upload_jobs', lambda rows: queued.extend(rows))
    assert [r.id for r in api.reconcile_youtube_cron_schedules()] == [stale.id]
    restored = api.YouTubeUploadJob.model_validate_json(api.youtube_uploads[stale.id].model_dump_json())
    assert restored.schedule_recovery_attempted
    restored.status = 'failed'
    restored.error = 'Another transient timeout'
    restored.logs = ['CRON_SCHEDULE_RECONCILE: retained while older logs were truncated']
    api.youtube_uploads[restored.id] = restored
    assert api.reconcile_youtube_cron_schedules() == []
    assert len(queued) == 1
    assert restored.video_url == stale.video_url
    assert api.parsed_datetime(restored.publish_at) == api.parsed_datetime(stale.publish_at)


def test_deleted_checkpoint_loaded_in_queue_stops_before_browser_launch(monkeypatch):
    stale = row(0, 7, status='queued', upload_confirmed=False,
        logs=['USER_ERROR: VIDEO_STATUS_DELETED', api.YOUTUBE_RESTART_VERIFY_MARKER])
    monkeypatch.setattr(api, 'youtube_uploads', {stale.id: stale})
    monkeypatch.setattr(api, 'build_youtube_restart_verification_command', lambda _: pytest.fail('Browser launch attempted'))
    api.run_youtube_restart_verification(stale.id)
    held = api.youtube_uploads[stale.id]
    assert held.status == 'failed' and held.video_url == stale.video_url
    assert held.publish_at == stale.publish_at and not held.upload_confirmed
