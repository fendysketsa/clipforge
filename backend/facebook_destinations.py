"""Durable Facebook destinations and reservation rotation; no inferred ownership."""
from copy import deepcopy
import re
from urllib.parse import parse_qs,urlparse

MAIN='main'
THEMES={'horror','nostalgia','comedy','digital_life'}


def canonical_profile_url(value):
    parsed=urlparse(value)
    if parsed.scheme!='https' or parsed.hostname not in {'www.facebook.com','facebook.com'} or parsed.username or parsed.password:
        raise ValueError('Gunakan URL profil Facebook resmi.')
    identifier=(parse_qs(parsed.query).get('id') or [''])[0]
    if parsed.path.rstrip('/')=='/profile.php' and re.fullmatch(r'\d{5,32}',identifier):
        return f'https://www.facebook.com/profile.php?id={identifier}'
    if re.fullmatch(r'/[A-Za-z0-9.]+/?',parsed.path) and parsed.path.strip('/') not in {'me','reels','pages','login'}:
        return 'https://www.facebook.com/'+parsed.path.strip('/')+'/'
    raise ValueError('URL tujuan harus menunjuk satu profil atau Page.')


def targets(data):
    session=data.get('session') or {}
    owner=session.get('verified_profile_id') or session.get('profile_id') or ''
    main=dict(id=MAIN,label='Profil utama',kind='profile',profile_id=owner,owner_id=owner,
        profile_url=session.get('profile_url'),switch_label=session.get('profile_name'),
        verified=bool(owner and session.get('account_verified')),enabled=True,
        theme_keys=['horror','nostalgia'],niche='Cerita horor dan nostalgia keluarga')
    rows={MAIN:main}
    for key,row in (data.get('destinations') or {}).items():
        if key==MAIN:continue
        item=deepcopy(row);item['id']=key
        item['verified']=bool(item.get('verified') and item.get('owner_id')==owner
                              and re.fullmatch(r'\d{5,32}',str(item.get('profile_id') or '')))
        rows[key]=item
    return rows


def destination(data,identifier=MAIN,*,ready=False):
    row=targets(data).get(identifier)
    if not row:raise ValueError('Tujuan Facebook tidak dikenal.')
    if ready and (not row.get('enabled') or not row.get('verified')):
        raise ValueError('Tujuan Facebook belum aktif dan terverifikasi.')
    return row


def choose(data,identifier=None):
    if identifier and identifier!='auto':return destination(data,identifier,ready=identifier!=MAIN)
    if not (data.get('destination_rotation') or {}).get('enabled'):
        return destination(data,MAIN)
    available=[row for row in targets(data).values() if row.get('enabled')]
    if not available:raise ValueError('Belum ada tujuan Facebook terverifikasi.')
    last=(data.get('destination_rotation') or {}).get('last_reserved_id')
    keys=[row['id'] for row in available]
    selected=available[(keys.index(last)+1)%len(keys)] if last in keys else available[0]
    if not selected.get('verified'):raise ValueError('Giliran tujuan belum terverifikasi; tidak dialihkan ke akun lain.')
    return selected


def reserve(data,row,target):
    """Call under the workspace lock, only after a new plan is accepted."""
    row.update(destination_id=target['id'],destination_label=target['label'],
        destination_profile_id=target['profile_id'])
    rotation=data.setdefault('destination_rotation',{})
    rotation['last_reserved_id']=target['id']
    rotation['reservations']=int(rotation.get('reservations',0))+1
    row['destination_sequence']=rotation['reservations']


def row_destination(data,row,*,ready=False):
    target=destination(data,row.get('destination_id',MAIN),ready=ready)
    bound=row.get('destination_profile_id') or row.get('profile_id')
    if bound and bound!=target['profile_id']:
        raise ValueError('Identitas tujuan berubah; permintaan lama ditahan.')
    return target


def status(data):
    rows=list(targets(data).values())
    try:next_target=choose(data)['id']
    except ValueError:next_target=None
    return dict(version=1,rotation_enabled=bool((data.get('destination_rotation') or {}).get('enabled')),
        next_destination_id=next_target,targets=rows)


def account_snapshot(data,identifier):
    return ((data.get('monetization') if identifier==MAIN else
             (data.get('destinations') or {}).get(identifier,{}).get('monetization')) or {})
