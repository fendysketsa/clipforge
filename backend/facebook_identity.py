"""Use only Facebook's native profile picker, inside the shared browser lock."""
from contextlib import contextmanager,suppress
import re
import time

import facebook_browser as browser
from browser_page_activity import new_background_page,start_background_page_activity,stop_background_page_activity
from facebook_destinations import canonical_profile_url


def switch(context,label,expected_id=None):
    before=browser.active_user(context);owner=browser.logged_user(context)
    if expected_id and before==expected_id:return
    if not label:raise RuntimeError('Nama pemilih profil belum terikat; tidak menebak tujuan.')
    page=new_background_page(context)
    activity=start_background_page_activity(page)
    try:
        page.goto('https://www.facebook.com/',wait_until='domcontentloaded',timeout=45000)
        control=page.get_by_role('button',name=re.compile(
            r'^(Akun, profil Anda|Account, your profile|Akun Anda|Profil Anda|Your profile|Account)$',re.I))
        control.first.wait_for(state='visible',timeout=15000)
        if control.count()!=1:raise RuntimeError('Pemilih profil Facebook belum dikenali.')
        control.press('Enter',timeout=15000);page.wait_for_timeout(600)
        page.get_by_role('dialog').first.wait_for(state='visible',timeout=10000)
        def visible_choices():
            return [node for node in page.get_by_role('dialog').get_by_text(label,exact=True).all() if node.is_visible()]
        choices=visible_choices()
        if not choices:
            all_profiles=page.get_by_text(re.compile(r'^(Lihat semua profil|See all profiles)$',re.I))
            if all_profiles.count()!=1:raise RuntimeError('Daftar profil belum tersedia.')
            all_profiles.press('Enter',timeout=10000);page.wait_for_timeout(600);choices=visible_choices()
        if len(choices)!=1:raise RuntimeError('Nama profil tidak unik; penggantian tujuan ditahan.')
        action=choices[0].locator('xpath=ancestor-or-self::*[@role="button" or @role="menuitem" or self::a or self::button or @tabindex="0"][1]')
        if action.count()!=1:raise RuntimeError('Kontrol profil tidak dapat dipilih secara pasti.')
        action.press('Enter',timeout=10000)
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            if browser.logged_user(context)!=owner:raise RuntimeError('Akun pemilik berubah saat beralih profil.')
            active=browser.active_user(context)
            if active and active!=before and (not expected_id or active==expected_id):return
            page.wait_for_timeout(350)
        raise RuntimeError('Facebook belum mengonfirmasi identitas profil tujuan.')
    finally:stop_background_page_activity(activity);page.close()


def identity(context,target):
    if (not target.get('verified') or not target.get('profile_id')
            or browser.logged_user(context)!=target.get('owner_id')
            or browser.active_user(context)!=target['profile_id']):
        raise RuntimeError('Identitas akun/Page berubah; upload ditahan sebelum Post.')
    own=browser.own_profile(context,target['profile_id'])
    if canonical_profile_url(own.get('profile_url') or '')!=canonical_profile_url(target['profile_url']):
        raise RuntimeError('Profil aktif tidak cocok dengan URL Page yang terikat.')
    return dict(account_verified=True,profile_id=target['profile_id'],**own)


def bind_page(context,target,owner):
    if browser.logged_user(context)!=owner['profile_id']:
        raise RuntimeError('Akun pemilik Page berubah; tidak mengganti login.')
    if browser.active_user(context)!=owner['profile_id']:
        switch(context,owner.get('profile_name'),owner['profile_id'])
    live=browser.session(context,expected_profile=owner['profile_id'])
    if not live.get('account_verified'):raise RuntimeError('Akun pemilik Page belum terverifikasi.')
    if not live.get('profile_name'):raise RuntimeError('Nama profil utama belum terbaca; Page belum dipilih.')
    expected=canonical_profile_url(target['profile_url'])
    page=new_background_page(context)
    try:
        page.goto('https://www.facebook.com/pages/?category=your_pages',wait_until='domcontentloaded',timeout=45000)
        link=page.get_by_role('main').get_by_role('link',name=target['label'],exact=True)
        link.first.wait_for(state='visible',timeout=15000)
        matches=[node for node in link.all() if canonical_profile_url(node.get_attribute('href') or '')==expected]
        if len(matches)!=1:raise RuntimeError('Page tidak terbukti dalam daftar Halaman yang Anda Kelola.')
    finally:page.close()
    try:
        switch(context,target['label'])
        active=browser.active_user(context)
        if browser.logged_user(context)!=owner['profile_id'] or active==owner['profile_id']:
            raise RuntimeError('Pemilik atau profil Page belum cocok.')
        own=browser.own_profile(context,active)
        if canonical_profile_url(own.get('profile_url') or '')!=expected:
            raise RuntimeError('Page yang dipilih tidak cocok dengan tautan yang diminta.')
        return dict(target,profile_id=active,owner_id=owner['profile_id'],verified=True,
            switch_label=target['label'],checked_at=browser.now(),owner_switch_label=live.get('profile_name'))
    finally:
        if browser.logged_user(context)==owner['profile_id']:
            switch(context,live.get('profile_name') or owner.get('profile_name'),owner['profile_id'])


@contextmanager
def using(target,owner):
    """The caller must hold api.social_upload_turn for this complete operation."""
    owner_id=owner.get('verified_profile_id') or owner.get('profile_id')
    with browser.connection() as context:
        if not owner_id or owner_id!=target['owner_id'] or browser.logged_user(context)!=target['owner_id']:
            raise RuntimeError('Akun pemilik tujuan berubah; tidak mengganti login.')
        known={owner_id,target['profile_id']}
        if browser.active_user(context) not in known:
            raise RuntimeError('Profil browser lain sedang aktif; periksa tujuan dahulu.')
        if browser.active_user(context)!=owner_id:
            switch(context,owner.get('profile_name') or target.get('owner_switch_label'),owner_id)
        live=browser.session(context,expected_profile=owner_id)
        if not live.get('account_verified'):raise RuntimeError('Akun pemilik belum terverifikasi.')
        try:
            if target['profile_id']!=owner_id:
                switch(context,target.get('switch_label') or target['label'],target['profile_id'])
            identity(context,target)
            yield context
        finally:
            if browser.logged_user(context)==owner_id:
                with suppress(Exception):switch(context,live.get('profile_name') or target.get('owner_switch_label'),owner_id)
