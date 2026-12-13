from pathlib import Path
import pytest
from deployment_cache_cleanup import cleanup


def project(tmp_path):
    for name in ('AGENTS.md','docker-compose.yml'):(tmp_path/name).write_text('fixture')
    for name in ('data','outputs','uploads'):
        path=tmp_path/'backend'/name;path.mkdir(parents=True)
        (path/'preserved').write_text('identity, model or publication evidence')
    return tmp_path


def test_removes_entire_cache_and_never_follows_a_link_to_runtime_data(tmp_path):
    root=project(tmp_path);cache=root/'.build-cache';cache.mkdir()
    (cache/'layer').write_bytes(b'cache'*100)
    (cache/'runtime-link').symlink_to(root/'backend/data',target_is_directory=True)
    result=cleanup(root)
    assert not cache.exists() and result['freed_bytes']==500
    assert all((root/'backend'/name/'preserved').is_file() for name in ('data','outputs','uploads'))
    assert cleanup(root)['existed'] is False


def test_refuses_a_substituted_top_level_cache_or_wrong_mount(tmp_path):
    root=project(tmp_path)
    (root/'.build-cache').symlink_to(root/'backend/data',target_is_directory=True)
    with pytest.raises(RuntimeError,match='symlink'):cleanup(root)
    assert (root/'backend/data/preserved').is_file()
    with pytest.raises(RuntimeError,match='outside'):cleanup(tmp_path/'missing')
