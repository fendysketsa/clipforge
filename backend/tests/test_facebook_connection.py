"""Destination guards and transfers share one thread-owned Playwright client."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from types import SimpleNamespace
import threading

import pytest
import playwright.sync_api
import facebook_browser as browser


def fake_client(monkeypatch):
    opened=[];closed=[]
    @contextmanager
    def client():
        context=object();opened.append(context)
        yield SimpleNamespace(chromium=SimpleNamespace(connect_over_cdp=lambda *args,**kwargs:
            SimpleNamespace(contexts=[context])))
        closed.append(context)
    monkeypatch.setattr(playwright.sync_api,'sync_playwright',client)
    monkeypatch.setattr(browser,'_connection_state',threading.local())
    return opened,closed


def test_nested_identity_and_transfer_keep_client_alive_until_outer_exit(monkeypatch):
    opened,closed=fake_client(monkeypatch)
    with browser.connection() as outer:
        with browser.connection() as inner:
            assert inner is outer
        assert opened==[outer] and closed==[]
    assert closed==[outer]


def test_failed_nested_operation_does_not_leave_a_stale_client(monkeypatch):
    opened,closed=fake_client(monkeypatch)
    with browser.connection():
        with pytest.raises(ConnectionError):
            with browser.connection():raise ConnectionError('transfer interrupted')
    with browser.connection() as fresh:
        assert fresh is not opened[0]
    assert len(opened)==len(closed)==2


def test_parallel_threads_cannot_reuse_another_destination_client(monkeypatch):
    opened,closed=fake_client(monkeypatch);barrier=threading.Barrier(2)
    def enter():
        with browser.connection() as outer:
            barrier.wait(timeout=5)
            with browser.connection() as inner:assert inner is outer
            return outer
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(enter);second=pool.submit(enter)
        assert first.result() is not second.result()
    assert len(opened)==len(closed)==2
