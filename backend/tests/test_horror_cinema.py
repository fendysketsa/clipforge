from dataclasses import replace
import json
from pathlib import Path
import wave

import pytest

import horror_cinema as horror
import long_animate as long
from llm import AIConfig


def storyboard():
    scenes=[long.AnimateScene(index=i+1,title=f'Bagian {i+1}',
        narration=('Saka menahan radio di tangan sambil mendengarkan langkah kaki yang berhenti di balik pintu. '
                   'Mira menunjukkan bekas jelaga sebagai petunjuk bahwa suara itu sedang meniru penghuni stasiun. '
                   'Ia memilih tetap bersama temannya, lalu mematikan tombol pemancar dengan hati-hati. '
                   'Suara itu kembali memanggil namanya.'),
        visual_prompt='An adult radio technician holds the radio beside a closed wooden door.',
        on_screen_text='',camera_motion='push_in',color_mood='teal moonlight',
        narrative_role='cold_open' if i==0 else 'payoff_conclusion' if i==23 else 'development',
        shot_prompts=['An adult radio technician holds the radio beside a closed wooden door.'],
        duration=25) for i in range(24)]
    return long.AnimateStoryboard('Pintu Ketujuh','Suara dari radio mati','Memilih yang masih hidup',
        'Original 3D animation','Saka: adult technician in a brown jacket.',scenes)


def test_horror_is_explicit_and_request_scoped_without_changing_existing_routes(monkeypatch):
    monkeypatch.setenv('LONG_ANIMATE_VIDEO_PROVIDER','off')
    assert not horror.selected('Tulisan umum tentang film horor.')
    assert horror.selected('/horor\nCerita baru')
    assert horror.selected(horror.mark('### ADEGAN 1\nNARASI: Cerita.'))
    with pytest.raises(RuntimeError):
        with horror.context():
            assert long._video_provider()=='wan_local'
            raise RuntimeError('interrupt')
    assert not horror.active() and long._video_provider()=='off'


def test_remote_planning_cannot_silently_enter_local_horror():
    with pytest.raises(ValueError,match='lokal'):
        horror.local_planner(AIConfig(enabled=True,base_url='https://paid.example/v1',model='writer'))
    horror.local_planner(AIConfig(enabled=True,base_url='http://127.0.0.1:11434/v1',model='writer'))


def test_local_writer_auto_selection_preserves_operator_config_and_avoids_vision_or_embedding(monkeypatch):
    import facebook_visual_quality as quality
    monkeypatch.setattr(quality,'call',lambda path:dict(models=[
        dict(name='qwen3-vl:4b-instruct-q4_K_M',size=3_300_000_000),
        dict(name='nomic-embed-text:latest',size=100_000_000),
        dict(name='llama3.2-id:latest',size=2_000_000_000)]))
    saved=AIConfig(enabled=True,base_url='https://operator.example/v1',model='operator-model',api_key='saved-key')
    local=horror.planner_config(saved)
    assert local.model=='llama3.2-id:latest' and local.base_url=='http://127.0.0.1:11434/v1'
    assert local.api_key=='' and saved.api_key=='saved-key' and saved.model=='operator-model'


def test_missing_local_writer_never_falls_back_to_the_configured_remote(monkeypatch):
    import facebook_visual_quality as quality
    monkeypatch.setattr(quality,'call',lambda path:dict(models=[]))
    with pytest.raises(ValueError,match='tanpa memakai provider berbayar'):
        horror.planner_config(AIConfig(enabled=True,base_url='https://operator.example/v1',model='writer'))


def test_horror_arc_has_no_gaps_and_does_not_copy_reference_plot():
    assert horror.BEATS[0][0]==0 and horror.BEATS[-1][1]==600
    assert all(first[1]==second[0] for first,second in zip(horror.BEATS,horror.BEATS[1:]))
    assert 'Warung Setan' not in horror.DEFAULT_PREMISE
    assert 'memilih' in horror.DEFAULT_PREMISE
    with pytest.raises(ValueError,match='utuh'):horror.direct(replace(storyboard(),scenes=storyboard().scenes[:3]))


def test_ten_minute_horror_shots_cover_exactly_18000_frames_without_long_still_tails():
    with horror.context():
        board=horror.direct(storyboard())
        shots=long.plan_storyboard_shots(board)
        transition=long._transition_seconds()
    assert all(1<=shot.duration<=8.05 for shot in shots)
    assert all(shot.duration*30==pytest.approx(round(shot.duration*30)) for shot in shots)
    assert sum(round(shot.duration*30) for shot in shots)-round(transition*30)*(len(shots)-1)==18000
    assert all('3D' in shot.visual_prompt for shot in shots)


def test_short_narration_never_stretches_to_ten_minutes():
    assert horror.measured_timing([24]*24)==600
    with pytest.raises(ValueError,match='tanpa freeze'):horror.measured_timing([10]*24)
    with pytest.raises(ValueError,match='tanpa freeze'):horror.measured_timing([35]*24)


def test_soundscape_is_original_bounded_and_cues_match_story_actions(tmp_path):
    board=storyboard();shots=long.plan_storyboard_shots(replace(board,scenes=board.scenes[:1]))
    music,cues=horror.soundscape(board,shots,tmp_path,25,.4)
    with wave.open(str(music.path)) as stream:
        assert stream.getframerate()==48000 and stream.getnframes()==25*48000
        assert stream.getsampwidth()==2
    assert music.source_url.startswith('local://')
    assert all(cue.kind=='footstep' for cue in cues)
    assert all(0<=cue.time<25 for cue in cues)


def test_horror_normalization_is_widescreen_ten_minutes_and_keeps_review_hold(monkeypatch):
    import api
    request=api.ClipJobRequest(clip_mode='long_animate',script_text='/horor\nPintu Ketujuh',
        compilation_target_seconds=180,story_aspect_ratio='9:16',auto_upload_youtube=True,
        ai_base_url='http://127.0.0.1:11434/v1',ai_model='local-writer')
    normalized=api.normalize_job_request(request)
    assert normalized.compilation_target_seconds==600 and normalized.story_aspect_ratio=='16:9'
    assert normalized.publication_review_required and not normalized.auto_upload_youtube
    environment=api.clipper_worker_environment(normalized)
    assert environment['LONG_ANIMATE_VIDEO_PROVIDER'] in {'local_free','off'}
    assert api.clipper_worker_environment(api.ClipJobRequest(clip_mode='long_animate'))['LONG_ANIMATE_VIDEO_PROVIDER']!='wan_local'


def test_horror_renderer_context_survives_directed_script_and_restores_geometry(monkeypatch,tmp_path):
    captured=[]
    def render(script,*args,**kwargs):
        captured.append((long._video_provider(),long._output_geometry(),script))
        return tmp_path/'out.mp4',{}
    monkeypatch.setattr(long,'_render_long_animate',render)
    with long.output_aspect_ratio('9:16'):
        long.render_long_animate(horror.mark('### ADEGAN 1\nNARASI: Fiksi.'),tmp_path,AIConfig(enabled=False))
        assert long._output_geometry()[0]=='9:16'
    assert captured[0][0]=='wan_local' and captured[0][1]==('16:9',1920,1080)
    assert not horror.active()


def test_approved_keyframe_cannot_bypass_subject_animation(tmp_path,monkeypatch):
    import facebook_3d_motion as motion
    image=tmp_path/'approved.png';image.write_bytes(b'approved raster')
    shot=long.plan_storyboard_shots(storyboard())[0]
    calls=[]
    def render(source,output,prompt,frames,seed,**kwargs):
        calls.append((source,frames));Path(output).write_bytes(b'neural');return {'frames':frames}
    monkeypatch.setattr(motion,'render_shot',render)
    with horror.context():result=long.generate_motion_video(shot,image,tmp_path)
    assert calls==[(image,round(shot.duration*30))]
    assert result.is_file() and shot.motion_provider=='local_wan_vace_horror_3d'


def test_cached_image_is_not_overwritten_by_approved_source_on_resume(tmp_path,monkeypatch):
    import facebook_visual_quality as quality
    import facebook_film as film
    image=tmp_path/'image.png';approved=tmp_path/'source.png';approved.write_bytes(b'approved')
    shot=long.plan_storyboard_shots(storyboard())[0];generated=[]
    def generate(prompt,path,seed,aspect):generated.append(seed);Path(path).write_bytes(b'repaired')
    calls=[]
    def review(*args,**kwargs):
        calls.append(True)
        if len(calls)==1:raise quality.VisualQualityRejected(dict(defects=['Detached fragment.']))
        return {'result':{'confidence':.95}}
    monkeypatch.setattr(film,'generate_image',generate);monkeypatch.setattr(quality,'review',review)
    horror.checked_image(shot,image,'3D',approved_source=approved)
    horror.checked_image(shot,image,'3D',approved_source=approved)
    assert image.read_bytes()==b'repaired' and len(generated)==1
    assert approved.read_bytes()==b'approved'


def test_failed_horror_motion_is_never_padded_with_a_frozen_tail(tmp_path,monkeypatch):
    import facebook_graphics as graphics
    shot=long.plan_storyboard_shots(storyboard())[0]
    monkeypatch.setattr(graphics,'probe',lambda path:dict(width=1920,height=1080,nb_read_frames='2'))
    with horror.context(),long.output_aspect_ratio('16:9'),pytest.raises(long.LongAnimateVideoError,match='freeze'):
        long.render_motion_shot_video(shot,tmp_path/'short.mp4',tmp_path)


def test_different_horror_stories_have_separate_persistent_checkpoints(tmp_path):
    with long.animate_work_directory(tmp_path,'/horor\nPintu Ketujuh') as one:first=one[0]
    with long.animate_work_directory(tmp_path,'/horor\nRadio Terakhir') as two:second=two[0]
    with long.animate_work_directory(tmp_path,'/horor\nPintu Ketujuh') as again:assert again[0]==first
    assert first!=second


def test_horror_failure_keeps_completed_segments_even_if_legacy_cleanup_is_enabled(tmp_path,monkeypatch):
    monkeypatch.setenv('LONG_ANIMATE_CLEANUP_ON_ERROR','true')
    with pytest.raises(RuntimeError):
        with long.animate_work_directory(tmp_path,'/horor\nPintu Ketujuh') as (root,clips,scenes):
            checkpoint=scenes/'001.mp4';checkpoint.write_bytes(b'completed')
            raise RuntimeError('power interruption')
    assert checkpoint.read_bytes()==b'completed'


def test_horror_resume_uses_identical_script_and_detects_corruption(tmp_path):
    calls=[]
    def expand(*args,**kwargs):calls.append(True);return horror.mark('JUDUL: Pintu Ketujuh'),{'expanded':True}
    before=horror.prepared_script('/horor\nPintu Ketujuh',tmp_path,AIConfig(),expand)
    # The normal renderer writes this normalized text again; the checkpoint
    # must remain valid across that write and a later process restart.
    (tmp_path/'production_script.txt').write_text(before[0].strip()+'\n')
    assert horror.prepared_script('/horor\nPintu Ketujuh',tmp_path,AIConfig(),expand)==before
    assert len(calls)==1
    (tmp_path/'production_script.txt').write_text('changed')
    with pytest.raises(ValueError,match='cerita tidak berganti'):
        horror.prepared_script('/horor\nPintu Ketujuh',tmp_path,AIConfig(),expand)
    assert len(calls)==1


def test_horror_voice_resume_reuses_exact_audio_timing_and_word_boundaries(tmp_path,monkeypatch):
    scene=storyboard().scenes[0];calls=[];voice=tmp_path/'trim.wav'
    def synthesize(scene,root):
        calls.append(True);voice.write_bytes(b'voice performance')
        scene.speech_words=[dict(text='Saka',start=0,end=.4)]
        return voice,'edge_neural:test'
    monkeypatch.setattr(long,'synthesize_narration',synthesize)
    monkeypatch.setattr(long,'trim_voice_silence',lambda scene,path,root:path)
    monkeypatch.setattr(long,'_media_duration',lambda path:24.125)
    original=long._synthesize_and_trim_scene(scene,tmp_path,cache_horror=True)
    resumed=storyboard().scenes[0]
    again=long._synthesize_and_trim_scene(resumed,tmp_path,cache_horror=True)
    assert len(calls)==1 and again[2]==original[2] and resumed.speech_words==scene.speech_words
    voice.write_bytes(b'corrupted')
    long._synthesize_and_trim_scene(storyboard().scenes[0],tmp_path,cache_horror=True)
    assert len(calls)==2


def test_actual_original_horror_script_has_complete_reviewable_ten_minute_plan():
    root=Path(__file__).resolve().parents[2]/'reports/horror-long-20261203/production'
    if not root.is_dir():pytest.skip('Local production evidence is not bundled in CI')
    script=(root/'Pintu-Ketujuh.script.txt').read_text()
    assert len(script)<30000 and horror.selected(script)
    board=horror.direct(long._fallback_storyboard(script))
    assert len(board.scenes)==24 and sum(len(scene.narration.split()) for scene in board.scenes)>=950


def test_horror_preview_keeps_local_route_and_can_be_restored_after_editing(monkeypatch,tmp_path):
    import api
    import facebook_film as film
    monkeypatch.setattr(api,'OUTPUTS_DIR',tmp_path)
    monkeypatch.setenv('LONG_ANIMATE_STORYBOARD_PREVIEW_IMAGES','false')
    monkeypatch.setattr(film,'require_provider',lambda:None)
    monkeypatch.setattr(long,'_fallback_storyboard',lambda script:storyboard())
    sections='\n\n'.join(f'### ADEGAN {i+1}\nVISUAL: Saka holds the radio beside a wooden door.\nNARASI: '+scene.narration
        for i,scene in enumerate(storyboard().scenes))
    monkeypatch.setattr(long,'expand_story_outline',lambda *args,**kwargs:(horror.mark(sections),{'profile':'horror'}))
    request=api.StoryboardPreviewRequest(story_text='/horor\nPintu Ketujuh',ai_base_url='http://127.0.0.1:11434/v1',
        ai_model='local-writer',story_aspect_ratio='9:16',target_duration_seconds=300,procedural_story=False)
    result=api.build_storyboard_preview(request)
    assert result.animation_mode=='local_wan_vace_horror_3d' and result.story_aspect_ratio=='16:9'
    assert result.image_provider.provider=='local_z_image_turbo'
    assert horror.selected(result.production_script)
    assert (tmp_path/'storyboards'/result.storyboard_id/'horror-profile.json').is_file()
