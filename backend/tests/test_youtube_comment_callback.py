from types import SimpleNamespace
import api
import youtube_video_engagement as ledger
import youtube_video_engagement_browser as browser


def test_hook_passes_video_identity_text_and_saved_intent_to_publisher(monkeypatch):
    monkeypatch.setenv('YOUTUBE_SHORTS_AUTO_COMMENT_PIN','true')
    monkeypatch.setattr(api,'youtube_upload_is_long_form',lambda row:False)
    monkeypatch.setattr(api,'youtube_upload_belongs_to_scheduled_run',lambda row:True)
    observed=[]
    def native(video_id,*,comment_text,checkpoint,state):
        observed.append((video_id,comment_text,state))
        return dict(video_id=video_id,comment_id='UgAbc123XYZabcdefghijk',comment_confirmed=True,pinned=True,comment_text=comment_text)
    monkeypatch.setattr(browser,'publish',native)
    def publish(video_id,*,comment_text,caption,checkpoint,action):
        return action(comment_text=comment_text,checkpoint=lambda **kwargs:None,state=dict(video_id=video_id,comment_submission_started=True))
    monkeypatch.setattr(ledger,'publish',publish)
    row=SimpleNamespace(dry_run=False,visibility='public',video_url='https://www.youtube.com/watch?v=AbCdEfGh123',title='Creator story',description='Context')
    proof=api.youtube_short_auto_comment_pin(row)
    assert proof['pinned'] and observed[0][0]=='AbCdEfGh123'
    assert observed[0][1] and observed[0][2]['comment_submission_started'] is True


def test_native_video_automation_is_not_enabled_by_default(monkeypatch):
    monkeypatch.delenv('YOUTUBE_SHORTS_AUTO_COMMENT_PIN',raising=False)
    assert api.youtube_short_auto_comment_pin(SimpleNamespace()) is None
