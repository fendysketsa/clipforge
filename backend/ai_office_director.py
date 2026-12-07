"""Digital leader for the AI Office: sets strategy and publishes assignments.

The leader never renders, uploads, edits operator settings or fakes QC. It
observes the existing coordinator context, decides what the studio should
prioritise, and writes bounded, durable directives that the existing worker
owners execute. This preserves the single-owner rule.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os

VERSION = 1
HISTORY_LIMIT = 12
FOCUS_LIMIT = 8
TEXT_LIMIT = 240
PLATFORMS = ('facebook', 'youtube', 'tiktok')

DEFAULT_STRATEGY = {
    'version': VERSION,
    'name': 'Pimpinan Digital RYUUNDY',
    'role': 'Penentu arah studio dan pembagi arahan Kantor AI',
    'mission': ('Menumbuhkan literasi dan kebiasaan baik anak sekolah lewat cerita edukasi '
                'yang aman, orisinal, dan dekat dengan kehidupan sehari-hari.'),
    'focus': ['pendidikan_moral', 'kehidupan_sehari_hari', 'anak_sekolah'],
    'priority_platforms': list(PLATFORMS),
    'content_standard': [
        'Satu pesan moral yang jelas per video',
        'Tokoh dan naskah orisinal; tanpa footage atau musik pihak ketiga',
        'Bahasa ramah anak, contoh konkret, tanpa klaim atau janji hasil',
        'QC independen wajib lolos sebelum apa pun dikirim',
        'Identitas remote dicocokkan; Post tidak dikirim ulang',
        'Setelan operator, publication hold, dan jeda retry tetap dipertahankan',
    ],
    'audience': 'Anak sekolah dan keluarga',
    'model': 'supervised_existing_workers',
}


def validate_strategy(value):
    """Accept only bounded, explicitly known fields; fall back never invents evidence."""
    if not isinstance(value, dict):
        raise ValueError('Strategi pimpinan wajib berupa objek.')
    strategy = deepcopy(DEFAULT_STRATEGY)
    for key in ('name', 'role', 'mission', 'audience'):
        if key in value:
            text = value[key]
            if not isinstance(text, str) or not 3 <= len(text.strip()) <= TEXT_LIMIT:
                raise ValueError('Teks strategi tidak valid.')
            strategy[key] = text.strip()
    if 'focus' in value:
        focus = value['focus']
        if (not isinstance(focus, list) or not 1 <= len(focus) <= FOCUS_LIMIT
                or any(not isinstance(row, str) or not 2 <= len(row.strip()) <= 48 for row in focus)):
            raise ValueError('Fokus strategi tidak valid.')
        strategy['focus'] = [row.strip() for row in focus]
    if 'priority_platforms' in value:
        platforms = value['priority_platforms']
        if (not isinstance(platforms, list) or not 1 <= len(platforms) <= len(PLATFORMS)
                or any(row not in PLATFORMS for row in platforms) or len(set(platforms)) != len(platforms)):
            raise ValueError('Platform prioritas tidak valid.')
        strategy['priority_platforms'] = list(platforms)
    if 'content_standard' in value:
        standard = value['content_standard']
        if (not isinstance(standard, list) or not 1 <= len(standard) <= 12
                or any(not isinstance(row, str) or not 4 <= len(row.strip()) <= 160 for row in standard)):
            raise ValueError('Standar konten tidak valid.')
        strategy['content_standard'] = [row.strip() for row in standard]
    strategy['version'] = VERSION
    strategy['model'] = 'supervised_existing_workers'
    return strategy


# Loopra-style fail-closed permission classes, narrowed to this studio.
# Unknown actions always require an operator; only existing guarded owners may
# be woken automatically. This never grants a new capability to the director.
REPAIR_PERMISSIONS = {
    'cleanup_history': 'owner_wake',
    'recover_scheduled_uploads': 'owner_wake',
    'verify_upload': 'owner_wake',
    'retry_tiktok': 'owner_wake',
    'recover_facebook': 'owner_wake',
    'use_supported_cron': 'owner_wake',
    'worker_supervision': 'owner_wake',
    'restore_access': 'operator',
    'inspect_production': 'operator',
    'inspect_upload': 'operator',
}


def repair_permission(action) -> str:
    return REPAIR_PERMISSIONS.get(str(action or ''), 'operator')


# Loopra-style tool registry: an action may only reach a declared existing
# owner, with a bounded timeout. Unknown actions fail closed; the director
# still never renders, edits settings or publishes.
TOOL_SPECS = {
    'cleanup_history': dict(owner='process_autonomous_history_once', permission='owner_wake', timeout=120, read_only=False),
    'recover_scheduled_uploads': dict(owner='queue_missing_scheduled_uploads_once', permission='owner_wake', timeout=120, read_only=False),
    'verify_upload': dict(owner='upload_attention_service.wakeup.set', permission='owner_wake', timeout=120, read_only=False),
    'retry_tiktok': dict(owner='tiktok_retry_sweeper_wakeup.set', permission='owner_wake', timeout=120, read_only=False),
    'recover_facebook': dict(owner='request_facebook_recovery', permission='owner_wake', timeout=120, read_only=False),
    'use_supported_cron': dict(owner='auto_viral_scheduler_wakeup.set', permission='owner_wake', timeout=120, read_only=False),
    'review_quality': dict(owner='queue_review_long_qc_once', permission='owner_wake', timeout=120, read_only=False),
    'defer_manual_review': dict(owner='defer_job_for_manual_review', permission='owner_wake', timeout=120, read_only=False),
    'worker_supervision': dict(owner='office_owner_start', permission='owner_wake', timeout=120, read_only=False),
}


def tool_spec(action):
    return dict(TOOL_SPECS[str(action or '')]) if str(action or '') in TOOL_SPECS else None


def validate_tool_call(action) -> dict:
    spec = tool_spec(action)
    if not spec or spec['permission'] != 'owner_wake':
        raise ValueError('Aksi perbaikan tidak dikenal atau memerlukan operator.')
    return spec


def model_channel_snapshot() -> dict:
    """Read-only, key-free view of the already configured LLM channel."""
    base = (os.environ.get('TELEGRAM_AI_BASE_URL') or os.environ.get('FREELLMAPI_BASE_URL') or '').strip()
    model = (os.environ.get('TELEGRAM_AI_MODEL') or os.environ.get('FREELLMAPI_MODEL') or '').strip()
    key_present = bool(os.environ.get('OPENROUTER_API_KEY') or os.environ.get('FREELLMAPI_API_KEY'))
    return dict(version=1, channel='existing_env_channel', enabled=bool(base),
                base_url=base[:240], model=model[:120],
                api_key_configured=key_present, api_key_exposed=False,
                fail_closed=True, applies_to='worker_owned_llm_calls_only')


def goal_checklist(strategy, state):
    """Bounded, evidence-led Goal/Checklist from the current observation.

    Nothing here is a task or a publication permission: it is a readable plan
    of what the existing owners still need to resolve.
    """
    strategy = validate_strategy(strategy)
    rows = [row for row in (state or {}).get('incidents', ())
            if isinstance(row, dict) and row.get('state') != 'resolved']
    checklist = []
    for row in rows[:8]:
        action = row.get('action', '')
        checklist.append(dict(
            id=str(row.get('id', ''))[:180],
            department=str(row.get('department', ''))[:80],
            title=str(row.get('title', ''))[:180],
            action=str(action)[:80],
            permission=repair_permission(action),
            status='waiting_owner' if row.get('automatic') else 'needs_operator',
            evidence=dict(jobs=int((state or {}).get('jobs') or 0),
                          uploads=int((state or {}).get('uploads') or 0),
                          open_incidents=len(rows)),
        ))
    return dict(version=VERSION, basis='observed_incidents',
                goal=strategy['mission'], priority=list(strategy['priority_platforms']),
                steps=checklist, total=len(rows), bounded=True,
                completion='Blokir hanya ditutup setelah observasi berikutnya tidak lagi menampilkannya.')


def revision(strategy) -> str:
    payload = json.dumps(strategy, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


def build_directives(strategy, state, incidents=()):
    """Turn observation + strategy into bounded, explainable assignments.

    Each directive is a durable instruction to an existing department. It
    carries evidence from the same observation so the UI can distinguish an
    active assignment from one that is blocked by operator settings.
    """
    strategy = validate_strategy(strategy)
    rev = revision(strategy)
    facebook = state.get('facebook') or {}
    incident_actions = {row.get('action') for row in (incidents or ())}
    signals = dict(
        jobs=int(state.get('jobs') or 0),
        quality=int(state.get('quality') or 0),
        uploads=int(state.get('uploads') or 0),
        queued=int(state.get('youtube_queued') or 0) + int(state.get('tiktok_queued') or 0),
        unverified=int(state.get('unverified') or 0),
        facebook_active=int(facebook.get('active_count') or 0),
        facebook_qc_wait=int(facebook.get('qc_wait_count') or 0),
        facebook_failed=int(facebook.get('failed_upload_count') or 0),
        open_incidents=len(incidents or ()),
    )
    definitions = (
        dict(key='education_first', department='production', priority='high',
             title='Utamakan cerita moral dan kebiasaan baik anak sekolah',
             reason=('Bank topik edukasi dipakai lebih dulu untuk slot produksi. Sumber cron yang '
                     'memenuhi syarat tetap menjadi pemilik produksi; arahan ini tidak membuat job baru.'),
             destination='history', action='use_supported_cron',
             skills=['yt-plan', 'yt-script', 'yt-viral'],
             enabled=bool(state.get('cron_enabled')),
             when=lambda s: s['jobs'] == 0),
        dict(key='facebook_education', department='facebook', priority='high',
             title='Produksi Original Facebook bertema edukasi dan moral anak',
             reason=('Departemen Facebook mengutamakan naskah orisinal anak sekolah dan kehidupan '
                     'sehari-hari. QC independen dan konfirmasi platform tetap menentukan hasil.'),
             destination='facebook', action='recover_facebook',
             skills=['yt-script', 'yt-shorts', 'yt-package'],
             enabled=bool(facebook.get('enabled')),
             when=lambda s: s['facebook_qc_wait'] == 0),
        dict(key='all_platforms', department='distribution', priority='high',
             title='Salurkan hasil yang lolos QC ke semua platform aktif',
             reason=('Setiap klip yang disetujui diperiksa untuk YouTube, TikTok, dan Facebook sesuai '
                     'setelan masing-masing. Publication hold dan identitas remote tidak ditimpa.'),
             destination='history', action='recover_scheduled_uploads',
             skills=['yt-package', 'yt-seo', 'yt-chapters'],
             enabled=bool(state.get('cron_enabled') or state.get('generic_enabled')),
             when=lambda s: s['queued'] == 0 or s['uploads'] > 0),
        dict(key='education_qc', department='quality', priority='high',
             title='Periksa izin, konteks, dan kontribusi editorial pada video final',
             reason=('Untuk video edukasi, periksa kesesuaian usia dan kejelasan pesan. Untuk cuplikan '
                     'pihak ketiga di YouTube, cek izin per sumber dan catat kontribusi asli pada video final '
                     'dengan penanda waktu sebelum masuk antrean.'),
             destination='history', action='review_quality',
             skills=['yt-audit', 'yt-retention', 'yt-edit'],
             enabled=bool(state.get('cron_enabled') or facebook.get('enabled')),
             when=lambda s: s['quality'] == 0),
        dict(key='delivery_proof', department='recovery', priority='normal',
             title='Tutup bukti pengiriman yang belum terkonfirmasi',
             reason=('Catatan yang belum terkonfirmasi dicocokkan dengan identitas remote. '
                     'Post tidak dikirim ulang hanya karena statusnya belum jelas.'),
             destination='history', action='verify_upload',
             skills=['yt-comment', 'yt-audit'],
             enabled=bool(state.get('attention_enabled')),
             when=lambda s: s['unverified'] > 0),
        dict(key='terminal_hygiene', department='cleanup', priority='normal',
             title='Arsipkan hasil terminal tanpa menghapus bukti',
             reason=('Penolakan dan Story kedaluwarsa yang belum pernah dikirim diarsipkan sesuai '
                     'kebijakan; file pekerjaan aktif tetap dilindungi.'),
             destination='history', action='cleanup_history',
             skills=['yt-audit'],
             enabled=bool(state.get('attention_enabled') or state.get('cron_enabled')),
             when=lambda s: 'cleanup_history' in incident_actions),
    )
    directives = []
    for item in definitions:
        item = dict(item)
        ready = bool(item.pop('enabled')) and bool(item.pop('when')(signals))
        status = 'active' if ready else 'blocked'
        directives.append(dict(
            id=rev[:8] + ':' + item['key'], key=item['key'], department=item['department'],
            title=item['title'], reason=item['reason'], action=item['action'],
            priority=item['priority'], automatic=ready, status=status,
            destination=item['destination'], evidence=signals,
            skills=list(item.get('skills') or ()),
        ))
    return directives
