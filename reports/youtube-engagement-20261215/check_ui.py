"""Production-preview UI check. Block all writes and never use the social browser."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT=Path(__file__).parent
snapshot=json.loads((OUT/'audit.json').read_text())
post=snapshot['latest_confirmed'];post.update(title=post['content']['title'],status='published',upload_confirmed=True,submission_started=True,image_url='',thumbnail_url='',due_at=post['published_at'])
fixture=dict(version=1,target_handle='ryuundy88',target_url='https://www.youtube.com/@ryuundy88/community',scheduler_running=True,engagement_version=1,engagement_automation=dict(available=False,mode='draft_only',reason='Interaksi otomatis belum didukung integrasi yang terhubung. Draf komentar dapat disalin dan dipasang melalui YouTube.'),config=snapshot['config'],next_due_at='2026-12-16T02:00:00Z',next_post=None,posts=[post])
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='/usr/bin/google-chrome',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
 context=browser.new_context(permissions=['clipboard-read','clipboard-write']);page=context.new_page();writes=[];errors=[]
 def route(request):
  if request.request.method not in ['GET','HEAD','OPTIONS']:writes.append(request.request.url);request.abort()
  elif '/api/youtube/community' in request.request.url:request.fulfill(json=fixture,headers={'Access-Control-Allow-Origin':'*'})
  else:request.fulfill(status=503,json={'detail':'Review fixture'})
 context.route('**/api/**',route);page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:3101/#settings')
 panel=page.locator('section[aria-label="Posting Community YouTube"]')
 panel.get_by_text('Terpublikasi · interaksi otomatis nonaktif',exact=True).wait_for(state='attached')
 panel.locator('.communityHistory > summary').click();panel.get_by_text('Draf komentar',exact=True).click()
 assert panel.get_by_role('checkbox').count()==0
 assert 'menyiapkan like' not in panel.inner_text()
 panel.get_by_role('button',name='Salin komentar',exact=True).click()
 assert page.evaluate('navigator.clipboard.readText()')==post['engagement']['comment_text']
 layouts=[]
 for width in [1440,1024,390,320]:
  page.set_viewport_size({'width':width,'height':1000})
  panel.screenshot(path=str(OUT/f'preview-{width}.png'))
  metric=page.evaluate('''()=>({width:innerWidth,overflow:document.documentElement.scrollWidth>innerWidth})''')
  assert not metric['overflow'],metric;layouts.append(metric)
 assert not writes and not errors,(writes,errors)
 result=dict(preview=True,layouts=layouts,clipboard_exact=True,unsupported_checkbox_hidden=True,disabled_status_truthful=True,writes=writes,errors=errors)
 (OUT/'ui-verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
 browser.close()
