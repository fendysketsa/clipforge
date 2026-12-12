import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import api
import channel_safety
import youtube_private_publication


def test_persisted_pause_blocks_creation_execution_and_publication():
    channel_safety.YOUTUBE_UPLOAD_CONTROL_PATH.write_text(json.dumps({'paused': True}))
    with pytest.raises(HTTPException) as error:
        api.create_youtube_upload_record('missing-job', SimpleNamespace(dry_run=False))
    assert error.value.status_code == 409
    reason = channel_safety.youtube_upload_pause_reason()
    assert api.youtube_upload_content_issue(SimpleNamespace(dry_run=False)) == reason
    assert youtube_private_publication.gate_reason() == reason


@pytest.mark.parametrize('content', ['{', '[]', '{"paused": "false"}'])
def test_invalid_pause_control_holds_uploads(content):
    channel_safety.YOUTUBE_UPLOAD_CONTROL_PATH.write_text(content)
    assert channel_safety.youtube_upload_pause_reason()


def test_missing_or_explicitly_released_pause_keeps_existing_behavior():
    assert channel_safety.youtube_upload_pause_reason() is None
    channel_safety.YOUTUBE_UPLOAD_CONTROL_PATH.write_text('{"paused": false}')
    assert channel_safety.youtube_upload_pause_reason() is None
