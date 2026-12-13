"""Review the served build; all mutations blocked and no platform profile used."""
import copy
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

OUT=Path(__file__).parent
preview='--preview' in sys.argv
base='http://127.0.0.1:3101' if preview else 'http://localhost:3000'
fixture=None
if preview:
    def read(path):
        with urlopen('http://127.0.0.1:8010/api/facebook/'+path,timeout=60) as stream:return json.load(stream)
    fixture=dict(config=read('config'),autopilot=read('autopilot'),productions=read('jobs'),uploads=read('uploads'))
with sync_playwright() as playwright:
    browser=playwright.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,
        args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1440,'height':1000})
    requests=[];writes=[];errors=[]
    def intercept(route):
        request=route.request
        if request.method not in ['GET','HEAD','OPTIONS']:
            writes.append(request.url);route.abort();return
        if fixture and '/api/facebook/workspace' in request.url:
            route.fulfill(json=fixture,headers={'Access-Control-Allow-Origin':'*'});return
        route.continue_()
    context.route('**/api/**',intercept)
    page=context.new_page()
    page.on('request',lambda request:requests.append(request.url))
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(base+'/#facebook')
    page.get_by_text('Akun terhubung',exact=True).wait_for(timeout=60000)
    page.get_by_text('Memuat antrean…',exact=True).wait_for(state='hidden')
    metrics=[];prefix='production-preview' if preview else 'live'
    for width,height in [(1440,1000),(1280,900),(1024,900),(390,844),(320,780)]:
        page.set_viewport_size({'width':width,'height':height})
        page.screenshot(path=str(OUT/f'{prefix}-{width}.png'),full_page=True)
        metric=page.evaluate('''()=>({width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth,
          columns:getComputedStyle(document.querySelector('.fbBuildGrid')).gridTemplateColumns,
          workspaceHeight:document.querySelector('.fbWorkspace').getBoundingClientRect().height,
          primaryHeight:document.querySelector('.fbSubmit').getBoundingClientRect().height,
          obsoletePanels:document.querySelectorAll('.fbStudio,.fbSeriesPicker,.fbStorage,.fbControlGrid').length,
          videosLoaded:document.querySelectorAll('.fbWorkspace video').length,
          pageTitle:document.querySelector('.fbIntro h1').textContent})''')
        assert not metric['overflow'] and metric['primaryHeight']>=44,metric
        assert metric['obsoletePanels']==0 and metric['videosLoaded']==0,metric
        assert len(metric['columns'].split())==(2 if width>=1200 else 1),metric
        metrics.append(metric)
    page.set_viewport_size({'width':1440,'height':1000})
    page.locator('.studioThemeToggle').click()
    page.screenshot(path=str(OUT/f'{prefix}-theme-1440.png'),full_page=True)
    assert not errors and not writes,dict(errors=errors,writes=writes)
    facebook_requests=[url for url in requests if '/api/facebook/' in url]
    assert facebook_requests and all('/api/facebook/workspace' in url for url in facebook_requests),facebook_requests
    record=dict(base=base,layout=metrics,facebook_requests=facebook_requests,errors=errors,writes=writes)
    (OUT/f'{prefix}-ui-verification.json').write_text(json.dumps(record,indent=2))
    print(json.dumps(record,indent=2))
    browser.close()
