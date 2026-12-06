from types import SimpleNamespace as NS

import pytest

from browser_page_activity import start_background_page_activity, stop_background_page_activity
from browser_page_activity import new_background_page


def test_activation_is_scoped_to_page_and_reverts_focus_before_detaching():
    calls=[];page=NS()
    session=NS(send=lambda name,args:calls.append((name,args)),detach=lambda:calls.append(('detach',None)))
    page.context=NS(new_cdp_session=lambda target:session if target is page else pytest.fail('Wrong page'))
    active=start_background_page_activity(page)
    stop_background_page_activity(active)
    assert calls==[('Page.setWebLifecycleState',{'state':'active'}),
        ('Emulation.setFocusEmulationEnabled',{'enabled':True}),
        ('Emulation.setFocusEmulationEnabled',{'enabled':False}),('detach',None)]


def test_failure_before_upload_detaches_and_does_not_continue():
    calls=[]
    def send(name,args):
        calls.append((name,args))
        if args.get('enabled') is True:raise RuntimeError('CDP unsupported')
    session=NS(send=send,detach=lambda:calls.append(('detach',None)))
    page=NS(context=NS(new_cdp_session=lambda target:session))
    with pytest.raises(RuntimeError,match='belum ada transfer atau Post'):
        start_background_page_activity(page)
    assert calls[-2:]==[('Emulation.setFocusEmulationEnabled',{'enabled':False}),('detach',None)]


def test_cleanup_after_closed_page_remains_safe():
    def closed(*a,**k):raise RuntimeError('Target page closed')
    stop_background_page_activity(NS(send=closed,detach=closed))
    stop_background_page_activity(None)


def test_background_target_matches_own_id_and_never_activates_concurrent_user_tab():
    calls=[]
    # Use hashable page stand-ins, just like Playwright Page objects.
    class Page:
        def __init__(self,name):self.name=name
    original,operator,owned=(Page(name) for name in ('original','operator','owned'))
    context=NS(pages=[original])
    class Session:
        def __init__(self,page):self.page=page
        def send(self,name,args=None):
            calls.append((self.page.name,name,args))
            if name=='Target.getTargetInfo':
                return {'targetInfo':{'targetId':self.page.name,'browserContextId':'same-profile'}}
            if name=='Target.createTarget':
                context.pages.extend([operator,owned])
                return {'targetId':'owned'}
            pytest.fail('Unexpected protocol action: '+name)
        def detach(self):calls.append((self.page.name,'detach',None))
    context.new_cdp_session=Session
    assert new_background_page(context) is owned
    create=[args for _,name,args in calls if name=='Target.createTarget']
    assert create==[{'url':'about:blank','background':True,'browserContextId':'same-profile'}]
    assert not any(name in {'Target.activateTarget','Target.closeTarget'} for _,name,_ in calls)


def test_failed_background_target_never_falls_back_to_foreground_page():
    seed=object();calls=[]
    def send(name,args=None):
        calls.append(name)
        if name=='Target.getTargetInfo':return {'targetInfo':{'targetId':'seed'}}
        raise RuntimeError('Background creation unsupported')
    context=NS(pages=[seed],new_cdp_session=lambda _:NS(send=send,detach=lambda:calls.append('detach')),
               new_page=lambda:pytest.fail('Foreground fallback must never run'))
    with pytest.raises(RuntimeError,match='unsupported'):new_background_page(context)
    assert calls[-1]=='detach'


@pytest.mark.parametrize('seeded',[False,True])
def test_background_page_in_real_chromium_preserves_profile_and_other_tabs(seeded):
    import shutil
    from playwright.sync_api import sync_playwright
    executable=shutil.which('google-chrome') or shutil.which('chromium')
    if not executable:pytest.skip('Native Chromium unavailable')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=executable,headless=True,args=['--no-sandbox'])
        context=browser.new_context()
        operator=context.new_page() if seeded else None
        if operator:operator.set_content('<title>operator fixture</title>')
        owned=new_background_page(context)
        try:
            assert owned.context is context
            owned.set_content('<title>background fixture</title>')
            assert owned.title()=='background fixture'
            if operator:assert operator.title()=='operator fixture'
        finally:owned.close()
        assert context.pages==([operator] if operator else [])
        browser.close()
