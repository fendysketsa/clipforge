"""Local UI checks: all mutations intercepted; never publish or start production."""
import copy
import json
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

OUT=Path(__file__).parent
def get(path):
    with urlopen('http://127.0.0.1:8010/api/facebook/'+path,timeout=40) as response:return json.load(response)
config=get('config');automatic=get('autopilot')
automatic.update(active=None,runs=[],scheduler_running=True)
automatic['config']['enabled']=True
base=dict(config=config,autopilot=automatic,productions=[],uploads=[])
metrics=[]
with sync_playwright() as playwright:
    browser=playwright.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,
        args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1440,'height':1000})
    state={'value':base,'gets':0,'posts':[],'fail':False}
    def intercept(route):
        request=route.request
        if '/api/facebook/workspace' in request.url:
            state['gets']+=1
            value=copy.deepcopy(state['value'])
            if 'include_config=true' not in request.url:value['session']=value.pop('config')['session']
            route.fulfill(json=value,headers={'Access-Control-Allow-Origin':'*'})
        elif request.method=='OPTIONS':
            route.fulfill(status=204,headers={'Access-Control-Allow-Origin':'*',
                'Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'GET,POST,OPTIONS'})
        elif request.method!='GET':
            assert '/api/facebook/originals' in request.url,'Unexpected write blocked: '+request.url
            state['posts'].append(request.post_data_json)
            if state['fail']:route.fulfill(status=503,json={'detail':'Uji koneksi sementara'},headers={'Access-Control-Allow-Origin':'*'})
            else:route.fulfill(json={'key':'requested:'+request.post_data_json['request_id']},headers={'Access-Control-Allow-Origin':'*'})
        else:route.continue_()
    context.route('**/api/**',intercept)
    page=context.new_page()
    errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto('http://127.0.0.1:3101/#facebook')
    page.get_by_text('Akun terhubung',exact=True).wait_for()
    for width,height in [(1440,1000),(1280,900),(1024,900),(390,844),(320,780)]:
        page.set_viewport_size({'width':width,'height':height})
        page.screenshot(path=str(OUT/f'preview-empty-{width}.png'),full_page=True)
        value=page.evaluate('''()=>{const grid=document.querySelector('.fbBuildGrid');return {
            width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth,
            columns:getComputedStyle(grid).gridTemplateColumns,
            height:document.querySelector('.fbWorkspace').getBoundingClientRect().height,
            manualClosed:!document.querySelector('.fbManual').open,
            primaryHeight:document.querySelector('.fbSubmit').getBoundingClientRect().height,
            removedPanels:document.querySelectorAll('.fbStudio,.fbSeriesPicker,.fbStorage').length}}''')
        assert not value['overflow'],value
        assert value['manualClosed'] and value['removedPanels']==0 and value['primaryHeight']>=40,value
        assert len(value['columns'].split())==(2 if width>=1200 else 1),value
        metrics.append(value)
    page.set_viewport_size({'width':1440,'height':1000})
    # Pending mutation persists through a transient error and a full page reload.
    page.get_by_role('textbox',name='Topik video',exact=True).fill('Pocong bangkit untuk menyampaikan pesan terakhir')
    state['fail']=True
    page.locator('.fbBuildForm').evaluate('(form)=>{form.requestSubmit();form.requestSubmit();}')
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).wait_for()
    assert len(state['posts'])==1,state['posts']
    original=state['posts'][0]
    page.reload();page.get_by_text('Akun terhubung',exact=True).wait_for()
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).click()
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).wait_for()
    assert len(state['posts'])==2 and state['posts'][1]==original,state['posts']
    state['fail']=False
    page.get_by_role('button',name='Coba lagi permintaan yang sama',exact=True).click()
    page.get_by_role('button',name='Buat video',exact=True).wait_for()
    assert len(state['posts'])==3 and state['posts'][2]==original
    assert page.evaluate("sessionStorage.getItem('clipforge.facebook.pending-build')")==None
    # Idle refresh: one snapshot per 30 seconds; no obsolete per-panel endpoints.
    page.close();page=context.new_page();page.on('pageerror',lambda error:errors.append(str(error)))
    page.clock.install();page.goto('http://127.0.0.1:3101/#facebook')
    page.get_by_text('Akun terhubung',exact=True).wait_for();before=state['gets']
    page.clock.run_for(29000)
    assert state['gets']==before,(before,state['gets'])
    page.clock.run_for(1500)
    page.wait_for_timeout(100)
    assert state['gets']==before+1,(before,state['gets'])
    page.evaluate("Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'hidden'});document.dispatchEvent(new Event('visibilitychange'))")
    before=state['gets'];page.clock.run_for(90000);assert state['gets']==before
    page.evaluate("Object.defineProperty(document,'visibilityState',{configurable:true,get:()=> 'visible'});document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_timeout(100);assert state['gets']==before+1
    # Active rendering, a long manual title, and an ambiguous old Post remain usable.
    work=copy.deepcopy(base)
    work['autopilot']['active']={'key':'scheduled-test','kind':'reel','job_id':'active-test',
        'status':'rendering','title':'Pocong bangkit dari kubur','progress_percent':42,
        'message':'Menganimasikan adegan hujan dan memeriksa konsistensi gerak tangan.'}
    work['productions']=[{'job':{'id':'review-job','status':'completed',
        'source_title':'Judul panjang: '+('pesan terakhir dari makam desa ' * 9),
        'created_at':'2026-12-13T00:00:00Z','request':{},'clips':[{'name':'clip.mp4','url':'/outputs/mock.mp4','is_correct':False}]},
        'results':[{'clip_url':'/outputs/mock.mp4','caption':'Pesan terakhir yang mengubah hidup warga.'}]}]
    work['uploads']=[{'id':'uncertain','job_id':'review-job','clip_url':'/outputs/mock.mp4','clip_name':'clip.mp4',
        'status':'needs_review','kind':'reel','upload_confirmed':False,'submission_started':True,
        'message':'Post sudah ditekan. Cocokkan tautan Facebook sebelum mencoba lagi.','can_retry':False}]
    state['value']=work;page.get_by_role('button',name='Perbarui antrean Facebook',exact=True).click()
    page.get_by_text('Post sudah ditekan.',exact=False).wait_for()
    assert page.get_by_role('button',name='Upload Reel publik',exact=True).is_disabled()
    assert page.get_by_role('button',name='Ulangi proses sebelum Post',exact=True).count()==0
    for width,height in [(1440,1000),(1280,900),(390,844),(320,780)]:
        page.set_viewport_size({'width':width,'height':height})
        page.screenshot(path=str(OUT/f'preview-working-{width}.png'),full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),width
    # Closed secondary form opens and stays inside the mobile viewport.
    page.locator('.fbManual > summary').click()
    assert page.locator('.fbComposer').is_visible()
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(OUT/'preview-manual-320.png'),full_page=True)
    assert not errors,errors
    (OUT/'ui-checks.json').write_text(json.dumps(dict(layout=metrics,duplicate_submit=True,
        retry_same_id_after_reload=True,idle_poll_seconds=30,hidden_no_poll=True,
        uncertain_upload_held=True,errors=errors),indent=2))
    print(json.dumps(dict(layout=metrics,behavior='passed',errors=errors)))
    browser.close()
