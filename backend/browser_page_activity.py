"""Keep one automated CDP page responsive without raising the user's window."""

import time


def new_background_page(context):
    """Create an owned Chromium tab without activating a tab or desktop window.

    Focus emulation after ``context.new_page()`` is too late: Chromium has
    already activated that tab. Match the CDP target ID, so a concurrently
    opened operator tab can never be selected or closed by this helper.
    """
    previous = set(context.pages)
    session = None
    target_id = None
    try:
        if previous:
            session = context.new_cdp_session(next(iter(previous)))
            info = session.send('Target.getTargetInfo')['targetInfo']
            context_id = info.get('browserContextId')
        else:
            browser = context.browser
            if browser is None or len(browser.contexts) != 1:
                raise RuntimeError('Konteks tab background belum dapat dipastikan.')
            session = browser.new_browser_cdp_session()
            contexts = session.send('Target.getBrowserContexts')['browserContextIds']
            if len(contexts) > 1:
                raise RuntimeError('Konteks tab background ambigu.')
            context_id = contexts[0] if contexts else None
        params = {'url': 'about:blank', 'background': True}
        if context_id:
            params['browserContextId'] = context_id
        target_id = session.send('Target.createTarget', params)['targetId']
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for page in context.pages:
                if page in previous:
                    continue
                inspector = context.new_cdp_session(page)
                try:
                    info = inspector.send('Target.getTargetInfo')['targetInfo']
                finally:
                    inspector.detach()
                if info['targetId'] == target_id:
                    target_id = None  # Ownership transfers to the caller.
                    return page
            # A protocol round trip also dispatches Playwright's page events.
            session.send('Target.getTargetInfo', {'targetId': target_id})
            time.sleep(.01)
        raise RuntimeError('Tab background belum siap; pekerjaan ditunda.')
    finally:
        if session is not None:
            try:
                if target_id:
                    session.send('Target.closeTarget', {'targetId': target_id})
            finally:
                session.detach()


def start_background_page_activity(page):
    context = getattr(page, 'context', None)
    create_session = getattr(context, 'new_cdp_session', None)
    if create_session is None:
        return None
    session = create_session(page)
    try:
        session.send('Page.setWebLifecycleState', {'state': 'active'})
        session.send('Emulation.setFocusEmulationEnabled', {'enabled': True})
        return session
    except Exception:
        stop_background_page_activity(session)
        raise RuntimeError('Tab upload belum dapat diaktifkan di background; belum ada transfer atau Post.')


def stop_background_page_activity(session):
    if session is None:
        return
    try:
        session.send('Emulation.setFocusEmulationEnabled', {'enabled': False})
    except Exception:
        pass
    finally:
        try:
            session.detach()
        except Exception:
            pass
