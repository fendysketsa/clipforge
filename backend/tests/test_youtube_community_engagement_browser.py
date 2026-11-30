"""Native DOM checks; all requests are fulfilled locally or aborted."""
from copy import deepcopy
import json
import shutil

import pytest

import youtube_community as community
import youtube_community_content as content
import youtube_community_engagement as policy
import youtube_community_engagement_browser as browser

URL = 'https://www.youtube.com/post/UgkxFixtureCommunity000001'
COMMENT = 'UgxFixtureComment0000000001'

HTML = '''<!doctype html><style>
body{margin:0}ytd-backstage-post-renderer,ytd-comments,ytd-comments-header-renderer,ytd-comment-simplebox-renderer,
ytd-comment-thread-renderer,ytd-comment-view-model,ytd-pinned-comment-badge-renderer{display:block;padding:8px}
ytd-comment-thread-renderer{border:1px solid #aaa}button{min-height:30px}[hidden]{display:none!important}
[contenteditable]{border:1px solid #aaa;min-height:40px}
</style><ytd-backstage-post-renderer><a id="author-text" href="/@ryuundy88">RYUUNDY</a>
<div id="content-text"></div><ytd-backstage-image-renderer><img></ytd-backstage-image-renderer>
<div id="like-button"><button id="post-like" aria-pressed="false">Like</button></div>
</ytd-backstage-post-renderer><ytd-comments id="comments"><ytd-comments-header-renderer>
<ytd-comment-simplebox-renderer><div contenteditable="true"></div><button id="comment-submit">Komentar</button>
</ytd-comment-simplebox-renderer></ytd-comments-header-renderer><div id="threads"></div></ytd-comments>
<ytd-menu-popup-renderer hidden></ytd-menu-popup-renderer><yt-confirm-dialog-renderer hidden></yt-confirm-dialog-renderer>
<script>
const expected=FIXTURE;
const saved=JSON.parse(sessionStorage.getItem('fixture')||'null');
let state=saved||{liked:false,comments:[],likeClicks:0,commentClicks:0,pinClicks:0};
if(saved?.dropLikeOnReload)state.liked=false;
const save=()=>sessionStorage.setItem('fixture',JSON.stringify(state));
const post=document.querySelector('ytd-backstage-post-renderer');
post.data={postId:expected.postId,authorEndpoint:{browseEndpoint:{browseId:expected.channel}}};
post.querySelector('#content-text').textContent=expected.caption;
const like=document.querySelector('#post-like');
like.onclick=()=>{state.likeClicks++;state.liked=!state.liked;save();render()};
document.querySelector('#comment-submit').onclick=()=>{
 state.commentClicks++;state.comments.push({id:expected.commentId,text:document.querySelector('[contenteditable]').innerText,
 author:expected.channel,pinned:false});save();render();
};
function render(){
 like.setAttribute('aria-pressed',String(state.liked));
 document.querySelector('#threads').replaceChildren();
 for(const item of state.comments){
  const thread=document.createElement('ytd-comment-thread-renderer');
  thread.innerHTML='<ytd-comment-view-model><a id="author-text" href="/@ryuundy88">@ryuundy88</a><div id="content-text"></div><ytd-menu-renderer><button>Menu tindakan</button></ytd-menu-renderer></ytd-comment-view-model>';
  const row=thread.firstElementChild;row.data={commentId:item.id,authorEndpoint:{browseEndpoint:{browseId:item.author}}};
  row.querySelector('#content-text').textContent=item.text;
  if(item.pinned){const badge=document.createElement('ytd-pinned-comment-badge-renderer');badge.textContent='Disematkan oleh RYUUNDY';row.prepend(badge)}
  row.querySelector('button').onclick=()=>{
   const menu=document.querySelector('ytd-menu-popup-renderer');menu.hidden=false;
   menu.innerHTML='<button>'+(item.pinned?'Lepas sematan':'Sematkan')+'</button>';
   menu.querySelector('button').onclick=()=>{
    menu.hidden=true;const dialog=document.querySelector('yt-confirm-dialog-renderer');
    dialog.innerHTML='<button>Sematkan</button>';dialog.hidden=false;
    dialog.querySelector('button').onclick=()=>{state.pinClicks++;item.pinned=true;save();dialog.hidden=true;render()};
   };
  };
  document.querySelector('#threads').append(thread);
 }
 document.querySelector('ytd-continuation-item-renderer')?.remove();
 if(state.partial){const next=document.createElement('ytd-continuation-item-renderer');next.style.display='block';next.textContent='More';next.data={continuationEndpoint:{}};document.querySelector('ytd-comments').append(next)}
}
window.fixtureState=()=>state;
window.fixtureSet=value=>{state={...state,...value};save();render()};
render();
</script>'''


@pytest.fixture(scope='module')
def chromium():
    from playwright.sync_api import sync_playwright
    executable = shutil.which('google-chrome') or shutil.which('chromium')
    if not executable:
        pytest.skip('Native Chromium is required')
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(executable_path=executable, headless=True, args=['--no-sandbox'])
        yield instance
        instance.close()


@pytest.fixture
def fixture_page(chromium):
    planned = content.plan()
    row = dict(id='fixture', status='published', upload_confirmed=True, post_url=URL,
        target_channel_id=community.TARGET_ID, caption=planned['caption'], content=planned,
        engagement=policy.plan(planned))
    row['engagement']['post_url'] = URL
    payload = dict(postId=URL.rsplit('/', 1)[-1], channel=community.TARGET_ID,
        commentId=COMMENT, caption=row['caption'])
    context = chromium.new_context()
    page = context.new_page()
    page.set_default_timeout(3000)
    page.route('**/*', lambda route: route.fulfill(body=HTML.replace('FIXTURE', json.dumps(payload)), content_type='text/html')
        if route.request.url == URL and route.request.method == 'GET' else route.abort())
    page.goto(URL)
    checkpoints = []
    def checkpoint(**changes):
        state = page.evaluate('window.fixtureState()')
        if changes.get('comment_submission_started'):
            assert state['commentClicks'] == 0
        if changes.get('pin_submission_started'):
            assert state['pinClicks'] == 0
        checkpoints.append(deepcopy(changes))
        row['engagement'].update(changes)
    yield page, row, checkpoint, checkpoints
    context.close()


def test_new_post_is_liked_commented_and_pinned_once_with_durable_intents(fixture_page):
    page, row, checkpoint, _ = fixture_page
    result = browser.engage_page(page, deepcopy(row), checkpoint=checkpoint)
    assert result['comment_id'] == COMMENT and result['pinned'] and result['liked']
    state = page.evaluate('window.fixtureState()')
    assert state['liked'] and (state['likeClicks'], state['commentClicks'], state['pinClicks']) == (1, 1, 1)
    comment = state['comments'][0]
    assert comment['id'] == COMMENT and comment['author'] == community.TARGET_ID and comment['pinned']
    assert browser.normalized(comment['text']) == browser.normalized(row['engagement']['comment_text'])
    again = browser.engage_page(page, deepcopy(row), checkpoint=checkpoint)
    assert again == result
    counts = page.evaluate('window.fixtureState()')
    assert (counts['likeClicks'], counts['commentClicks'], counts['pinClicks']) == (1, 1, 1)


def test_existing_like_is_never_toggled_off(fixture_page):
    page, row, checkpoint, _ = fixture_page
    page.evaluate('window.fixtureSet({liked:true})')
    assert browser.engage_page(page, row, checkpoint=checkpoint)['liked']
    assert page.evaluate('window.fixtureState().likeClicks') == 0


def test_uncertain_comment_is_only_reconciled_and_never_reposted(fixture_page):
    page, row, checkpoint, _ = fixture_page
    row['engagement']['comment_submission_started'] = True
    existing = dict(id=COMMENT, text=row['engagement']['comment_text'], author=community.TARGET_ID, pinned=False)
    page.evaluate('value=>window.fixtureSet({comments:[value]})', existing)
    assert browser.engage_page(page, row, checkpoint=checkpoint)['comment_id'] == COMMENT
    assert page.evaluate('window.fixtureState().commentClicks') == 0


def test_existing_matching_pin_recovers_even_when_comment_id_was_not_saved(fixture_page):
    page, row, checkpoint, _ = fixture_page
    existing = dict(id=COMMENT, text=row['engagement']['comment_text'], author=community.TARGET_ID, pinned=True)
    page.evaluate('value=>window.fixtureSet({liked:true,comments:[value]})', existing)
    assert browser.engage_page(page, row, checkpoint=checkpoint)['pinned']
    assert page.evaluate('window.fixtureState().pinClicks') == 0


@pytest.mark.parametrize('own', [False, True])
def test_other_pinned_comment_is_preserved_without_new_actions(fixture_page, own):
    page, row, checkpoint, _ = fixture_page
    other = dict(id='UgxOtherPinnedComment0001', text='Existing manual pin',
        author=community.TARGET_ID if own else 'UC_other', pinned=True)
    page.evaluate('value=>window.fixtureSet({comments:[value]})', other)
    with pytest.raises(RuntimeError, match='sematan yang ada'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    counts = page.evaluate('window.fixtureState()')
    assert (counts['likeClicks'], counts['commentClicks'], counts['pinClicks']) == (0, 0, 0)


def test_uncertain_missing_comment_cannot_trigger_another_submission(fixture_page):
    page, row, checkpoint, _ = fixture_page
    row['engagement']['comment_submission_started'] = True
    with pytest.raises(RuntimeError, match='pengiriman ulang ditahan'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    assert page.evaluate('window.fixtureState().commentClicks') == 0


def test_comment_text_without_a_remote_id_holds_instead_of_minting_duplicate(fixture_page):
    page, row, checkpoint, _ = fixture_page
    existing = dict(id='', text=row['engagement']['comment_text'], author=community.TARGET_ID, pinned=False)
    page.evaluate('value=>window.fixtureSet({comments:[value]})', existing)
    with pytest.raises(RuntimeError, match='ID belum terbaca'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    assert page.evaluate('window.fixtureState().commentClicks') == 0


def test_exhausted_crash_recovery_only_reads_existing_complete_actions(fixture_page):
    page, row, checkpoint, _ = fixture_page
    row['engagement']['verify_only'] = True
    with pytest.raises(RuntimeError, match='Batas pemulihan'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    existing = dict(id=COMMENT, text=row['engagement']['comment_text'], author=community.TARGET_ID, pinned=True)
    page.evaluate('value=>window.fixtureSet({liked:true,comments:[value]})', existing)
    assert browser.engage_page(page, row, checkpoint=checkpoint)['comment_id'] == COMMENT
    counts = page.evaluate('window.fixtureState()')
    assert (counts['likeClicks'], counts['commentClicks'], counts['pinClicks']) == (0, 0, 0)


def test_partial_comment_inventory_never_authorizes_creating_a_comment(fixture_page):
    page, row, checkpoint, _ = fixture_page
    page.evaluate('window.fixtureSet({partial:true})')
    with pytest.raises(RuntimeError, match='Daftar komentar belum lengkap'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    assert page.evaluate('window.fixtureState().commentClicks') == 0


def test_duplicate_own_comments_require_identity_resolution_before_any_write(fixture_page):
    page, row, checkpoint, _ = fixture_page
    first = dict(id=COMMENT, text=row['engagement']['comment_text'], author=community.TARGET_ID, pinned=False)
    second = {**first, 'id': 'UgxOtherDuplicate00000001'}
    page.evaluate('comments=>window.fixtureSet({comments})', [first, second])
    with pytest.raises(RuntimeError, match='Beberapa komentar'):
        browser.engage_page(page, row, checkpoint=checkpoint)
    assert page.evaluate('window.fixtureState().commentClicks') == 0


def test_optimistic_like_state_cannot_be_reported_as_persisted_success(fixture_page):
    page, row, checkpoint, _ = fixture_page
    page.evaluate('window.fixtureSet({dropLikeOnReload:true})')
    with pytest.raises(RuntimeError, match='Like belum tersimpan'):
        browser.engage_page(page, row, checkpoint=checkpoint)


@pytest.mark.parametrize('identity,expected', [
    ({'authorId': 'UC_other', 'authorUrl': '/@ryuundy88'}, False),
    ({'authorId': community.TARGET_ID, 'authorUrl': '/@other'}, True),
    ({'authorUrl': '/@ryuundy88'}, True),
    ({'authorUrl': 'https://evil.test/@ryuundy88'}, False),
    ({'authorUrl': '/@ryuundy88.attacker'}, False),
    ({'authorUrl': ''}, False),
])
def test_comment_author_requires_exact_channel_identity(identity, expected):
    assert browser.owns_comment(identity) is expected
