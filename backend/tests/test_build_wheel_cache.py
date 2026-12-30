import hashlib
import json
from pathlib import Path
import pytest
import build_wheel_cache as cache


def fixture(tmp_path):
    source=tmp_path/'cache';source.mkdir()
    name='example-1.0-py3-none-any.whl';payload=b'complete verified wheel payload'
    (source/name).write_bytes(payload)
    row=dict(filename=name,sha256=hashlib.sha256(payload).hexdigest(),size=len(payload),
        source_url='https://files.pythonhosted.org/packages/example.whl')
    (source/'manifest.json').write_text(json.dumps(dict(schema=1,wheels=[row])))
    return source,row,payload


def test_empty_cache_is_a_supported_cold_build(tmp_path):
    assert cache.stage(tmp_path/'absent',tmp_path/'stage')==0
    assert list((tmp_path/'stage').iterdir())==[]


def test_verified_wheel_is_copied_without_changing_the_read_only_source(tmp_path):
    source,row,payload=fixture(tmp_path)
    assert cache.stage(source,tmp_path/'stage')==1
    assert (tmp_path/'stage'/row['filename']).read_bytes()==payload
    assert (source/row['filename']).read_bytes()==payload


def test_corrupt_payload_cannot_be_offered_to_pip(tmp_path):
    source,row,_=fixture(tmp_path);(source/row['filename']).write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='checksum mismatch'):cache.stage(source,tmp_path/'stage')
    assert list((tmp_path/'stage').iterdir())==[]


@pytest.mark.parametrize('source_url',[
    'https://download.pytorch.org/whl/cu128/example.whl',
    'https://download-r2.pytorch.org/whl/cu128/example.whl',
])
def test_official_pytorch_hosts_are_trusted_wheel_sources(tmp_path,source_url):
    source,row,_=fixture(tmp_path);row['source_url']=source_url
    (source/'manifest.json').write_text(json.dumps(dict(schema=1,wheels=[row])))
    assert cache.stage(source,tmp_path/'stage')==1


@pytest.mark.parametrize('change',[
    {'filename':'../outside.whl'},
    {'source_url':'https://untrusted.invalid/example.whl'},
    {'source_url':'https://attacker@files.pythonhosted.org/example.whl'},
    {'source_url':'https://download.pytorch.org.attacker.invalid/example.whl'},
    {'source_url':'http://download.pytorch.org/whl/cu128/example.whl'},
])
def test_untrusted_manifest_cannot_escape_the_build_cache(tmp_path,change):
    source,row,_=fixture(tmp_path);row.update(change)
    (source/'manifest.json').write_text(json.dumps(dict(schema=1,wheels=[row])))
    with pytest.raises(ValueError,match='identity'):cache.stage(source,tmp_path/'stage')


def test_cache_symlink_cannot_read_files_outside_the_manifest_directory(tmp_path):
    source,row,payload=fixture(tmp_path);(source/row['filename']).unlink()
    outside=tmp_path/'outside';outside.write_bytes(payload);(source/row['filename']).symlink_to(outside)
    with pytest.raises(ValueError,match='symlinked'):cache.stage(source,tmp_path/'stage')


def test_root_build_context_only_allows_disposable_wheel_cache():
    root=Path(__file__).resolve().parents[2]
    patterns=[line for line in (root/'.dockerignore').read_text().splitlines() if line and not line.startswith('#')]
    assert patterns == [
        '**',
        '!.build-cache/',
        '.build-cache/*',
        '!.build-cache/wheels/',
        '!.build-cache/wheels/**',
    ]
