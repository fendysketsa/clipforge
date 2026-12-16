"""Facebook-only durable schedule. No fake engagement and no catch-up bursts."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from facebook_education import SERIES
import facebook_stories as stories
import facebook_storytelling as storytelling
import hashlib
import os
import re

VERSION = 1
ZONE = ZoneInfo('Asia/Jakarta')
STORY_INTERVAL_HOURS = 3
STORIES_PER_DAY = 8
MIN_REEL_GAP_MINUTES = 180


def _reel_times():
    raw=os.environ.get('FACEBOOK_REEL_TIMES','10:00,14:30,19:00')
    return sorted(item.strip() for item in raw.split(',') if item.strip())


REEL_TIMES = _reel_times()
DEFAULTS = dict(enabled=True, weekly_posts=7*len(REEL_TIMES), weekly_stories=56,
                timezone='Asia/Jakarta', reel_times=REEL_TIMES,
                story_time='15:00', extra_story_enabled=True, extra_story_time='21:30')
ACTIVE = {'reserved', 'rendering', 'qc', 'qc_wait', 'ready', 'queued', 'running', 'needs_review'}
CLOCK = re.compile(r'^([01]?\d|2[0-3]):[0-5]\d$')
MIN_STORY_GAP_SECONDS = 3 * 3600


def local_now(current=None):
    return (current or datetime.now(timezone.utc)).astimezone(ZONE)


def _clock(value, label):
    if not isinstance(value,str) or not CLOCK.fullmatch(value):
        raise ValueError(f'Jam {label} Facebook tidak valid; publikasi ditahan.')
    return value


def _minutes(clock):
    hour,minute = map(int,clock.split(':'))
    return hour*60+minute


def config(saved=None):
    saved=saved or {}
    if not isinstance(saved,dict) or type(saved.get('enabled',True)) is not bool:
        raise ValueError('Pengaturan otomasi Facebook tidak valid; publikasi ditahan.')
    # New studios start with the character-led topic renderer, not the legacy
    # file/folder board. An operator's persisted choice still wins.
    trends_enabled=saved.get('trends_enabled',os.environ.get('FACEBOOK_TRENDS_ENABLED','false').lower()=='true')
    render_style=saved.get('render_style',os.environ.get('FACEBOOK_STORY_RENDER_STYLE','cinematic_3d'))
    long_story_enabled=saved.get('long_story_enabled',os.environ.get('FACEBOOK_CINEMATIC_LONG_STORY_ENABLED','true').lower()=='true')
    if type(trends_enabled) is not bool or type(long_story_enabled) is not bool or render_style not in {'cinematic_3d','animated_2d'}:
        raise ValueError('Pengaturan tren atau renderer Facebook tidak valid.')
    series=stories.SERIES_KEY if trends_enabled else saved.get('series',stories.SERIES_KEY)
    if not isinstance(series,str) or series not in set(SERIES)|{stories.SERIES_KEY}:
        raise ValueError('Seri otomasi Facebook tidak valid; publikasi ditahan.')
    reel_times=DEFAULTS['reel_times']
    if (not 3<=len(reel_times)<=5 or len(set(reel_times))!=len(reel_times)
            or any(not CLOCK.fullmatch(item) for item in reel_times)):
        raise ValueError('Jadwal Reel Facebook harus 3-5 jam unik yang valid; publikasi ditahan.')
    if any(_minutes(later)-_minutes(earlier)<MIN_REEL_GAP_MINUTES
           for earlier,later in zip(reel_times,reel_times[1:])):
        raise ValueError('Jeda antar Reel Facebook minimal tiga jam; publikasi ditahan.')
    story_time=_clock(saved.get('story_time',DEFAULTS['story_time']),'Cerita')
    default_enabled=os.environ.get('FACEBOOK_EXTRA_DAILY_STORY_ENABLED','true').strip().casefold() in {'1','true','yes','on'}
    extra_enabled=saved.get('extra_story_enabled',default_enabled)
    if type(extra_enabled) is not bool:
        raise ValueError('Pengaturan Cerita harian tambahan tidak valid; publikasi ditahan.')
    env_clock=os.environ.get('FACEBOOK_EXTRA_DAILY_STORY_TIME','').strip()
    default_extra_time=env_clock if CLOCK.fullmatch(env_clock) else DEFAULTS['extra_story_time']
    extra_time=(_clock(saved['extra_story_time'],'Cerita tambahan') if 'extra_story_time' in saved
                else default_extra_time)
    if extra_enabled and abs(_minutes(story_time)-_minutes(extra_time))*60 < MIN_STORY_GAP_SECONDS:
        raise ValueError('Jeda Cerita harian kurang dari tiga jam; publikasi ditahan.')
    return {**DEFAULTS, 'enabled':saved.get('enabled',True), 'series':series, 'version':VERSION,
            'trends_enabled':trends_enabled,'render_style':render_style,
            'long_story_enabled':long_story_enabled,
            'story_time':story_time, 'extra_story_enabled':extra_enabled,
            'extra_story_time':extra_time, 'reel_times':reel_times,
            'weekly_posts':7*len(reel_times),
            'weekly_stories':STORIES_PER_DAY*7}


def week(current=None):
    day = local_now(current).date()
    start = day - timedelta(days=day.weekday())
    return start.isoformat(), (start+timedelta(days=6)).isoformat()


def bonus_plan(snapshot=None,uploads=(),current=None,*,destination_id='main'):
    """Prioritize the first real Reels, never equate uploads with a bonus award."""
    snapshot=snapshot or {};bonus=snapshot.get('bonus') or {}
    current=local_now(current)
    result=dict(state='unknown',priority=False,amount_usd=bonus.get('amount_usd'),
        required_reels=bonus.get('required_reels'),facebook_completed_reels=bonus.get('completed_reels'),
        minimum_duration_seconds=bonus.get('minimum_duration_seconds'),
        minimum_qualified_views=bonus.get('minimum_qualified_views'),
        minimum_reels_with_qualified_views=bonus.get('minimum_reels_with_qualified_views'),
        period_label=bonus.get('period_label'),checked_at=snapshot.get('checked_at'),
        locally_confirmed_reels=0,awarded=False,
        note='Bonus hanya tercapai setelah Facebook mengonfirmasi. Tayangan yang memenuhi syarat harus berasal dari penonton nyata.')
    if not snapshot.get('account_verified') or not bonus:return result
    if bonus.get('awarded') is True:return {**result,'state':'awarded','awarded':True}
    try:
        checked=datetime.fromisoformat(snapshot['checked_at'])
        if not 0<=(current-checked).total_seconds()<=86400:return {**result,'state':'refresh_required'}
        months={'jan':1,'feb':2,'mar':3,'apr':4,'mei':5,'jun':6,'jul':7,'agu':8,'ags':8,'sep':9,'okt':10,'nov':11,'des':12}
        raw_label=bonus.get('period_label') or ''
        label=raw_label.split('·',1)[0].strip()
        bonus_zone=ZoneInfo('America/Los_Angeles') if re.search(r'\bPT\b',raw_label) else ZONE
        match=re.fullmatch(r'(\d{1,2})\s+([A-Za-z]+)\s*[-–]\s*(\d{1,2})\s+([A-Za-z]+)',label.strip())
        if not match:return {**result,'state':'refresh_required'}
        start_month,end_month=months[match[2].casefold()[:3]],months[match[4].casefold()[:3]]
        year=checked.astimezone(bonus_zone).year
        start_year=year-1 if start_month>end_month and checked.astimezone(bonus_zone).month<=end_month else year
        start=datetime(start_year,start_month,int(match[1]),tzinfo=bonus_zone)
        end=datetime(start_year+(end_month<start_month),end_month,int(match[3]),tzinfo=bonus_zone)+timedelta(days=1)
        if not start<=current<end:return {**result,'state':'outside_period'}
        required=bonus['required_reels'];minimum=bonus['minimum_duration_seconds']
        if type(required) is not int or not 1<=required<=10 or type(minimum) is not int or minimum<=0:return result
        historical_max=storytelling.LEGACY_PROFILE['max_seconds']
        if minimum>historical_max:return {**result,'state':'duration_not_supported'}
        confirmed=0
        for row in uploads:
            if row.get('destination_id','main')!=destination_id:continue
            length=row.get('duration_seconds')
            if (row.get('kind','reel')=='reel' and row.get('upload_confirmed') is True and row.get('video_url')
                    and type(length) in (int,float) and minimum<=length<=historical_max
                    and start<=datetime.fromisoformat(row['created_at'])<end):
                confirmed+=1
        native=bonus.get('completed_reels')
        if type(native) is not int or native<0:return result
        remaining=max(0,required-max(native,confirmed))
        if remaining and minimum>storytelling.PROFILE['target_seconds']:
            return {**result,'locally_confirmed_reels':confirmed,'remaining_reels_to_publish':remaining,
                    'state':'duration_not_supported'}
        return {**result,'locally_confirmed_reels':confirmed,'remaining_reels_to_publish':remaining,
                'state':'produce_reels' if remaining else 'await_facebook_confirmation','priority':remaining>0}
    except (ValueError,TypeError,KeyError,OverflowError):return result


def story_clocks(settings, *, bonus_priority=False):
    """Facebook Stories publish one real update every three hours from the configured anchor."""
    if bonus_priority:return []
    base=_minutes(settings['story_time'])
    return [f'{((base+STORY_INTERVAL_HOURS*60*index)//60)%24:02d}:{(base+STORY_INTERVAL_HOURS*60*index)%60:02d}'
            for index in range(STORIES_PER_DAY)]


def slots(current=None, settings=None, *, bonus_priority=False):
    """Only today's slots are eligible: missed days never become a posting flood."""
    current = local_now(current)
    settings = config(settings)
    day = current.date()
    start, end = week(current)
    rows = []
    # Operator policy: three to five Reels per day (FACEBOOK_REEL_TIMES),
    # spaced at least three hours apart. Stories publish one real update every
    # three hours so the story lane stays continuously fed between Reel drops.
    # Bonus Reels suppress the story lane as well.
    for kind,times in [('reel', settings['reel_times']),
                       ('story', story_clocks(settings,bonus_priority=bonus_priority))]:
        for position,clock in enumerate(times):
            hour,minute = map(int,clock.split(':'))
            due = datetime.combine(day,datetime.min.time(),ZONE).replace(hour=hour,minute=minute)
            key = f'{day.isoformat()}:{kind}:{position}'
            rows.append(dict(key=key, kind=kind, due_at=due.isoformat(), day=day.isoformat(),
                week_start=start, week_end=end, due=due<=current,
                content_seed=hashlib.sha256(key.encode()).hexdigest()))
    return sorted(rows,key=lambda row:row['due_at'])


def eligible(current, settings, runs, uploads, monetization=None, *, blocked_kinds=(),destination_id='main'):
    settings = config(settings)
    if not settings['enabled']:
        return None
    current = local_now(current)
    # All platforms share a browser, but this bound also spaces Facebook slots.
    for upload in uploads:
        value = upload.get('created_at')
        if value:
            age = (current-datetime.fromisoformat(value)).total_seconds()
            if 0<=age<3*3600:
                return None
    if any(row.get('status') in ACTIVE-{'qc_wait','needs_review'} for row in runs.values()):
        return None
    # An uncertain Story retains its upload identity and holds the Story lane;
    # independent Reel slots may continue without replaying that submission.
    held_kinds=set(blocked_kinds)|{row.get('kind','reel') for row in runs.values()
        if row.get('status') in {'qc_wait','needs_review'} and row.get('destination_id','main')==destination_id}
    for slot in slots(current,settings,bonus_priority=bonus_plan(monetization,uploads,current,destination_id=destination_id)['priority']):
        if slot['due'] and slot['key'] not in runs and slot['kind'] not in held_kinds:
            return slot
    return None


def snapshot(settings, runs, uploads, activity=None, current=None, monetization=None):
    settings = config(settings)
    start,end = week(current)
    relevant = [row for row in runs.values() if row.get('week_start')==start]
    counts = {kind:sum(row.get('upload_confirmed') is True and bool(row.get('video_url')) and row.get('kind','reel')==kind
                      and start <= local_now(datetime.fromisoformat(row['created_at'])).date().isoformat() <= end
                      for row in uploads) for kind in ('reel','story')}
    pending = sorted([row for row in runs.values() if row.get('status') in ACTIVE],key=lambda r:r.get('created_at',''))
    bonus=bonus_plan(monetization,uploads,current)
    upcoming = [row for row in slots(current,settings,bonus_priority=bonus['priority']) if row['key'] not in runs]
    return dict(version=VERSION, config=settings, week_start=start, week_end=end,
                runtime_state='paused' if not settings['enabled'] else 'working' if pending else 'waiting',
                confirmed_posts=counts['reel'], confirmed_stories=counts['story'],
                produced=sum(bool(row.get('rendered_at')) for row in relevant),
                active=pending[0] if pending else None,
                runs=sorted(relevant,key=lambda r:r.get('created_at',''),reverse=True)[:30],
                next_slot=upcoming[0] if upcoming else None, activity=activity,bonus_priority=bonus,
                plan_note=(f'Rencana Senin–Minggu: {settings["weekly_posts"]} Reel dan '
                           f'{settings["weekly_stories"]} cerita. Slot terlewat tidak ditumpuk. '
                           'Hasil terkonfirmasi dihitung terpisah dari kredit tugas Facebook.'))
