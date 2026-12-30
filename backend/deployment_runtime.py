"""Image integrity and Compose readiness. No publishing or checkpoint rewrites."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import inspect
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from daily_cron_plan import targets as cron_targets
from ryuundy_editorial_themes import FELIX_SIAUW_THEME
from upload_attention import TIKTOK_MEDIA_REVIEW_VERSION
from facebook_activity import VERSION as FACEBOOK_ACTIVITY_VERSION

ROOT = Path(__file__).resolve().parent
MANIFEST = 'deployment-manifest.json'


def source_files(root: Path) -> list[Path]:
    files = [*root.glob('*.py'), *root.glob('requirements*.txt'), root / 'docker-entrypoint.sh', root / 'Dockerfile']
    files.extend((root / 'cinematic').glob('*.py'))
    files.extend((root / 'cinematic' / 'hyperframes').glob('*'))
    files.extend((root / 'cinematic' / 'assets').rglob('*'))
    remotion = root / 'remotion'
    for name in ('package.json', 'package-lock.json', 'render.mjs'):
        files.append(remotion / name)
    files.extend((remotion / 'src').rglob('*'))
    files.extend((root / 'assets' / 'branding').rglob('*'))
    files.extend((root / 'assets' / 'youtube-community').rglob('*'))
    files.extend((root / 'assets' / 'visual-quality').rglob('*'))
    files.append(root / 'models' / 'face_detection_yunet_2023mar.onnx')
    for name in ('package.json', 'package-lock.json', 'render.mjs', 'scene.mjs', 'facebook-scene.mjs',
                 'education-scene.mjs', 'story-scene.mjs', 'film-stage.mjs', 'film-illustration.mjs',
                  'film-body.mjs', 'film-cartoon.mjs', 'film-portraits.png', 'film-bodies.png', 'village.png'):
        files.append(root / 'motlab' / name)
    return sorted(path for path in files if path.is_file())


def fingerprint(root: Path) -> dict[str, str]:
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in source_files(root)}


def release_id(files: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix='.deployment-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            json.dump(payload, stream, indent=2)
            stream.write('\n')
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def build_manifest(root: Path) -> dict:
    for path in [*root.glob('*.py'), *(root / 'cinematic').glob('*.py')]:
        # AST parsing accepts errors such as duplicate keyword arguments.
        # Compile without executing so an invalid image fails before Compose
        # stops the running backend or starts any persisted workers.
        compile(path.read_bytes(), str(path), 'exec', dont_inherit=True)
    files = fingerprint(root)
    if 'api.py' not in files or 'telegram_bot.py' not in files:
        raise RuntimeError('Backend or telegram-bot source missing from build')
    result = dict(schema=1, release_id=release_id(files), files=files)
    write_json(root / MANIFEST, result)
    return result


def verify_manifest(root: Path, source: Path | None = None) -> dict:
    manifest = json.loads((root / MANIFEST).read_text())
    actual = fingerprint(root)
    if manifest.get('schema') != 1 or manifest.get('release_id') != release_id(actual) or manifest.get('files') != actual:
        raise RuntimeError('Image source differs from its build manifest; rebuild the stack')
    if source is not None and fingerprint(source) != actual:
        raise RuntimeError('Source changed since the image was built; rerun the same Compose command')
    return manifest


def verify_dependencies() -> None:
    from timeline_graphics import verify_installation as verify_timeline_graphics
    verify_timeline_graphics()
    from facebook_film import verify_installation as verify_film
    verify_film()
    from free_animation import verify_installation
    verify_installation()
    from cinematic.audio import verify_local_voice
    verify_local_voice()
    from cinematic.local_voice import verify_installation as verify_cinematic_voice
    verify_cinematic_voice()
    from cinematic.local_capture import verify_installation as verify_local_capture
    verify_local_capture()
    from cinematic.comic_render import verify_installation as verify_comic
    verify_comic()
    from cinematic.v6_preview import verify_installation as verify_v6_preview
    verify_v6_preview()
    from cinematic.video_2d import verify_installation as verify_video_2d
    verify_video_2d()
    from scripted_story_2d import verify_story_runtime
    verify_story_runtime()
    from cinematic.production import verify_backend, verify_packaged_evidence
    verify_backend()
    verify_packaged_evidence()
    from youtube_community_content import verify_artwork
    verify_artwork()
    from hijridate import Gregorian
    Gregorian(2027, 2, 8).to_hijri()
    from PIL import Image, ImageDraw, ImageFont  # noqa: F401
    from playwright.sync_api import BrowserType
    import cv2
    if 'no_defaults' not in inspect.signature(BrowserType.connect_over_cdp).parameters:
        raise RuntimeError('Playwright lacks safe CDP no_defaults support')
    if not all(hasattr(cv2, name) for name in ('VideoCapture', 'CascadeClassifier', 'HOGDescriptor')):
        raise RuntimeError('OpenCV runtime is incomplete')
    from scene_understanding import FACE_MODEL
    if not FACE_MODEL.is_file():
        raise RuntimeError('Image to Video face model is missing')
    cv2.FaceDetectorYN.create(str(FACE_MODEL), '', (320, 320))
    decoders = subprocess.check_output(['ffmpeg', '-hide_banner', '-decoders'], stderr=subprocess.STDOUT, text=True, timeout=15)
    if 'librsvg' not in decoders:
        raise RuntimeError('FFmpeg SVG decoder required by the director is missing')
    filters=subprocess.check_output(['ffmpeg','-hide_banner','-filters'],stderr=subprocess.STDOUT,text=True,timeout=15)
    if not all(name in filters for name in ('loudnorm','sidechaincompress','amix','alimiter')):
        raise RuntimeError('FFmpeg audio filters required by Facebook sound design are missing')
    subprocess.run(['node', '--version'], check=True, stdout=subprocess.DEVNULL, timeout=5)
    if not (ROOT / 'remotion/node_modules/remotion/package.json').is_file():
        raise RuntimeError('Remotion dependencies missing from image')
    subprocess.run(['node', str(ROOT / 'motlab/render.mjs'), '--check'],
                   check=True, stdout=subprocess.DEVNULL, timeout=15)
    subprocess.run(['node', '--check', str(ROOT / 'motlab/facebook-scene.mjs')],
                   check=True, stdout=subprocess.DEVNULL, timeout=15)
    subprocess.run(['node', '--check', str(ROOT / 'motlab/education-scene.mjs')],
                   check=True, stdout=subprocess.DEVNULL, timeout=15)
    subprocess.run(['node', '--check', str(ROOT / 'motlab/story-scene.mjs')],
                   check=True, stdout=subprocess.DEVNULL, timeout=15)


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.load(response)


def backend_contract(base: str) -> dict:
    if get_json(base + '/api/health').get('status') != 'ok':
        raise RuntimeError('Backend is not healthy')
    cache = get_json(base + '/api/runtime/cache?scan=false')
    if (cache.get('version') != 1
            or (cache.get('automatic_enabled') is True and cache.get('worker_running') is not True)):
        raise RuntimeError('Runtime cache maintenance is not ready')
    office = get_json(base + '/api/ai-office')
    try:
        office_age = time.time() - datetime.fromisoformat(office.get('last_tick_at') or '').timestamp()
    except (ValueError, TypeError):
        office_age = float('inf')
    if (office.get('version') != 1 or office.get('control_version') != 2 or any(office.get('capabilities', {}).get(key) is not True for key in (
            'supervised_workers', 'persisted_decisions', 'operator_settings_preserved',
            'publication_gates_preserved', 'no_parallel_production_owner',
            'incident_ownership', 'observed_resolution', 'safe_delegate_only', 'autonomous_recovery', 'configured_qc_fallback',
            'digital_director', 'strategic_directives', 'organizational_learning', 'observed_queue_activity', 'autonomous_repair'))
            or (office.get('activity') or {}).get('version') != 1
            or (office.get('activity') or {}).get('available') is not True
            or (office.get('director') or {}).get('model') != 'digital_leader'
            or (office.get('director') or {}).get('learning', {}).get('index_fresh') is not True
            or (office.get('director') or {}).get('learning', {}).get('total', 0) < 7
            or (office.get('director') or {}).get('skills_applied') != 11
            or (office.get('director') or {}).get('skills_total') != 11
            or (office.get('enabled') and (office.get('worker_running') is not True
                                           or office.get('journal_ready') is not True
                                           or not -30 <= office_age <= 180))):
        raise RuntimeError('AI office coordinator is not ready')
    skills = get_json(base + '/api/ai-office/yt-skills')
    if (skills.get('version') != 1 or skills.get('editorial_review_version') != 1
            or skills.get('total') != 11 or skills.get('applied') != 11
            or {row.get('id') for row in skills.get('skills', [])} != {
                'yt-script', 'yt-package', 'yt-edit', 'yt-comment', 'yt-plan', 'yt-viral',
                'yt-retention', 'yt-shorts', 'yt-seo', 'yt-chapters', 'yt-audit'}):
        raise RuntimeError('YouTube content skills are not ready')
    optimization = get_json(base + '/api/runtime/optimization')
    if (optimization.get('version') != 1 or any(optimization.get(key) is not True for key in (
            'dashboard_upload_view', 'youtube_source_rights_by_video', 'youtube_ai_operator_decision',
            'cron_niche_production_by_rights',
            'youtube_short_editorial_followup',
            'full_upload_evidence_preserved', 'owned_render_sessions',
            'native_checkpoint_json', 'daily_plan_projection', 'cleanup_prerequisite_hold',
            'cleanup_retry_deadline', 'youtube_thumbnail_selected_class', 'youtube_navigation_dialog_guard'))):
        raise RuntimeError('Runtime optimization policy is stale')
    if not isinstance(get_json(base + '/api/ai-office/youtube-decisions'), list):
        raise RuntimeError('YouTube operator decisions are not ready')
    source_download = get_json(base + '/api/runtime/source-download')
    if (source_download.get('version') != 1 or source_download.get('transport_retry_delays') != [2,5]
            or any(source_download.get(key) is not True for key in ('bounded_transport_retries',
                'redacted_diagnostics', 'same_strategy_partial_resume', 'rights_and_auth_gates_preserved'))):
        raise RuntimeError('Source download recovery policy is stale')
    attention = get_json(base + '/api/uploads/attention')
    if (attention.get('version') != 1 or attention.get('error')
            or attention.get('rejected_upload_cleanup_version') != 1
            or attention.get('terminal_claim_action') != 'DROP_SOURCE'
            or attention.get('rejected_upload_archive') is not True
            or attention.get('autonomous_backlog_version') != 1
            or attention.get('tiktok_post_review_version') != 1
            or attention.get('tiktok_media_review_version') != TIKTOK_MEDIA_REVIEW_VERSION
            or any(attention.get(key) is not True for key in ('terminal_attention_archive',
                'local_reconciliation_during_upload', 'history_auto_disposition'))
            or (attention.get('enabled') and attention.get('worker_running') is not True)):
        raise RuntimeError('Automatic upload attention worker is not ready')
    config = get_json(base + '/api/tiktok/config')
    safety = get_json(base + '/api/channel-safety/status')
    recovery_active = safety.get('active')
    recovery_plan = safety.get('recovery_plan') or {}
    if (safety.get('recovery_policy_version') != 1 or type(recovery_active) is not bool
            or recovery_plan.get('active') is not recovery_active
            or recovery_plan.get('human_approval_required') is not True
            or safety.get('scheduled_demotion', {}).get('scope') != 'copyright_hold_video_ids'):
        raise RuntimeError('YouTube recovery policy is stale')
    schedule = get_json(base + '/api/automation/viral-cc/schedule')
    story = schedule.get('cron_life_story') or {}
    if story.get('enabled') or os.environ.get('AUTO_VIRAL_CRON_LIFE_STORY_ENABLED', '').strip().lower() in {'true', '1', 'yes', 'on'}:
        expected_lane = 'private_short' if recovery_active else 'scheduled_short'
        if (story.get('version') != 1 or story.get('scope') != 'cron_only'
                or story.get('local_only') is not True
                or story.get('manual_requests_modified') is not False
                or story.get('quota_lane') != expected_lane
                or story.get('restart_duplicate_guard') is not True
                or story.get('upload_quality_gates_preserved') is not True
                or story.get('automatic_fallback') is not None or story.get('fallback_active') is not False):
            raise RuntimeError(f'Cron original life-story policy is stale (expected lane: {expected_lane})')
    if schedule.get('activity_version') != 1 or not schedule.get('activity', {}).get('state'):
        raise RuntimeError('Cron activity reporting is stale')
    if schedule.get('daily_plan_version') != 1:
        raise RuntimeError('Daily cron production accounting is stale')
    if (schedule.get('short_schedule_policy_version') != 1
            or not 1 <= schedule.get('short_schedule_daily_limit', 0) <= 7
            or schedule.get('short_schedule_timezone') != 'Asia/Jakarta'):
        raise RuntimeError('Seven-Short daily scheduling policy is stale')
    plan = schedule.get('daily_plan') or {}
    configured_plan = os.environ.get('AUTO_VIRAL_DAILY_PLAN_ENABLED')
    if configured_plan is not None and plan.get('enabled') is not (configured_plan.strip().lower() in {'true', '1', 'yes', 'on'}):
        raise RuntimeError('Daily cron plan activation differs from Compose settings')
    if plan.get('enabled'):
        reported_targets = {lane: details.get('target') for lane, details in (plan.get('lanes') or {}).items()}
        expected_targets = (cron_targets(recovery=recovery_active) if recovery_active or configured_plan is not None
                            else recovery_plan.get('daily_targets'))
        if (not expected_targets or reported_targets != expected_targets or plan.get('timezone') != 'Asia/Jakarta'
                or plan.get('total_target') != sum(expected_targets.values())
                or (recovery_active and plan.get('long_production_enabled') is not False)):
            raise RuntimeError(f'Daily cron targets differ from active policy (recovery={recovery_active})')
    expected = {'duplicate_guard_version': 2, 'cron_draft_policy': 'discard'}
    if any(config.get(key) != value for key, value in expected.items()):
        raise RuntimeError('TikTok duplicate or cron draft guard is stale')
    if schedule.get('cron_director_effects_policy_version') != 4 or schedule.get('cron_source_process_limit') != 2:
        raise RuntimeError('Cron director/source policy is stale')
    long = get_json(base + '/api/automation/viral-cc/long-strategy')
    themes = {row.get('key'): row for row in long.get('themes', [])}
    if (long.get('version') != 2 or long.get('semantic_story_review_required') is not True
            or long.get('compilation_fallback_policy_version') != 1
            or long.get('compilation_fallback_enabled') is not True
            or long.get('fallback_preserves_long_qc') is not True
            or not {'mystery_story', 'legend_folklore', 'domestic_politics',
                    'food_healthy_review', 'food_taste_review',
                    'moral_animation_story', 'nostalgia_indonesia', 'minecraft_story'} <= themes.keys()
            or long.get('reference_catalog_version') != 1 or long.get('reference_count', 0) < 8
            or themes['minecraft_story'].get('short_only') is not True
             or themes['domestic_politics'].get('manual_review_required') is not True):
        raise RuntimeError('Cron Long strategy or RYUUNDY theme policy is stale')
    felix_format = next((row for row in long.get('format_fit', []) if row.get('theme') == FELIX_SIAUW_THEME), {})
    if (themes.get(FELIX_SIAUW_THEME, {}).get('short_only') is not True
            or felix_format.get('short') is not True or felix_format.get('long') is not False):
        raise RuntimeError('Ust. Felix Siauw Shorts theme is missing or has an invalid format')
    facebook = get_json(base + '/api/facebook/config')
    if os.environ.get('FACEBOOK_TRENDS_ENABLED','false').lower()=='true' and facebook.get('trend_discovery_version')!=1:
        raise RuntimeError('Facebook trend discovery contract is missing from the running backend')
    if facebook.get('activity_version') != FACEBOOK_ACTIVITY_VERSION:
        raise RuntimeError('Facebook activity contract mismatch: expected '
                           f'{FACEBOOK_ACTIVITY_VERSION}, got {facebook.get("activity_version")!r}')
    if (facebook.get('version') != 1 or facebook.get('monetization_version') != 1
            or facebook.get('autopilot_version') != 1
            or facebook.get('bonus_priority_version') != 1
            or facebook.get('creative_policy_version') != 2
            or facebook.get('local_cleanup_version') != 1
            or facebook.get('terminal_cleanup_version') != 1
            or facebook.get('educational_motion_version') != 1
            or facebook.get('originals_request_version') != 1
            or (facebook.get('original_renderer') or {}).get('engine') != 'motlab'
            or (facebook.get('original_renderer') or {}).get('version') != 1
            or facebook.get('upload_retry_policy_version') != 1
            or facebook.get('autonomous_recovery_version') != 1
            or facebook.get('education_catalogue_version') != 1
            or (facebook.get('production_engine') or {}).get('version') != 2
            or (facebook.get('production_engine') or {}).get('action_driven_animation') is not False
            or (facebook.get('production_engine') or {}).get('motion_direction_version') != 1
            or (facebook.get('production_engine') or {}).get('generated_raster_keyframes') is not True
            or (facebook.get('production_engine') or {}).get('default_production_version') != 2
            or (facebook.get('production_engine') or {}).get('story_variety_version') != 1
            or (facebook.get('production_engine') or {}).get('full_history_topic_guard') is not True
            or (facebook.get('production_engine') or {}).get('retired_pak_rt') is not True
            or (facebook.get('production_engine') or {}).get('storytelling_version') != 3
            or (facebook.get('production_engine') or {}).get('storytelling_target_seconds') != 60
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('engine') != 'cinematic_illustrated_film'
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('motion_kind') != 'layered_2d_keyframes'
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('motion_2d_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('screenplay_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('shot_motion_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('dialogue_motion_version') != 4
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('local_story_editor_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('visual_preflight_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('graphics_finishing_version') != 2
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('documentary_version') != 1
            or ((facebook.get('production_engine') or {}).get('default_story_engine') or {}).get('adaptive_version') != 1
            or facebook.get('target_seconds') != 60 or facebook.get('max_seconds') != 70 or facebook.get('shot_seconds') != 10
            or facebook.get('target_email') != 'fendysketsa@gmail.com'):
        raise RuntimeError('Facebook workspace or duration policy is stale')
    facebook_worker=get_json(base + '/api/facebook/autopilot')
    if facebook_worker.get('version')!=1 or facebook_worker.get('scheduler_running') is not True:
        raise RuntimeError('Facebook automatic worker has not started')
    community = get_json(base + '/api/youtube/community')
    if (community.get('version') != 1 or community.get('platform') != 'youtube'
            or community.get('target_channel_id') != 'UCAOZF9Qzj6DYoXKtLnP4UUQ'
            or community.get('scheduler_running') is not True
            or community.get('duplicate_guard') is not True
            or community.get('catch_up_version') != 1
            or community.get('original_images') is not True
            or community.get('image_style_version') != 2
            or community.get('engagement_version') != 1
            or community.get('engagement_duplicate_guard') is not True):
        raise RuntimeError('YouTube Community scheduler or publication guard is not ready')
    publisher = get_json(base + '/api/youtube/private-publication')
    if publisher.get('version') != 1 or publisher.get('worker_running') is not True:
        raise RuntimeError('YouTube Private publication worker is not ready')
    rendering = get_json(base + '/api/generation/rendering')
    from scripted_story_2d import settings as story_film_settings

    if (rendering.get('version') != 1 or rendering.get('motlab_version') != '0.3.0'
            or rendering.get('motlab_installed') is not True
            or rendering.get('caption_plane') != 'outside_picture_transitions'
            or rendering.get('motion_policy_version') != 1
            or rendering.get('story_film') != story_film_settings()):
        raise RuntimeError('Generated-video Motlab rendering policy is stale')
    image_motion = get_json(base + '/api/image-motion/capabilities')
    if (image_motion.get('version') != 1 or image_motion.get('engine') != 'local_cutout_2d'
            or image_motion.get('fps') != 30 or image_motion.get('face_model') is not True
            or image_motion.get('publication_allowed') is not False):
        raise RuntimeError('Image to Video runtime is not ready')
    editorial = get_json(base + '/api/automation/viral-cc/editorial-policy')
    if (editorial.get('version') != 1 or editorial.get('scope') != 'cron_only'
            or editorial.get('all_channel_search') is not True
            or editorial.get('monthly_refresh') is not True
            or editorial.get('manual_requests_modified') is not False):
        raise RuntimeError('Cron seasonal/monthly editorial policy is stale')
    horror=get_json(base+'/api/long-animate/horror')
    if (horror.get('version')!=1 or horror.get('target_seconds')!=600 or horror.get('aspect')!='16:9'
            or any(horror.get(key) is not True for key in ('checkpointed_segments','lip_sync','publication_review_required'))
            or horror.get('motion')!='canvas_2d'
            or horror.get('paid_fallback') is not False or horror.get('still_fallback') is not False):
        raise RuntimeError('Local ten-minute horror cinema policy is stale')
    return {**expected, 'optimization_version': optimization['version'],
            'ai_office_version': office['version'], 'ai_office_running': office.get('worker_running'),
            'source_download_version': source_download['version'], 'upload_attention_version': attention['version'],
            'rejected_upload_cleanup_version': attention['rejected_upload_cleanup_version'],
            'upload_attention_running': attention['worker_running'],
            'facebook_workspace_version': facebook['version'], 'cron_enabled': schedule.get('enabled'),
            'channel_recovery_active': recovery_active,
            'facebook_story_variety_version': facebook['production_engine']['story_variety_version'],
            'facebook_storytelling_target_seconds':facebook['production_engine']['storytelling_target_seconds'],
            'facebook_motion_kind':facebook['production_engine']['default_story_engine']['motion_kind'],
            'facebook_visual_preflight_version':facebook['production_engine']['default_story_engine']['visual_preflight_version'],
            'facebook_graphics_finishing_version':facebook['production_engine']['default_story_engine']['graphics_finishing_version'],
            'scheduler_running': schedule.get('scheduler_running'),
            'director_policy': 4, 'source_process_limit': 2, 'facebook_autopilot_version': 1,
            'long_strategy_version': 2, 'long_compilation_fallback_version': 1, 'long_theme_count': len(themes),
            'motlab_version':'0.3.0', 'generated_video_engine':rendering.get('default_engine'),
            'story_film_renderer':rendering['story_film']['renderer'],
            'horror_cinema_version':horror['version'], 'image_motion_version':image_motion['version']}


def report_path(role: str) -> Path:
    return Path(os.environ.get('CLIPFORGE_DEPLOYMENT_REPORT_DIR', '/app/data/deployment')) / (role + '.json')


def activation_receipt(role: str, manifest: dict) -> dict:
    return dict(schema=1, role=role, release_id=manifest['release_id'], hostname=socket.gethostname())


def verified_activation(role: str, manifest: dict) -> bool:
    # This file lives in this container's writable layer, not a shared mount.
    # A freshly recreated container must always verify against mounted source.
    try:
        receipt = json.loads((ROOT / '.deployment-activated.json').read_text())
    except (OSError, ValueError):
        return False
    return receipt == activation_receipt(role, manifest)


def prepare(role: str, command: list[str]) -> dict:
    source = os.environ.get('CLIPFORGE_VERIFY_SOURCE_DIR', '').strip()
    manifest = verify_manifest(ROOT)
    source_verified = bool(source and fingerprint(Path(source)) == manifest['files'])
    if source and not source_verified:
        if not verified_activation(role, manifest):
            raise RuntimeError('Source changed since the image was built; rerun the same Compose command')
        print('Workspace source has changed; restarting the previously verified image. '
              'Rebuild with the standard Compose command to activate the changes.', file=sys.stderr, flush=True)
    if role == 'backend':
        verify_dependencies()
    elif role == 'telegram-bot':
        if not os.environ.get('TELEGRAM_BOT_TOKEN', '').strip() or not os.environ.get('TELEGRAM_OWNER_ID', '').strip().isdigit():
            raise RuntimeError('Telegram token or numeric owner ID is not configured')
    else:
        raise RuntimeError('Unknown deployment role')
    record = dict(schema=1, verified=True, role=role, release_id=manifest['release_id'],
                  source_verified=source_verified, hostname=socket.gethostname(),
                  app_pid=os.getppid(), prepared_at=time.time(), command=command)
    if role == 'telegram-bot':
        record['backend'] = backend_contract(os.environ.get('BACKEND_API_BASE', 'http://127.0.0.1:8010').rstrip('/'))
        backend = json.loads(report_path('backend').read_text())
        if backend.get('release_id') != record['release_id']:
            raise RuntimeError('Backend and telegram-bot were built from different source')
        frontend = get_json(os.environ.get('FRONTEND_BASE', 'http://127.0.0.1:3000').rstrip('/') + '/deployment.json')
        if frontend.get('schema') != 1 or not frontend.get('build_id') or not frontend.get('ui_verified'):
            raise RuntimeError('Frontend release verification is missing')
        record['frontend'] = frontend
    write_json(report_path(role), record)
    return record


def health(role: str) -> dict:
    manifest = verify_manifest(ROOT)
    record = json.loads(report_path(role).read_text())
    if not record.get('verified') or record.get('hostname') != socket.gethostname() or record.get('release_id') != manifest['release_id']:
        raise RuntimeError('Current container has no matching startup verification')
    if role == 'backend':
        capabilities = backend_contract('http://127.0.0.1:8010')
        write_json(report_path('backend-health'), dict(verified=True, checked_at=time.time(),
            release_id=record['release_id'], **capabilities))
    else:
        command = Path(f"/proc/{int(record['app_pid'])}/cmdline").read_bytes().split(b'\0')
        if not any(Path(os.fsdecode(arg)).name == 'telegram_bot.py' for arg in command if arg):
            raise RuntimeError('Telegram bot process is not running')
    if record.get('source_verified') and not verified_activation(role, manifest):
        write_json(ROOT / '.deployment-activated.json', activation_receipt(role, manifest))
    return dict(healthy=True, role=role, release_id=record['release_id'])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'prepare', 'health', 'wait-ready'])
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    role = os.environ.get('CLIPFORGE_SERVICE', 'backend')
    if args.action == 'build':
        result = build_manifest(ROOT)
    elif args.action == 'prepare':
        result = prepare(role, args.command)
    elif args.action == 'health':
        result = health(role)
    else:
        deadline = time.monotonic() + 60
        while True:
            try:
                result = health(role)
                break
            except Exception:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(1)
    print(json.dumps({key: value for key, value in result.items() if key != 'files'}), flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'Deployment check failed: {exc}', file=sys.stderr, flush=True)
        raise SystemExit(1)
