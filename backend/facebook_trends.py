"""Dated Indonesian discovery signals for original Facebook fiction."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import re
import threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from failed_upload_cleanup import write_json

VERSION = 1
REFRESH_HOURS = 6
MAX_AGE_HOURS = 24
LOCK = threading.Lock()
OFF_TOPIC = re.compile(r'\b(politik|pemilu|pilkada|presiden|menteri|jokowi|prabowo|korupsi|perang|bencana)\b',re.I)
THEMES = {
    'digital_life': dict(label='Kehidupan digital dan teknologi sehari-hari',genre='comedy',
        pattern=r'\b(WhatsApp|chatbot|kecerdasan buatan|teknologi|aplikasi|AI|gawai)\b',
        angle='Komedi fiksi kehidupan digital dan kerja: salah kirim chat, kebiasaan aplikasi, atau salah paham teknologi. Tidak mengarang berita atau tips faktual.'),
    'horror': dict(label='Misteri dan horor atmosferik Indonesia', genre='horror',
        pattern=r'\b(horor|horror|hantu|misteri|mistis|angker|urban legend)\b',
        angle='Misteri fiksi dengan petunjuk visual, ketegangan tanpa gore, dan pengungkapan tuntas.'),
    'nostalgia': dict(label='Nostalgia dan kenangan keluarga', genre='family',
        pattern=r'\b(nostalgia|masa kecil|masa lalu|kenangan|kilas balik|90.?an|2000.?an|jadul)\b',
        angle='Cerita fiksi kenangan keluarga Indonesia, benda lama yang bermakna, dan perubahan hubungan.'),
    'comedy': dict(label='Humor situasi sehari-hari', genre='comedy',
        pattern=r'\b(komedi|humor|lucu|sketsa|salah paham)\b',
        angle='Komedi fiksi dengan salah paham yang masuk akal dan payoff visual yang jelas.'),
}
FEEDS = [
    ('google_trends_id', 'https://trends.google.com/trending/rss?geo=ID'),
    *[(f'news_{key}', 'https://news.google.com/rss/search?' + urlencode(dict(
        q=query+' when:7d', hl='id', gl='ID', ceid='ID:id')))
      for key,query in [('horror','cerita horor misteri Indonesia'),
                        ('nostalgia','nostalgia masa kecil Indonesia'),
                        ('comedy','komedi situasi Indonesia viral')]],
    ('news_digital_life','https://news.google.com/rss/search?'+urlencode(dict(
        q='teknologi aplikasi AI WhatsApp Indonesia when:7d',hl='id',gl='ID',ceid='ID:id'))),
]


def parse_feed(payload, source, checked):
    root = ET.fromstring(payload)
    rows = []
    for item in root.findall('./channel/item')[:50]:
        title = ' '.join((item.findtext('title') or '').split())[:240]
        if OFF_TOPIC.search(title):
            continue
        try:
            published = parsedate_to_datetime(item.findtext('pubDate') or '')
            if published.tzinfo is None:
                continue
        except (ValueError, TypeError):
            continue
        if not timedelta(0) <= checked-published <= timedelta(days=7):
            continue
        link = item.findtext('link') or ''
        if not link.startswith('https://'):
            continue
        for key,theme in THEMES.items():
            if re.search(theme['pattern'], title, re.I):
                rows.append(dict(theme=key, source=source, title=title, url=link,
                    published_at=published.isoformat()))
    return rows


def collect(current=None):
    checked = current or datetime.now(timezone.utc)
    evidence, failures = [], []
    for source,url in FEEDS:
        try:
            request = Request(url, headers={'User-Agent':'ClipForge-Facebook-Trends/1.0'})
            with urlopen(request, timeout=8) as response:
                payload = response.read(1024*1024+1)
            if len(payload)>1024*1024:
                raise ValueError('Feed too large')
            evidence.extend(parse_feed(payload,source,checked))
        except (OSError, ValueError, ET.ParseError):
            failures.append(source)
    unique = {row['url']:row for row in evidence}
    rows = list(unique.values())
    themes = []
    for key,theme in THEMES.items():
        matches = [row for row in rows if row['theme']==key]
        if matches:
            # A discovery score expresses fresh coverage, never predicted views.
            score = sum(1/(1+(checked-datetime.fromisoformat(row['published_at'])).total_seconds()/86400)
                        for row in matches)
            themes.append(dict(key=key, label=theme['label'], genre=theme['genre'],
                angle=theme['angle'], score=round(score,3), evidence_count=len(matches)))
    return dict(version=VERSION, checked_at=checked.isoformat(),
        state='ready' if themes else 'unavailable', themes=sorted(themes,key=lambda x:x['score'],reverse=True),
        evidence=rows[:100], unavailable_sources=failures,
        basis='Indonesian search and news discovery signals', facebook_performance_verified=False)


def refresh(path, current=None, *, force=False):
    checked = current or datetime.now(timezone.utc)
    with LOCK:
        previous = {}
        try:
            previous = json.loads(Path(path).read_text())
            age = checked-datetime.fromisoformat(previous['checked_at'])
            if not force and timedelta(0)<=age<timedelta(hours=REFRESH_HOURS):
                return previous
        except (OSError, ValueError, KeyError, TypeError):
            pass
        snapshot = collect(checked)
        write_json(Path(path),snapshot)
        return snapshot


def choose(seed, history, snapshot, config, current=None, *, render_style='animated_2d',allowed_themes=None):
    import facebook_story_catalogue as fiction
    checked = current or datetime.now(timezone.utc)
    try:
        age = checked-datetime.fromisoformat(snapshot['checked_at'])
        if not timedelta(0)<=age<=timedelta(hours=MAX_AGE_HOURS):
            raise ValueError('Sinyal tren perlu diperbarui.')
        themes = snapshot['themes']
        if allowed_themes is not None:
            themes=[row for row in themes if row['key'] in allowed_themes]
        if snapshot.get('state')!='ready' or not themes:
            raise ValueError('Sumber tren belum memberi tema yang dapat diproduksi.')
    except (KeyError, TypeError) as exc:
        raise ValueError('Bukti tren belum tersedia.') from exc
    recent = [(row.get('editorial') or {}).get('trend',{}).get('theme') for row in history[-2:]]
    ranked = sorted(themes, key=lambda row:row['score']/(1+recent.count(row['key'])*2), reverse=True)
    selected = ranked[0]
    # The director receives an abstract theme. Headlines and existing stories
    # stay in the discovery evidence and never become a rewritten script.
    context = dict(theme=selected['key'],genre=selected['genre'],angle=selected['angle'])
    if render_style=='animated_2d':
        import facebook_stories as stories
        import facebook_production as production
        context['visual_constraints']=dict(actors='1-2 manusia, satu lokasi dan waktu',
            props=list(stories.VISUAL_PROPS[1:]),actions=list(production.ACTIONS),
            format='Animasi pendek 30-55 detik dengan satu properti utama dan aksi konkret.')
    brief = fiction.generate(seed, history, config, trend_context=context)
    proof = [row for row in snapshot['evidence'] if row['theme']==selected['key']][:5]
    brief['editorial']['trend'] = dict(version=VERSION, theme=selected['key'],
        checked_at=snapshot['checked_at'], evidence=proof, basis=snapshot['basis'],
        facebook_performance_verified=False)
    return brief
