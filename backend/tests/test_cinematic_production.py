import copy
import json
import math

import pytest

from cinematic.compiler import UnsupportedAction, compile_storyboard
from cinematic.director import author_storyboard, _scene, _characters
from cinematic.evidence import motion_checks, video_checks
from cinematic.motion3d import sample_action, ik, planted_foot
from cinematic.production import acceptance_gate, blender_binary, source_identity
from cinematic.schema import SemanticAction


def story():
    return author_storyboard('Anak jatuh dari sepeda lalu dibantu orang lain',use_llm=False)[0]


@pytest.mark.parametrize('action',['walk','run','ride','lose_balance','fall','land','help_stand','emotional','stand','kneel'])
def test_sampled_library_has_reachable_ground_safe_contacts(action):
    rows=[dict(sample_action(action,n/30),shot=1) for n in range(150)]
    checks=motion_checks(rows)
    assert checks['passed'],checks


def test_planted_foot_stays_in_world_coordinates_while_root_advances():
    first,stance=planted_foot(.08,'L',.75,.96)
    last,still_stance=planted_foot(.48,'L',.75,.96)
    assert stance and still_stance and math.dist(first,last)<1e-9


def test_ik_reports_unreachable_contacts_and_handles_inner_reach():
    knee,end,error=ik((0,0,0),(10,0,0),.55,.52)
    assert error>8 and math.isclose(math.dist((0,0,0),knee),.55)
    assert all(math.isfinite(x) for x in ik((0,0,0),(0,0,0),.55,.52)[0])


def test_contact_qc_rejects_fake_hand_contact_and_sliding():
    rows=[dict(sample_action('ride',n/30),shot=1) for n in range(20)]
    broken=copy.deepcopy(rows)
    broken[10]['actors']['c1']['joints']['handL']=(100,0,0)
    assert 'broken_hand_or_pedal_contact' in motion_checks(broken)['failures']
    rows=[dict(sample_action('walk',n/30),shot=1) for n in range(15)]
    rows[5]['actors']['c1']['joints']['footL']=(5,0,.085)
    assert 'sliding_stance_foot' in motion_checks(rows)['failures']


def test_fall_is_ballistic_then_settles_without_float():
    height=lambda t:sample_action('fall',t)['actors']['c1']['joints']['pelvis'][2]
    assert height(.05)>height(0.)
    assert height(.40)<height(.25)
    assert height(1.)==height(4.)==.38
    row=sample_action('fall',2.)
    assert row['impact']
    assert all(abs(row['actors']['c1']['joints'][f'foot{s}'][2]-.085)<1e-6 for s in ('L','R'))


def test_help_clip_synchronizes_contact_and_planted_rise():
    for t in (1.,2.,3.,4.5):
        state=sample_action('help_stand',t)
        assert math.dist(state['actors']['c1']['joints']['handL'],state['actors']['c2']['joints']['handR'])<1e-6
    for actor in ('c1','c2'):
        start=sample_action('help_stand',1.)['actors'][actor]['joints']['footL']
        end=sample_action('help_stand',4.5)['actors'][actor]['joints']['footL']
        assert math.dist(start,end)<1e-6


def test_compiler_rejects_unsupported_actions_and_llm_joint_coordinates():
    board=story()
    board.scenes[0].semantic_actions[0].action='carry_elephant'
    with pytest.raises(UnsupportedAction,match='unsupported action'):compile_storyboard(board)
    board=story();board.scenes[0].action_keyframes[0].pose={'elbowL':900}
    with pytest.raises(UnsupportedAction,match='coordinates'):compile_storyboard(board)


def test_compiler_does_not_add_bicycle_to_unrelated_topic():
    board=story()
    for scene in board.scenes:
        scene.semantic_actions=[SemanticAction(actor='c1',action='walk')]
    shots=compile_storyboard(board)
    assert all(shot['persist_bike'] is None and shot['action']=='walk' for shot in shots)


def test_director_never_substitutes_an_unknown_opening_with_bicycle():
    chars=_characters([{'name':'A','role':'tokoh','appearance':'rambut pendek'}],'buku')
    with pytest.raises(ValueError,match='Unsupported semantic action'):
        _scene({'body_action':'membaca buku','narration':'Tokoh sedang membaca buku yang baru.'},0,'buku',chars)
    with pytest.raises(ValueError,match='no unrelated fallback'):
        author_storyboard('Seorang koki memasak sup',use_llm=False)


def test_compiler_preserves_bicycle_and_companion_after_introduction():
    shots=compile_storyboard(story())
    assert shots[-1]['persist_bike']
    assert 'c2' in shots[-1]['companions']
    assert shots[-1]['action']=='emotional'


def test_acceptance_requires_real_current_artifacts_and_visual_review(tmp_path):
    path=tmp_path/'acceptance.json'
    with pytest.raises(RuntimeError,match='have not passed'):acceptance_gate(path)
    path.write_text(json.dumps({'source_identity':'old','passed':True}))
    with pytest.raises(RuntimeError,match='stale'):acceptance_gate(path)
    path.write_text(json.dumps({'source_identity':source_identity(),'passed':True}))
    with pytest.raises(RuntimeError,match='art and motion review'):acceptance_gate(path)
    path.write_text(json.dumps({'source_identity':source_identity(),'passed':True,'visual_review':'reviewed','visual_passed':True,'tests':{}}))
    with pytest.raises(RuntimeError,match='six'):acceptance_gate(path)


def test_missing_blender_never_calls_legacy_renderer(monkeypatch):
    monkeypatch.setenv('CINEMATIC_BLENDER_BIN','/missing/clipforge/blender')
    with pytest.raises(RuntimeError,match='No primitive fallback'):blender_binary()


def test_encoded_qc_detects_a_black_cut_even_in_a_valid_mp4(tmp_path):
    import cv2
    import numpy as np
    output=tmp_path/'black-cut.mp4'
    writer=cv2.VideoWriter(str(output),cv2.VideoWriter_fourcc(*'mp4v'),12,(90,160))
    for n in range(24):
        frame=np.full((160,90,3),100+n,dtype=np.uint8)
        if n==12:frame[:]=0
        writer.write(frame)
    writer.release()
    checks=video_checks(output,expected_frames=24,fps=12,size=(90,160))
    assert not checks['passed'] and checks['black_frames']==[12]


def test_topic_cache_mismatch_stops_before_tts_or_render(tmp_path,monkeypatch):
    from cinematic import pipeline
    (tmp_path/'storyboard.json').write_text(story().model_dump_json())
    calls=[]
    monkeypatch.setattr(pipeline,'generate_from_storyboard',lambda *a,**kw:calls.append(True))
    with pytest.raises(ValueError,match='another topic'):
        pipeline.generate('Seorang anak membaca buku',tmp_path)
    assert not calls


def test_production_hold_stops_before_audio_and_legacy_renderer(tmp_path,monkeypatch):
    from cinematic import pipeline,production
    monkeypatch.setattr(production,'verify_backend',lambda:{'backend':'blender'})
    monkeypatch.setenv('CINEMATIC_ACCEPTANCE_REPORT',str(tmp_path/'missing.json'))
    def unexpected(*args,**kwargs):raise AssertionError('render/audio started before acceptance gate')
    monkeypatch.setattr(pipeline,'build_audio',unexpected)
    monkeypatch.setattr(pipeline,'render_scenes',unexpected)
    with pytest.raises(RuntimeError,match='have not passed'):
        pipeline.generate_from_storyboard(story(),tmp_path/'output')


def test_director_preserves_requested_model_and_does_not_replace_failure(monkeypatch):
    from cinematic import director
    calls=[]
    def fail(topic,model=None):
        calls.append((topic,model))
        raise ConnectionError('offline')
    monkeypatch.setattr(director,'_llm_story',fail)
    with pytest.raises(RuntimeError,match='no unrelated story'):
        director.author_storyboard('Orang menyeberang taman',model='requested-local-model')
    assert calls==[('Orang menyeberang taman','requested-local-model')]


def test_qc_checks_blender_bones_and_shoe_orientation_beyond_target_coordinates():
    row=dict(sample_action('walk',.2),shot=1)
    row['actors']['c1']['rig_endpoint_error']=.05
    assert 'blender_rig_differs_from_motion_targets' in motion_checks([row])['failures']
    row['actors']['c1']['rig_endpoint_error']=0.
    row['actors']['c1']['rig_foot_directions']={'L':[.19,0,.03]}
    assert 'shoe_not_level_with_contact_plane' in motion_checks([row])['failures']


def test_uncontrolled_crowd_and_actor_selection_are_rejected():
    board=story()
    board.characters.append(board.characters[1].model_copy(update={'id':'c3','identity_seed':'third-actor'}))
    board.scenes[0].character_reference.append('c3')
    with pytest.raises(UnsupportedAction,match='two actors'):
        compile_storyboard(board)
    chars=_characters([{'name':'A','role':'tokoh','appearance':'rambut pendek'}],'taman')
    with pytest.raises(ValueError,match='actor selection'):
        _scene({'body_action':'berjalan di taman','action':'walk','actor_index':1},0,'taman',chars)


def test_semantic_contract_does_not_silently_ignore_llm_coordinates():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        SemanticAction(actor='c1',action='walk',joint_coordinates={'knee':999})


def test_visual_identity_changes_with_render_dependencies_not_orchestration(tmp_path,monkeypatch):
    from cinematic import production
    (tmp_path/'assets').mkdir()
    for relative in ('motion3d.py','blender_worker.py','assets/studio.json'):
        (tmp_path/relative).write_text('original')
    monkeypatch.setattr(production,'HERE',tmp_path)
    first=production.source_identity()
    (tmp_path/'pipeline.py').write_text('orchestration is verified by the application image manifest')
    assert production.source_identity()==first
    (tmp_path/'motion3d.py').write_text('changed motion')
    assert production.source_identity()!=first


def test_packaged_evidence_is_portable_and_does_not_release_visual_hold(monkeypatch):
    from cinematic import production
    monkeypatch.delenv('CINEMATIC_ACCEPTANCE_REPORT',raising=False)
    report=production.verify_packaged_evidence()
    assert report['passed'] and set(report['tests'])==set('ABCDEF')
    assert report['visual_review']=='reviewed' and report['visual_passed'] is False
    with pytest.raises(RuntimeError,match='art and motion review'):
        production.acceptance_gate(production.HERE/'assets/acceptance/manifest.json')


def test_git_export_contains_required_acceptance_artifacts(tmp_path, monkeypatch):
    import shutil
    import subprocess
    from cinematic import production
    root = production.HERE.parent.parent
    # Include pending non-ignored additions, as a new commit will. A broad media
    # ignore must never silently leave required fixtures only on the build host.
    candidates = set(subprocess.check_output(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard'],
        cwd=root, text=True).splitlines())
    package = tmp_path / 'cinematic'
    required = [*production.VISUAL_FILES, 'assets/acceptance/manifest.json',
                *(f'assets/acceptance/{name}.mp4' for name in 'ABCDEF')]
    for relative in required:
        assert f'backend/cinematic/{relative}' in candidates, relative
        destination = package / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(production.HERE / relative, destination)
    monkeypatch.setattr(production, 'HERE', package)
    assert production.verify_packaged_evidence()['passed'] is True
    with pytest.raises(RuntimeError, match='art and motion review'):
        production.acceptance_gate(package / 'assets/acceptance/manifest.json')


def test_existing_operator_acceptance_hold_has_priority_over_bundled_evidence(tmp_path,monkeypatch):
    from cinematic import production
    package=tmp_path/'cinematic';package.mkdir()
    monkeypatch.setattr(production,'HERE',package)
    monkeypatch.delenv('CINEMATIC_ACCEPTANCE_REPORT',raising=False)
    persisted=tmp_path/'data/cinematic/acceptance.json';persisted.parent.mkdir(parents=True)
    persisted.write_text('{"hold":"operator"}')
    assert production.default_acceptance_report()==persisted
    with pytest.raises(RuntimeError):production.acceptance_gate(persisted)
    assert persisted.read_text()=='{"hold":"operator"}'
