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
    result=cleanup(root,min_free_gb=0)
    assert not cache.exists() and result['freed_bytes']==500
    assert all((root/'backend'/name/'preserved').is_file() for name in ('data','outputs','uploads'))
    assert cleanup(root,min_free_gb=0)['existed'] is False


def test_keeps_a_warm_cache_while_the_disk_has_room(tmp_path):
    root=project(tmp_path);cache=root/'.build-cache';cache.mkdir()
    (cache/'layer').write_bytes(b'cache'*100)
    result=cleanup(root,min_free_gb=0.0001)
    assert cache.is_dir() and result['freed_bytes']==0 and result['existed'] is True
    assert result['kept']==str(cache) and result['free_bytes']>=result['min_free_bytes']
    assert (root/'backend/data/preserved').is_file()


def test_environment_threshold_overrides_the_default(tmp_path,monkeypatch):
    root=project(tmp_path);cache=root/'.build-cache';cache.mkdir()
    (cache/'layer').write_bytes(b'cache'*100)
    monkeypatch.setenv('CLIPFORGE_BUILD_CACHE_MIN_FREE_GB','0')
    assert cleanup(root)['freed_bytes']==500 and not cache.exists()


def test_refuses_a_substituted_top_level_cache_or_wrong_mount(tmp_path):
    root=project(tmp_path)
    (root/'.build-cache').symlink_to(root/'backend/data',target_is_directory=True)
    with pytest.raises(RuntimeError,match='symlink'):cleanup(root)
    assert (root/'backend/data/preserved').is_file()
    with pytest.raises(RuntimeError,match='outside'):cleanup(tmp_path/'missing')
