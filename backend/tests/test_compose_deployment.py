"""Offline deployment contract tests: Compose graph, immutable builds and state."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

import deployment_runtime as deploy

ROOT=Path(__file__).resolve().parents[2]


@pytest.fixture
def project(tmp_path):
    root=tmp_path/'image';root.mkdir()
    for name in ('api.py','telegram_bot.py','cron_long_strategy.py','ryuundy_editorial_themes.py','ryuundy_reference_catalog.py','cron_editorial.py',
                 'requirements.txt','requirements-gpu.txt','requirements-free-animation.txt',
                 'docker-entrypoint.sh','Dockerfile'):
        (root/name).write_text('# deployment fixture\n')
    (root/'remotion/src').mkdir(parents=True)
    (root/'remotion/src/index.jsx').write_text('export const value=1;')
    (root/'motlab').mkdir()
    for name in ('package.json', 'package-lock.json', 'render.mjs', 'scene.mjs', 'facebook-scene.mjs',
                 'education-scene.mjs', 'story-scene.mjs', 'film-stage.mjs', 'film-illustration.mjs',
                 'film-cartoon.mjs'):
        (root/'motlab'/name).write_text('{}')
    deploy.build_manifest(root)
    return root


def test_image_manifest_covers_bot_backend_and_renderer(project):
    result=deploy.verify_manifest(project)
    assert {'api.py','telegram_bot.py','cron_long_strategy.py','ryuundy_editorial_themes.py',
            'ryuundy_reference_catalog.py','cron_editorial.py','remotion/src/index.jsx','motlab/scene.mjs',
            'motlab/package-lock.json','motlab/facebook-scene.mjs','motlab/story-scene.mjs',
            'motlab/film-stage.mjs','motlab/film-illustration.mjs','motlab/film-cartoon.mjs'} <= result['files'].keys()


@pytest.mark.parametrize('change',['edit','add','delete'])
def test_mixed_or_stale_image_is_refused(project,change):
    if change=='edit':(project/'api.py').write_text('value=2')
    if change=='add':(project/'new_feature.py').write_text('value=2')
    if change=='delete':(project/'telegram_bot.py').unlink()
    with pytest.raises(RuntimeError,match='Image source differs'):
        deploy.verify_manifest(project)


def test_source_race_stops_boot_but_mutable_checkpoints_are_ignored(project,tmp_path):
    source=tmp_path/'source';shutil.copytree(project,source)
    (source/'data').mkdir();(source/'data/tiktok_uploads.json').write_text('[{"submission_accepted":true}]')
    assert deploy.verify_manifest(project,source)['schema']==1
    (source/'api.py').write_text('new_code=True')
    with pytest.raises(RuntimeError,match='Source changed'):
        deploy.verify_manifest(project,source)


@pytest.mark.parametrize('name', ['requirements-gpu.txt', 'requirements-free-animation.txt'])
def test_dependency_change_requires_rebuild(project, name):
    (project / name).write_text('changed dependency\n')
    with pytest.raises(RuntimeError, match='Image source differs'):
        deploy.verify_manifest(project)


def test_invalid_python_fails_during_build_before_recreation(project):
    (project/'api.py').write_text('def invalid syntax:')
    with pytest.raises(SyntaxError):deploy.build_manifest(project)


def test_duplicate_keyword_is_rejected_during_image_build_before_recreation(project):
    import ast
    source='value = dict(top=1, top=2)\n'
    ast.parse(source)  # This was insufficient to validate the previous image.
    (project/'api.py').write_text(source)
    with pytest.raises(SyntaxError,match='keyword argument repeated'):
        deploy.build_manifest(project)


def test_compile_validation_does_not_execute_modules_or_touch_checkpoints(project):
    marker=project/'checkpoint.json'
    (project/'api.py').write_text(f'from pathlib import Path\nPath({str(marker)!r}).write_text("changed")\n')
    deploy.build_manifest(project)
    assert not marker.exists()


def test_changed_channel_logo_cannot_pass_image_verification(project):
    branding = project / 'assets' / 'branding'
    branding.mkdir(parents=True)
    seal = branding / 'ryuundy-watermark-v2.svg'
    seal.write_text('<svg/>')
    deploy.build_manifest(project)
    seal.write_text('<svg><text>changed logo</text></svg>')
    with pytest.raises(RuntimeError, match='Image source differs'):
        deploy.verify_manifest(project)


def test_prepare_preserves_cron_session_and_upload_checkpoints(project,tmp_path,monkeypatch):
    state=tmp_path/'data';state.mkdir()
    files={'auto_viral_schedule_control.json':'{"enabled":false}',
           'tiktok_uploads.json':'[{"submission_accepted":true}]','youtube_storage_state.json':'{"cookies":[]}'}
    for name,value in files.items():(state/name).write_text(value)
    monkeypatch.setattr(deploy,'ROOT',project)
    monkeypatch.setattr(deploy,'verify_dependencies',lambda:None)
    monkeypatch.setenv('CLIPFORGE_DEPLOYMENT_REPORT_DIR',str(state/'deployment'))
    monkeypatch.setenv('CLIPFORGE_VERIFY_SOURCE_DIR',str(project))
    record=deploy.prepare('backend',['python','-m','uvicorn','api:app'])
    assert record['verified'] and record['source_verified']
    assert all((state/name).read_text()==value for name,value in files.items())


def test_healthy_container_restarts_after_workspace_edit_but_new_container_refuses(project,tmp_path,monkeypatch,capsys):
    source=tmp_path/'source';shutil.copytree(project,source)
    monkeypatch.setattr(deploy,'ROOT',project)
    monkeypatch.setattr(deploy,'verify_dependencies',lambda:None)
    monkeypatch.setattr(deploy,'backend_contract',lambda _: {'director_policy':4})
    monkeypatch.setenv('CLIPFORGE_DEPLOYMENT_REPORT_DIR',str(tmp_path/'reports'))
    monkeypatch.setenv('CLIPFORGE_VERIFY_SOURCE_DIR',str(source))
    command=['python','-m','uvicorn','api:app']
    assert deploy.prepare('backend',command)['source_verified']
    (source/'api.py').write_text('new_source=True')
    with pytest.raises(RuntimeError,match='Source changed'):
        deploy.prepare('backend',command)

    assert deploy.health('backend')['healthy']
    assert not deploy.prepare('backend',command)['source_verified']
    assert 'previously verified image' in capsys.readouterr().err
    assert deploy.health('backend')['healthy']
    new_container=tmp_path/'new-container'
    shutil.copytree(project,new_container,ignore=shutil.ignore_patterns('.deployment-activated.json'))
    monkeypatch.setattr(deploy,'ROOT',new_container)
    with pytest.raises(RuntimeError,match='Source changed'):
        deploy.prepare('backend',command)

    monkeypatch.setattr(deploy,'ROOT',project)
    (project/'api.py').write_text('invalid_image=True')
    with pytest.raises(RuntimeError,match='Image source differs'):
        deploy.prepare('backend',command)


def test_bot_cannot_start_with_another_backend_release(project,tmp_path,monkeypatch):
    monkeypatch.setattr(deploy,'ROOT',project)
    monkeypatch.setenv('CLIPFORGE_DEPLOYMENT_REPORT_DIR',str(tmp_path/'reports'))
    monkeypatch.delenv('CLIPFORGE_VERIFY_SOURCE_DIR',raising=False)
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test-only-not-a-real-token')
    monkeypatch.setenv('TELEGRAM_OWNER_ID','123')
    deploy.write_json(deploy.report_path('backend'),{'release_id':'different'})
    monkeypatch.setattr(deploy,'backend_contract',lambda *a:{'director_policy':4})
    with pytest.raises(RuntimeError,match='different source'):
        deploy.prepare('telegram-bot',['python','telegram_bot.py'])
    assert not deploy.report_path('telegram-bot').exists()


def test_bot_preparation_requires_verified_frontend(project,tmp_path,monkeypatch):
    monkeypatch.setattr(deploy,'ROOT',project)
    monkeypatch.setenv('CLIPFORGE_DEPLOYMENT_REPORT_DIR',str(tmp_path/'reports'))
    monkeypatch.delenv('CLIPFORGE_VERIFY_SOURCE_DIR',raising=False)
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','test-only-not-a-real-token')
    monkeypatch.setenv('TELEGRAM_OWNER_ID','123')
    deploy.write_json(deploy.report_path('backend'),deploy.verify_manifest(project))
    monkeypatch.setattr(deploy,'backend_contract',lambda *a:{'director_policy':4})
    monkeypatch.setattr(deploy,'get_json',lambda *a:{'schema':1,'build_id':'abc','ui_verified':False})
    with pytest.raises(RuntimeError,match='Frontend release'):
        deploy.prepare('telegram-bot',['python','telegram_bot.py'])


@pytest.fixture
def backend_payloads(monkeypatch):
    from horror_cinema import capabilities as horror_capabilities
    monkeypatch.delenv('AUTO_VIRAL_CRON_LIFE_STORY_ENABLED', raising=False)
    monkeypatch.delenv('AUTO_VIRAL_DAILY_PLAN_ENABLED', raising=False)
    payloads={'/api/ai-office':{'version':1,'enabled':False,'worker_running':False,'director':{'model':'digital_leader','skills_applied':11,'skills_total':11,'learning':{'index_fresh':True,'total':7}},'capabilities':dict(supervised_workers=True,persisted_decisions=True,operator_settings_preserved=True,publication_gates_preserved=True,no_parallel_production_owner=True)},'/api/runtime/source-download':{'version':1,'transport_retry_delays':[2,5],'bounded_transport_retries':True,'redacted_diagnostics':True,'same_strategy_partial_resume':True,'rights_and_auth_gates_preserved':True},'/api/uploads/attention':{'version':1,'rejected_upload_cleanup_version':1,'terminal_claim_action':'DROP_SOURCE','rejected_upload_archive':True,'autonomous_backlog_version':1,'terminal_attention_archive':True,'local_reconciliation_during_upload':True,'history_auto_disposition':True,'enabled':True,'worker_running':True},'/api/health':{'status':'ok'},'/api/tiktok/config':{'duplicate_guard_version':2,'cron_draft_policy':'discard'},
      '/api/ai-office/yt-skills':{'version':1,'editorial_review_version':1,'total':11,'applied':11,'skills':[
          {'id':key,'name':key,'applied':True} for key in (
              'yt-script','yt-package','yt-edit','yt-comment','yt-plan','yt-viral',
              'yt-retention','yt-shorts','yt-seo','yt-chapters','yt-audit')]},
      '/api/ai-office/youtube-decisions':[],
      '/api/runtime/optimization':{'version':1,'dashboard_upload_view':True,'youtube_source_rights_by_video':True,'youtube_ai_operator_decision':True,
          'cron_niche_production_by_rights':True,
          'youtube_short_editorial_followup':True,
          'full_upload_evidence_preserved':True,'owned_render_sessions':True,
          'native_checkpoint_json':True,'daily_plan_projection':True,
          'cleanup_prerequisite_hold':True,'cleanup_retry_deadline':True,
           'youtube_thumbnail_selected_class':True,'youtube_navigation_dialog_guard':True},
      '/api/runtime/cache?scan=false':{'version':1,'automatic_enabled':False,'worker_running':False},
      '/api/facebook/config':{'version':1,'monetization_version':1,'autopilot_version':1,'activity_version':1,'bonus_priority_version':1,'creative_policy_version':2,'local_cleanup_version':1,'educational_motion_version':1,'originals_request_version':1,'original_renderer':{'engine':'motlab','version':1},'education_catalogue_version':1,'upload_retry_policy_version':1,'target_seconds':60,'max_seconds':70,'shot_seconds':10,'target_email':'fendysketsa@gmail.com'},
      '/api/facebook/autopilot':{'version':1,'scheduler_running':True},
      '/api/youtube/community':{'version':1,'platform':'youtube',
          'catch_up_version':1,
          'target_channel_id':'UCAOZF9Qzj6DYoXKtLnP4UUQ','scheduler_running':True,
          'duplicate_guard':True,'original_images':True,'image_style_version':2,
          'engagement_version':1,'engagement_duplicate_guard':True},
      '/api/channel-safety/status':{'recovery_policy_version':1,'active':False,
                                     'recovery_plan':{'active':False,'human_approval_required':True},
                                     'scheduled_demotion':{'scope':'copyright_hold_video_ids'}},
      '/api/youtube/private-publication':{'version':1,'worker_running':True},
      '/api/generation/rendering':{'version':1,'motlab_version':'0.3.0','motlab_installed':True,
          'caption_plane':'outside_picture_transitions','motion_policy_version':1,'default_engine':'motlab',
          'story_film':{'version':6,'engine':'local_procedural_2d','ordered_character_dialogue':True,
              'measured_word_animation':True,'image_keyframes_required':False,'renderer':'canvas_2d',
              'character_art':'illustrated_portrait_atlas','body_art':'articulated_painted_sprites','dialogue_voice':'edge_tts',
              'performance_direction':True,'regional_dialogue_text':True,
              'simulation_fps':60,'output_fps':[30,60],'temporal_scene_qc':True}},
      '/api/automation/viral-cc/editorial-policy':{'version':1,'scope':'cron_only',
          'all_channel_search':True,'monthly_refresh':True,'manual_requests_modified':False},
      '/api/automation/viral-cc/schedule':{'short_schedule_policy_version':1,'short_schedule_daily_limit':7,'short_schedule_timezone':'Asia/Jakarta','daily_plan_version':1,'activity_version':1,'activity':{'state':'disabled'},'cron_director_effects_policy_version':4,'cron_source_process_limit':2,'enabled':False,'scheduler_running':False},
      '/api/automation/viral-cc/long-strategy':{'version':2,'semantic_story_review_required':True,
           'format_fit':[{'theme':deploy.FELIX_SIAUW_THEME,'short':True,'long':False}],
           'reference_catalog_version':1,'reference_count':8,
           'compilation_fallback_policy_version':1,'compilation_fallback_enabled':True,'fallback_preserves_long_qc':True,'themes':[
           {'key':key,'manual_review_required':key=='domestic_politics','short_only':key in {'minecraft_story', deploy.FELIX_SIAUW_THEME}} for key in
           ('mystery_story','legend_folklore','domestic_politics','food_healthy_review','food_taste_review','moral_animation_story','nostalgia_indonesia','minecraft_story',deploy.FELIX_SIAUW_THEME)]}}
    payloads['/api/uploads/attention']['tiktok_post_review_version'] = 1
    payloads['/api/uploads/attention']['tiktok_media_review_version'] = deploy.TIKTOK_MEDIA_REVIEW_VERSION
    payloads['/api/ai-office']['control_version'] = 2
    payloads['/api/ai-office']['capabilities'].update(incident_ownership=True, observed_resolution=True, safe_delegate_only=True,
        autonomous_recovery=True,configured_qc_fallback=True,digital_director=True,strategic_directives=True,
        organizational_learning=True,observed_queue_activity=True,autonomous_repair=True)
    payloads['/api/ai-office']['activity']={'version':1,'available':True}
    payloads['/api/facebook/config']['autonomous_recovery_version']=1
    payloads['/api/facebook/config']['activity_version']=deploy.FACEBOOK_ACTIVITY_VERSION
    payloads['/api/facebook/config']['terminal_cleanup_version']=1
    payloads['/api/facebook/config']['production_engine']={
        'story_variety_version':1,'full_history_topic_guard':True,'retired_pak_rt':True,
        'storytelling_version':3,'storytelling_target_seconds':60,
        'version':2,'action_driven_animation':False,'motion_direction_version':1,'generated_raster_keyframes':True,
        'default_production_version':2,'default_story_engine':{'engine':'cinematic_illustrated_film',
            'motion_kind':'layered_2d_keyframes','motion_2d_version':1,'screenplay_version':1,'shot_motion_version':1,'dialogue_motion_version':4,
            'local_story_editor_version':1,'documentary_version':1,'adaptive_version':1,
            'visual_preflight_version':1,'graphics_finishing_version':2}}
    monkeypatch.setattr(deploy,'get_json',lambda url:payloads[url.removeprefix('http://local')])
    payloads['/api/long-animate/horror']=dict(horror_capabilities(), motion='canvas_2d', lip_sync=True,
        visual_style='illustrated_2d_horror',local_visual_preflight=False)
    payloads['/api/image-motion/capabilities']={'version':1,'engine':'local_cutout_2d','fps':30,
        'face_model':True,'publication_allowed':False}
    return payloads


def test_backend_contract_does_not_resume_disabled_cron(monkeypatch, backend_payloads):
    payloads = backend_payloads
    monkeypatch.setenv('AUTO_VIRAL_DAILY_PLAN_ENABLED', 'false')
    payloads['/api/automation/viral-cc/schedule']['daily_plan'] = {'enabled': False}
    assert deploy.backend_contract('http://local')['cron_enabled'] is False
    assert deploy.backend_contract('http://local')['long_strategy_version'] == 2
    for wrong_version in (None,deploy.FACEBOOK_ACTIVITY_VERSION-1,deploy.FACEBOOK_ACTIVITY_VERSION+1):
        payloads['/api/facebook/config']['activity_version']=wrong_version
        with pytest.raises(RuntimeError,match='Facebook activity contract mismatch'):
            deploy.backend_contract('http://local')
    payloads['/api/facebook/config']['activity_version']=deploy.FACEBOOK_ACTIVITY_VERSION
    office = payloads['/api/ai-office']
    office.update(enabled=True, worker_running=True, journal_ready=True,
                  last_tick_at=deploy.datetime.now().astimezone().isoformat(), state='degraded')
    # A waiting third-party QC department is legitimate; the coordinator itself
    # must still have an actual worker, durable journal and fresh heartbeat.
    assert deploy.backend_contract('http://local')['ai_office_running'] is True
    for field, value in [('worker_running', False), ('journal_ready', False),
                         ('last_tick_at', '2000-01-01T00:00:00+00:00')]:
        original = office[field]
        office[field] = value
        with pytest.raises(RuntimeError, match='AI office coordinator'):
            deploy.backend_contract('http://local')
        office[field] = original
    payloads['/api/automation/viral-cc/long-strategy']['version']=1
    with pytest.raises(RuntimeError,match='Long strategy'):deploy.backend_contract('http://local')
    payloads['/api/automation/viral-cc/long-strategy']['version']=2
    felix_format = payloads['/api/automation/viral-cc/long-strategy']['format_fit'][0]
    felix_format['long'] = True
    with pytest.raises(RuntimeError, match='Felix Siauw Shorts'): deploy.backend_contract('http://local')
    felix_format['long'] = False
    payloads['/api/tiktok/config']['duplicate_guard_version']=1
    with pytest.raises(RuntimeError,match='guard is stale'):deploy.backend_contract('http://local')


@pytest.mark.parametrize('recovery', [False, True])
def test_readiness_accepts_the_effective_plan_for_each_compose_mode(monkeypatch, backend_payloads, recovery):
    monkeypatch.setenv('AUTO_VIRAL_CRON_LIFE_STORY_ENABLED', 'true')
    monkeypatch.setenv('AUTO_VIRAL_DAILY_PLAN_ENABLED', 'true')
    monkeypatch.setenv('AUTO_VIRAL_DAILY_SCHEDULED_SHORT_TARGET', '24')
    monkeypatch.setenv('AUTO_VIRAL_DAILY_PRIVATE_SHORT_TARGET', '0')
    monkeypatch.setenv('AUTO_VIRAL_DAILY_LONG_UPLOAD_TARGET', '3')
    safety = backend_payloads['/api/channel-safety/status']
    safety['active'] = recovery
    targets = {'scheduled_short': 0, 'private_short': 2, 'long': 0} if recovery else {
        'scheduled_short': 24, 'private_short': 0, 'long': 3}
    safety['recovery_plan'].update(active=recovery, daily_targets=targets)
    schedule = backend_payloads['/api/automation/viral-cc/schedule']
    story = dict(enabled=True, version=1, scope='cron_only', manual_requests_modified=False, local_only=True,
                 state='waiting_for_local_ollama', quota_lane='private_short' if recovery else 'scheduled_short',
                 restart_duplicate_guard=True, upload_quality_gates_preserved=True,
                 automatic_fallback=None, fallback_active=False)
    plan = dict(enabled=True, timezone='Asia/Jakarta', long_production_enabled=not recovery,
                total_target=sum(targets.values()), lanes={lane: {'target': target} for lane, target in targets.items()})
    schedule.update(daily_plan=plan, cron_life_story=story)

    assert deploy.backend_contract('http://local')['channel_recovery_active'] is recovery
    # Telegram uses the same backend readiness contract with no copy of cron settings.
    monkeypatch.delenv('AUTO_VIRAL_DAILY_PLAN_ENABLED')
    monkeypatch.delenv('AUTO_VIRAL_CRON_LIFE_STORY_ENABLED')
    assert deploy.backend_contract('http://local')['channel_recovery_active'] is recovery

    story['quota_lane'] = 'scheduled_short' if recovery else 'private_short'
    with pytest.raises(RuntimeError, match='Cron original life-story policy'):
        deploy.backend_contract('http://local')
    story['quota_lane'] = 'private_short' if recovery else 'scheduled_short'
    if recovery:
        story['fallback_active'] = True
        with pytest.raises(RuntimeError, match='Cron original life-story policy'):
            deploy.backend_contract('http://local')
        story['fallback_active'] = False

    # A correct daily total cannot hide a target in the wrong lane.
    scheduled, private = plan['lanes']['scheduled_short'], plan['lanes']['private_short']
    scheduled['target'], private['target'] = private['target'], scheduled['target']
    with pytest.raises(RuntimeError, match='Daily cron targets differ'):
        deploy.backend_contract('http://local')


def test_compose_command_includes_all_readiness_gates_and_shared_bot_image(tmp_path):
    compose=shutil.which('docker-compose')
    if not compose:pytest.skip('Compose CLI unavailable')
    env=tmp_path/'.env';env.write_text('FRONTEND_PORT=3033\n')
    child_env={**os.environ,'TIKTOK_AUTOMATIC_RETRY_ENABLED':'true'}
    result=subprocess.run([compose,'--env-file',str(env),'config','--format','json'],cwd=ROOT,env=child_env,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stderr
    services=json.loads(result.stdout)['services']
    backend,frontend,bot=(services[name] for name in ('backend','frontend','telegram-bot'))
    assert backend['build']['additional_contexts']['dependency-cache']==str(ROOT)
    for service, mode in ((backend, 'min'), (frontend, 'max')):
        cache = service['build']
        assert cache['cache_from'][0].startswith('type=local,src=./.build-cache/')
        assert f'mode={mode},reset=true' in cache['cache_to'][0]
    assert bot['image']==backend['image'] and 'build' not in bot
    assert frontend['depends_on']['backend']['condition']=='service_healthy'
    assert bot['depends_on']['backend']['condition']=='service_healthy'
    assert bot['depends_on']['frontend']['condition']=='service_healthy'
    cleanup=services['deployment-cache-cleanup']
    assert bot['depends_on']['deployment-cache-cleanup']['condition']=='service_completed_successfully'
    assert cleanup['image']==backend['image'] and 'build' not in cleanup
    assert cleanup['network_mode']=='none' and cleanup['read_only']
    assert cleanup['depends_on']['frontend']['condition']=='service_healthy'
    assert cleanup['depends_on']['backend']['condition']=='service_healthy'
    assert cleanup['entrypoint']==['python','/app/deployment_cache_cleanup.py']
    assert not bot.get('post_start')  # Healthcheck owns readiness; a killed hook must not abort `up`.
    assert 'deployment_runtime.py' in backend['healthcheck']['test'][2]
    assert 'deployment-health.cjs' in frontend['healthcheck']['test'][2]
    assert backend['environment']['TIKTOK_AUTOMATIC_RETRY_ENABLED']=='true'
    assert bot['environment']['FRONTEND_BASE']=='http://127.0.0.1:3033'
    assert all(row.get('read_only') for service in (backend,frontend,bot) for row in service['volumes'] if str(row['target']).startswith('/opt/clipforge-source/'))


def test_frontend_verifies_actual_served_assets_and_rejects_mixed_builds(tmp_path):
    if not shutil.which('node'):pytest.skip('Node unavailable')
    root=tmp_path/'frontend';(root/'scripts').mkdir(parents=True)
    shutil.copy2(ROOT/'frontend/scripts/deployment-health.cjs',root/'scripts/deployment-health.cjs')
    script=r'''
const fs=require('fs'),path=require('path'),assert=require('node:assert/strict');
for(const name of ['package.json','package-lock.json','next.config.ts','tsconfig.json','docker-entrypoint.sh','Dockerfile'])fs.writeFileSync(name,'{}');
for(const dir of ['app','public','.next/static'])fs.mkdirSync(dir,{recursive:true});
fs.writeFileSync('app/page.tsx','original source');
fs.writeFileSync('.next/BUILD_ID','build-a');
const js='jobDirectorRecovery history-four-columns jobPlatformQueue /reconcile dijadwalkan ulang otomatis pengaturan privasi tertunda jobAutomaticHandling Terjadwal otomatis Jadwal produksi cronActivityHeading Detail pemeriksaan cronDailyLanes studioSidebar connectionCard studioThemeToggle fbWorkspace facebook/uploads fbCreationColumn fbScheduleBar facebook/workspace fbAutopilot facebook/autopilot Buat dan upload video. Hasil video sendiri Buat video Tonton preview clipforge.facebook.pending-build overviewMetrics overviewRecentRow Semua produksi, satu tempat. Buka navigasi Sedang dipulihkan Rincian percobaan sebelumnya officeHQ /api/ai-office officeFloorRooms officeIncidentBoard officeWorkBoard officeWorkTools AI Office 3D office3dFloor officeWalker officeDioramaStage officePersonLabel officeSpeech Antrean langsung RYUUNDY / CREATIVE STUDIO officeTodoBoard officeTodoList officeTodoMood To-do kantor data-urgency worldX worldZ Aktifkan gerak';
const css='.outputWorkspacePane .jobList{grid-template-columns:repeat(4,minmax(0,1fr))}.clipGrid{grid-template-columns:repeat(3,minmax(0,1fr))}:root[data-theme=light]{color-scheme:light}';
const shell='studioSidebar overviewMetrics Buka navigasi';
const panels=js+' cacheMaintenancePanel /api/runtime/cache/cleanup felix_siauw_short Ust. Felix Siauw · Shorts jobTikTokPostReview Verifikasi posting ini Jeda susulan Pemulihan RYUUNDY Antrean publikasi Short YouTube /image-motion Peta adegan Pakai di storyboard Naskah lokal · Motion Comic Simpan ilustrasi panel';
fs.writeFileSync('.next/static/app.js',shell);fs.writeFileSync('.next/static/panels.js',panels);fs.writeFileSync('.next/static/app.css',css);
const deploy=require('./scripts/deployment-health.cjs');
deploy.build();deploy.prepare();
process.env.CLIPFORGE_VERIFY_SOURCE_DIR=process.cwd();deploy.prepare();
fs.writeFileSync('app/page.tsx','edited while building');
assert.throws(()=>deploy.prepare(),/source changed during build/);
fs.writeFileSync('app/page.tsx','original source');
fs.writeFileSync('.next/static/app.js','bad chunk');
assert.throws(()=>deploy.prepare(),/asset mismatch/);
fs.writeFileSync('.next/static/app.js',shell);
const responses={'/':'<script src="/_next/static/app.js"></script><link href="/_next/static/app.css"/>',
 '/deployment.json':fs.readFileSync('public/deployment.json','utf8'),
 '/_next/static/app.js':shell,'/_next/static/panels.js':panels,'/_next/static/app.css':css};
global.fetch=async url=>({ok:true,text:async()=>responses[new URL(url).pathname]});
(async()=>{
 await deploy.health();
 responses['/_next/static/app.js']='wrong served chunk';
 await assert.rejects(()=>deploy.health(),/Served assets differ/);
 responses['/_next/static/app.js']=shell;
 responses['/_next/static/panels.js']='wrong dynamic panel chunk';
 await assert.rejects(()=>deploy.health(),/Served assets differ/);
 responses['/_next/static/panels.js']=panels;
 responses['/deployment.json']='{"build_id":"old"}';
 await assert.rejects(()=>deploy.health(),/release mismatch/);
})().catch(error=>{console.error(error);process.exitCode=1});
'''
    result=subprocess.run(['node','-e',script],cwd=root,capture_output=True,text=True,timeout=20)
    assert result.returncode==0,result.stdout+result.stderr


def test_detached_start_waits_until_bot_preparation_and_exec_finish(monkeypatch,capsys):
    monkeypatch.setattr('sys.argv',['deployment_runtime.py','wait-ready'])
    monkeypatch.setenv('CLIPFORGE_SERVICE','telegram-bot')
    calls=[]
    def health(role):
        calls.append(role)
        if len(calls)<3:raise RuntimeError('entrypoint still preparing')
        return {'healthy':True,'role':role}
    monkeypatch.setattr(deploy,'health',health)
    monkeypatch.setattr(deploy.time,'sleep',lambda *a:None)
    deploy.main()
    assert calls==['telegram-bot']*3
    assert json.loads(capsys.readouterr().out)['healthy'] is True


def test_detached_start_timeout_never_reports_success(monkeypatch):
    monkeypatch.setattr('sys.argv',['deployment_runtime.py','wait-ready'])
    clock=iter([0,61])
    monkeypatch.setattr(deploy.time,'monotonic',lambda:next(clock))
    def fail(role):raise RuntimeError('bot failed to start')
    monkeypatch.setattr(deploy,'health',fail)
    with pytest.raises(RuntimeError,match='bot failed to start'):deploy.main()


def test_cinematic_rig_and_art_assets_are_covered_by_image_identity(project):
    package=project/'cinematic'
    (package/'assets').mkdir(parents=True)
    (package/'motion3d.py').write_text('GRAVITY = 9.8\n')
    (package/'assets/studio.json').write_text('{"id":"original-studio"}')
    result=deploy.build_manifest(project)
    assert {'cinematic/motion3d.py','cinematic/assets/studio.json'} <= result['files'].keys()
    (package/'assets/studio.json').write_text('{"id":"changed-studio"}')
    with pytest.raises(RuntimeError,match='Image source differs'):
        deploy.verify_manifest(project)


def test_invalid_cinematic_worker_is_refused_before_container_recreation(project):
    package=project/'cinematic';package.mkdir()
    (package/'blender_worker.py').write_text('def broken worker:')
    with pytest.raises(SyntaxError):deploy.build_manifest(project)
