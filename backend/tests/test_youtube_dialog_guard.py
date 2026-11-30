from types import SimpleNamespace

import pytest

import youtube_uploader as uploader


def test_reinstalling_page_and_context_guards_dismisses_each_dialog_once():
    handlers = []
    page = SimpleNamespace(on=lambda event, handler: handlers.append((event, handler)))
    context_handlers = []
    context = SimpleNamespace(pages=[page], on=lambda event, handler: context_handlers.append((event, handler)))
    uploader.install_browser_dialog_guard(page)
    uploader.install_context_dialog_guard(context)
    uploader.install_context_dialog_guard(context)
    uploader.install_browser_dialog_guard(page)
    assert len(handlers) == len(context_handlers) == 1
    dismissals = []
    handlers[0][1](SimpleNamespace(message='', dismiss=lambda: dismissals.append(True)))
    assert dismissals == [True]
    other_handlers = []
    other_page = SimpleNamespace(on=lambda event, handler: other_handlers.append((event, handler)))
    context_handlers[0][1](other_page)
    uploader.install_browser_dialog_guard(other_page)
    assert len(other_handlers) == 1


@pytest.mark.parametrize('dialog_type', ['beforeunload', 'confirm'])
def test_navigation_only_accepts_beforeunload_and_restores_guard(dialog_type):
    handlers, actions = [], []
    page = SimpleNamespace(on=lambda _, handler: handlers.append(handler),
        wait_for_load_state=lambda *_, **__: None)
    uploader.install_browser_dialog_guard(page)
    uploader.install_browser_dialog_guard(page)
    dialog = SimpleNamespace(type=dialog_type, message='',
        accept=lambda: actions.append('accept'), dismiss=lambda: actions.append('dismiss'))
    page.goto = lambda *_, **__: handlers[0](dialog)
    uploader.safe_goto(page, 'https://studio.youtube.com/video/AbCdEfGh123/edit')
    assert actions == ['accept' if dialog_type == 'beforeunload' else 'dismiss']
    assert page._clipforge_allow_beforeunload is False
    handlers[0](dialog)
    assert actions[-1] == 'dismiss'


def test_failed_navigation_restores_beforeunload_guard():
    page = SimpleNamespace(goto=lambda *_, **__: (_ for _ in ()).throw(RuntimeError('permanent failure')))
    with pytest.raises(uploader.UploadError):
        uploader.safe_goto(page, 'https://studio.youtube.com/')
    assert page._clipforge_allow_beforeunload is False
