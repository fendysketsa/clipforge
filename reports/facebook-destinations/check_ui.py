"""Two-destination UI checks with all mutations mocked, never publish."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path(__file__).parent
auto=dict(version=1,config=dict(enabled=True,series='topik',weekly_posts=13,weekly_stories=56,timezone='Asia/Jakarta'),
    active=None,runs=[],scheduler_running=True,next_slot=None,activity=None)
auto['destinations']=dict(rotation_enabled=True,next_destination_id='fnd',targets=[
    dict(id='main',label='Profil utama',niche='Horor dan nostalgia',kind='profile',enabled=True,verified=True),
    dict(id='fnd',label='FND',niche='Humor digital dan keseharian kerja',kind='page',enabled=True,verified=True)])
fixture=dict(config=dict(version=1,target_email='fixture@example.org',target_seconds=120,max_seconds=130,
    shared_browser=True,session=dict(account_verified=True),login_note='',niches=[],story_styles=[]),
    autopilot=auto,productions=[],uploads=[])
posts=[];errors=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,
        args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1440,'height':1000})
    def route_handler(route):
        request=route.request
        headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type',
                 'Access-Control-Allow-Methods':'GET,POST,OPTIONS'}
        if request.method=='OPTIONS':route.fulfill(status=204,headers=headers)
        elif '/api/facebook/workspace' in request.url:route.fulfill(json=fixture,headers=headers)
        elif request.method!='GET':
            assert '/api/facebook/originals' in request.url
            posts.append(request.post_data_json)
            route.fulfill(status=503,json={'detail':'Fixture transport outage'},headers=headers)
        else:route.continue_()
    context.route('**/api/**',route_handler)
    page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto('http://127.0.0.1:3101/#facebook')
    page.locator('.fbRouting').wait_for()
    layouts=[]
    page.locator('.fbRouting > summary').click()
    for width in [1440,1280,1024,390,320]:
        page.set_viewport_size({'width':width,'height':1000 if width>650 else 844})
        page.screenshot(path=str(OUT/f'preview-{width}.png'),full_page=True)
        result=page.evaluate('''()=>({width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth,
            primaryHeight:document.querySelector('.fbSubmit').getBoundingClientRect().height})''')
        assert not result['overflow'] and result['primaryHeight']>=44,result
        layouts.append(result)
    page.locator('.fbBuildOptions > summary').click()
    page.get_by_role('combobox',name='Tujuan video',exact=True).select_option('fnd')
    page.get_by_role('textbox',name='Topik video',exact=True).fill('Salah kirim pesan ke grup kerja')
    page.locator('.fbBuildForm').evaluate('(form)=>{form.requestSubmit();form.requestSubmit()}')
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).wait_for()
    assert len(posts)==1 and posts[0]['destination_id']=='fnd',posts
    page.reload();page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).click()
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).wait_for()
    assert len(posts)==2 and posts[1]==posts[0],posts
    assert not errors,errors
    result=dict(layouts=layouts,duplicate_click_single_request=True,target_survives_reload=True,errors=errors)
    (OUT/'ui-checks.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
    browser.close()
