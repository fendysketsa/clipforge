"""Facebook Reels in the existing desktop-owned social Chrome profile."""
from __future__ import annotations

from contextlib import contextmanager, suppress
from datetime import datetime, timezone
import json
import base64
import os
from pathlib import Path
import re
import time
import threading
from urllib.parse import urlparse
from browser_page_activity import new_background_page, start_background_page_activity, stop_background_page_activity


TARGET_EMAIL = 'fendysketsa@gmail.com'
CONTACT_URL = 'https://accountscenter.facebook.com/personal_info/contact_points/'
CREATE_URL = 'https://www.facebook.com/reels/create/'
_connection_state=threading.local()


def cdp_url() -> str:
    # Always attach to YouTube's social browser. Never launch another profile.
    return os.environ.get('YOUTUBE_CDP_URL', 'http://127.0.0.1:9333').rstrip('/')


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connection():
    # Page operations run inside the destination identity context. Reuse that
    # thread's client: nesting sync_playwright starts a second event loop and
    # fails before verification/upload. Only the outer owner disconnects it.
    existing=getattr(_connection_state,'context',None)
    if existing is not None:
        yield existing
        return
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(), timeout=15000, no_defaults=True)
        if not browser.contexts:
            raise RuntimeError('Browser bersama belum mempunyai profil aktif.')
        # Exiting Playwright disconnects only the client; never browser.close().
        _connection_state.context=browser.contexts[0]
        try:
            yield _connection_state.context
        finally:
            del _connection_state.context


def facebook_page(context, *, create: bool = True):
    for page in context.pages:
        if urlparse(page.url).hostname in {'www.facebook.com', 'facebook.com'}:
            return page
    if create:
        return new_background_page(context)
    return None


def logged_user(context) -> str:
    return next((cookie['value'] for cookie in context.cookies('https://www.facebook.com/')
                 if cookie['name'] == 'c_user'), '')


def active_user(context) -> str:
    cookies = {cookie['name']: cookie['value'] for cookie in context.cookies('https://www.facebook.com/')}
    return cookies.get('i_user') or cookies.get('c_user', '')


def open_login_page(context):
    page = facebook_page(context)
    if urlparse(page.url).hostname not in {'www.facebook.com', 'facebook.com'}:
        page.goto('https://www.facebook.com/', wait_until='domcontentloaded', timeout=45000)
    email = page.locator('input[name="email"]')
    if email.count():
        email.first.fill(TARGET_EMAIL)
    page.bring_to_front()


def own_profile(context, profile_id: str, page=None) -> dict:
    owned = page is None
    if owned:
        page = new_background_page(context)
    try:
        page.goto('https://www.facebook.com/me/', wait_until='domcontentloaded', timeout=45000)
        page.wait_for_timeout(1500)
        text = page.locator('body').inner_text(timeout=5000)
        valid = (urlparse(page.url).hostname in {'www.facebook.com', 'facebook.com'}
                 and active_user(context) == profile_id and '/login' not in page.url)
        return {'profile_url': page.url if valid else None,
                'professional_mode': bool(valid and re.search(r'\b(Dasbor|Professional dashboard)\b', text, re.I))}
    finally:
        if owned:
            page.close()


def current_profile_name(context,profile_id):
    """The account picker names its current actor; generic profile headings do not."""
    if active_user(context)!=profile_id:raise RuntimeError('Profil berubah saat membaca nama akun.')
    page=new_background_page(context)
    activity=start_background_page_activity(page)
    try:
        page.goto('https://www.facebook.com/',wait_until='domcontentloaded',timeout=45000)
        button=page.get_by_role('button',name=re.compile(
            r'^(Akun, profil Anda|Account, your profile|Akun Anda|Profil Anda|Your profile|Account)$',re.I))
        button.press('Enter',timeout=15000)
        dialog=page.get_by_role('dialog').first
        dialog.wait_for(state='visible',timeout=10000)
        lines=[line.strip() for line in dialog.inner_text(timeout=10000).splitlines() if line.strip()]
        name=lines[0] if lines else ''
        if (not name or len(name)>100 or name.casefold() in {'kelola profil','manage profile','pilih profil','select profile'}
                or active_user(context)!=profile_id):
            raise RuntimeError('Nama akun aktif belum terbaca di pemilih profil.')
        return name
    finally:
        stop_background_page_activity(activity);page.close()


def session(context, *, open_login: bool = False, expected_profile: str = '') -> dict:
    result = dict(status='login_required', logged_in=False, account_verified=False,
                  target_email=TARGET_EMAIL, profile_id=None, checked_at=now(),
                  message='Login Facebook diperlukan di browser bersama.')
    profile = logged_user(context)
    if profile and active_user(context) != profile:
        result.update(status='account_unverified', logged_in=True,
                      message='Facebook sedang memakai profil/Page lain. Kembali ke profil profesional akun target.')
        if open_login:
            open_login_page(context)
        return result
    if not profile:
        if open_login:
            open_login_page(context)
        return result
    if expected_profile and profile != expected_profile:
        result.update(status='account_unverified', logged_in=True, profile_id=profile,
                      message='Profil Facebook berubah; periksa akun sebelum upload.')
        if open_login:
            open_login_page(context)
        return result
    # Cookie presence is not identity proof. Check the live contact screen.
    contact = new_background_page(context)
    profile_details = {}
    try:
        contact.goto(CONTACT_URL, wait_until='domcontentloaded', timeout=45000)
        contact.get_by_text(TARGET_EMAIL, exact=False).first.wait_for(state='visible', timeout=12000)
        text = contact.locator('body').inner_text(timeout=5000)
        verified = (urlparse(contact.url).hostname == 'accountscenter.facebook.com'
                    and TARGET_EMAIL.casefold() in text.casefold()
                    and logged_user(context) == profile and active_user(context) == profile)
        if verified:
            try:
                profile_details = own_profile(context, profile, contact)
                profile_details['profile_name']=current_profile_name(context,profile)
            except Exception:
                profile_details = dict(profile_url=None, professional_mode=None)
    except Exception:
        verified = False
    finally:
        contact.close()
    if not verified:
        result['message'] = 'Facebook mempunyai sesi, tetapi email akun target belum terverifikasi.'
        if open_login:
            open_login_page(context)
    else:
        result['message'] = 'Akun Facebook target terverifikasi di browser bersama.'
    result.update(status='ready' if verified else 'account_unverified', logged_in=True,
                  account_verified=verified, profile_id=profile)
    result.update(profile_details)
    return result


def check_session(*, open_login: bool = False, expected_profile: str = '') -> dict:
    try:
        with connection() as context:
            return session(context, open_login=open_login, expected_profile=expected_profile)
    except Exception:
        # Transport failure never invalidates or deletes saved credentials.
        return dict(status='browser_unavailable', logged_in=None, account_verified=False,
                    target_email=TARGET_EMAIL, profile_id=None, checked_at=now(),
                    message='Browser bersama belum dapat diperiksa. Sesi tersimpan tetap dipertahankan.')


def reel_url(value: str) -> str | None:
    parsed = urlparse(value)
    if parsed.scheme != 'https' or parsed.hostname not in {'www.facebook.com', 'facebook.com'}:
        return None
    match = re.fullmatch(r'/reel/(\d+)/?', parsed.path)
    return f'https://www.facebook.com/reel/{match.group(1)}/' if match else None


def exact_caption_visible(page, caption: str) -> bool:
    normalize = lambda value: re.sub(r'\s+', ' ', value).strip()
    # Check the content region, not global text where navigation/sidebar can match.
    for region in page.locator('[role="article"], [role="main"]').all():
        try:
            current=normalize(region.inner_text(timeout=3000))
            if normalize(caption) in current:
                return True
            # Reels hide hashtags and the rest of long captions behind this
            # read-only expansion. A matching prefix selects this post only.
            first_line=next((line for line in caption.splitlines() if line.strip()),'')
            prefix=normalize(first_line)[:60]
            if len(prefix)>=20 and prefix in current:
                expand=region.get_by_role('button',name=re.compile(r'^(Lihat selengkapnya|See more)$',re.I))
                for button in expand.all()[:3]:
                    if not button.is_visible():continue
                    button.press('Enter',timeout=5000)
                    page.wait_for_timeout(300)
                    if normalize(caption) in normalize(region.inner_text(timeout=3000)):return True
        except Exception:
            continue
    return False


def verify_remote(context, url: str, caption: str, profile_id: str) -> bool:
    canonical = reel_url(url)
    if not canonical or active_user(context) != profile_id:
        return False
    own = own_profile(context, profile_id).get('profile_url')
    own_path = urlparse(own).path.rstrip('/') if own else None
    page = new_background_page(context)
    activity=start_background_page_activity(page)
    try:
        page.goto(canonical, wait_until='domcontentloaded', timeout=45000)
        page.wait_for_timeout(3000)
        # Require a video, exact full copy, and the author link in the content.
        authors = page.locator('[role="main"] a[href], [role="article"] a[href]').evaluate_all(
            '(nodes) => nodes.map(node => node.href)')
        owner = any((own_path not in {None, '/profile.php', '/me', ''} and urlparse(link).path.rstrip('/') == own_path)
                    or urlparse(link).path.rstrip('/') == '/' + profile_id
                    or (urlparse(link).path == '/profile.php' and
                        re.search(r'(?:^|&)id=' + re.escape(profile_id) + r'(?:&|$)', urlparse(link).query))
                    for link in authors)
        return bool(owner and page.locator('video').count() and exact_caption_visible(page, caption))
    finally:
        stop_background_page_activity(activity)
        page.close()


def recent_story_urls(context,profile_id: str) -> list[str]:
    """Read the verified owner's active Stories tray; never infer success from a toast."""
    if active_user(context)!=profile_id:raise RuntimeError('Profil berubah saat mencari Story.')
    own=own_profile(context,profile_id).get('profile_url')
    if not own or urlparse(own).hostname not in {'www.facebook.com','facebook.com'}:
        raise RuntimeError('Alamat profil pemilik belum terverifikasi.')
    page=new_background_page(context);activity=start_background_page_activity(page)
    try:
        page.goto(own,wait_until='domcontentloaded',timeout=45000)
        page.wait_for_timeout(3000)
        if active_user(context)!=profile_id or '/login' in page.url:
            raise RuntimeError('Sesi berubah saat membaca daftar Story.')
        links=page.locator('a[href*="/stories/"]').evaluate_all('(els)=>els.map(e=>e.href)')
        found=[url for link in links if (url:=story_url(link,profile_id))]
        # Facebook often embeds the tray in JSON instead of plain anchors.
        pattern=r'/stories/'+re.escape(profile_id)+r'/(\d+)'
        for identifier in re.findall(pattern,page.content()):
            found.append(f'https://www.facebook.com/stories/{profile_id}/{identifier}/')
        return list(dict.fromkeys(found))[:12]
    finally:stop_background_page_activity(activity);page.close()


def recent_reel_urls(context,profile_id: str,profile_url: str='') -> list[str]:
    """Read the verified owner's Reel tab; never infer success from a toast."""
    if active_user(context)!=profile_id:raise RuntimeError('Profil berubah saat mencari Reel.')
    own=profile_url or own_profile(context,profile_id).get('profile_url')
    if not own or urlparse(own).hostname not in {'www.facebook.com','facebook.com'}:
        raise RuntimeError('Alamat profil pemilik belum terverifikasi.')
    page=new_background_page(context);activity=start_background_page_activity(page)
    try:
        page.goto(own+('&' if '?' in own else '?')+'sk=reels_tab',wait_until='domcontentloaded',timeout=45000)
        page.wait_for_timeout(3000)
        if active_user(context)!=profile_id or '/login' in page.url:
            raise RuntimeError('Sesi berubah saat membaca daftar Reel.')
        text=page.locator('body').inner_text(timeout=5000)
        if re.search(r'Halaman Ini Tidak Tersedia|This page isn.t available',text,re.I):
            raise RuntimeError('Daftar Reel belum dapat dibaca.')
        links=page.locator('a[href*="/reel/"]').evaluate_all('(els)=>els.map(e=>e.href)')
        return list(dict.fromkeys(url for link in links if (url:=reel_url(link))))[:12]
    finally:stop_background_page_activity(activity);page.close()


_PUBLIC_VALUE = r'(?:Public|Publik|Siapa saja|Anyone|Semua orang)'
_AUDIENCE_WORD = r'(?:Audiens|Audience|Siapa yang dapat melihat|Who can see)'
_PUBLIC_AUDIENCE = re.compile(rf'^{_PUBLIC_VALUE}$', re.I)
_AUDIENCE_PUBLIC = re.compile(rf'{_AUDIENCE_WORD}[\s\S]*{_PUBLIC_VALUE}', re.I)
_AUDIENCE_CONTROL = re.compile(_AUDIENCE_WORD, re.I)


def _single_visible(locator) -> bool:
    try:
        return locator.count() == 1 and locator.first.is_visible()
    except Exception:
        return False


def _checked(locator) -> bool:
    try:
        if locator.is_checked():
            return True
    except Exception:
        pass
    try:
        return locator.get_attribute('aria-checked') == 'true'
    except Exception:
        return False


def _audience_control(page):
    """The composer's audience selector, when this account renders one."""
    for role in ('button', 'combobox'):
        control = page.get_by_role(role, name=_AUDIENCE_CONTROL)
        if _single_visible(control):
            return control.first
    return None


def _audience_shows_public(page) -> bool:
    for role in ('button', 'combobox'):
        if _single_visible(page.get_by_role(role, name=_AUDIENCE_PUBLIC)):
            return True
    return False


def reel_public_audience(page, *, page_destination: bool = False) -> bool:
    """Prove a Reel is public without relying on the account-wide default.

    Facebook only renders an audience selector for some accounts. Reels
    published by a Page are public by design, so a Page composer without the
    control is accepted. A personal profile must show positive Public proof;
    when a selector exists we open it and choose Public explicitly.
    """
    if _audience_shows_public(page):
        return True
    control = _audience_control(page)
    if control is None:
        return page_destination
    try:
        control.click(timeout=15000)
    except Exception:
        return False
    verified = False
    try:
        for scope in (page.get_by_role('dialog'), page.get_by_role('menu'), page.get_by_role('listbox')):
            option = scope.get_by_role('radio', name=_PUBLIC_AUDIENCE)
            if not _single_visible(option):
                option = scope.get_by_role('menuitemradio', name=_PUBLIC_AUDIENCE)
            if not _single_visible(option):
                option = scope.get_by_text(_PUBLIC_AUDIENCE)
            if not _single_visible(option):
                continue
            try:
                option.first.check(timeout=5000)
            except Exception:
                try:
                    option.first.click(timeout=5000)
                except Exception:
                    break
            verified = _checked(option.first)
            break
    finally:
        with suppress(Exception):
            page.keyboard.press('Escape')
    # The dialog can close immediately after a selection; re-read the composer.
    return verified or _audience_shows_public(page)


def upload(path: Path, caption: str, profile_id: str, checkpoint, *, destination=None) -> dict:
    """One attempt only. Save the submission boundary before the Post click."""
    from playwright.sync_api import expect
    with connection() as context:
        if destination:
            from facebook_identity import identity
            status=identity(context,destination)
        else:status = session(context, expected_profile=profile_id)
        if not status['account_verified'] or status['profile_id'] != profile_id:
            raise RuntimeError(status['message'])
        existing=set(recent_reel_urls(context,profile_id,status.get('profile_url','')))
        page = new_background_page(context)
        submitted = confirmed = False
        activity = start_background_page_activity(page)
        try:
            page.goto(CREATE_URL, wait_until='domcontentloaded', timeout=45000)
            page.locator('input[type="file"]').first.set_input_files(str(path), timeout=90000)
            editor = page.locator('[role="textbox"][contenteditable="true"], textarea').first
            for _ in range(4):
                if editor.count() and editor.is_visible():
                    break
                next_button = page.get_by_role('button', name=re.compile(r'^(Next|Berikutnya|Selanjutnya)$', re.I))
                next_button.first.wait_for(state='visible', timeout=30000)
                next_button.first.press('Enter')
                page.wait_for_timeout(1000)
            editor.wait_for(state='visible', timeout=30000)
            editor.fill(caption)
            post = page.get_by_role('button', name=re.compile(
                r'^(Publish|Post|Share now|Share|Bagikan|Bagikan sekarang|Terbitkan|Posting)$', re.I))
            for _ in range(4):
                if post.count() == 1 and post.first.is_visible():
                    break
                next_button = page.get_by_role('button', name=re.compile(r'^(Next|Berikutnya|Selanjutnya)$', re.I))
                next_button.first.wait_for(state='visible', timeout=30000)
                next_button.first.press('Enter')
                page.wait_for_timeout(1500)
            # Be explicit about audience; never change account-wide defaults.
            public = page.get_by_role('radio', name=_PUBLIC_AUDIENCE)
            if public.count() and public.first.is_visible():
                with suppress(Exception):
                    public.first.check()
            if not reel_public_audience(page, page_destination=bool(destination)):
                raise RuntimeError('Audiens publik Reel belum terbukti; upload ditahan sebelum Post.')
            if active_user(context) != profile_id or destination and logged_user(context)!=destination['owner_id']:
                raise RuntimeError('Akun Facebook berubah sebelum Post.')
            if post.count() != 1:
                raise RuntimeError('Tombol publikasi Facebook belum dapat dikenali secara pasti.')
            post = post.first
            post.wait_for(state='visible', timeout=60000)
            expect(post).to_be_enabled(timeout=120000)
            checkpoint(submission_started=True, status='running', existing_reel_urls=sorted(existing),
                       message='Mengirim Reel; menunggu identitas remote.')
            submitted = True
            post.press('Enter', timeout=15000)
            deadline = time.monotonic() + 90
            next_profile_check=time.monotonic()+5
            next_verification={}
            while time.monotonic() < deadline:
                links = page.locator('a[href*="/reel/"]').evaluate_all('(nodes) => nodes.map(node => node.href)')
                candidates = [page.url, *links]
                if time.monotonic()>=next_profile_check:
                    next_profile_check=time.monotonic()+20
                    try:candidates+=recent_reel_urls(context,profile_id,status.get('profile_url',''))
                    except Exception:pass
                for candidate in candidates:
                    canonical = reel_url(candidate)
                    if not canonical or canonical in existing:continue
                    if canonical not in next_verification:
                        checkpoint(candidate_video_urls=sorted([*next_verification, canonical])[:12])
                    if time.monotonic()<next_verification.get(canonical,0):
                        continue
                    next_verification[canonical]=time.monotonic()+20
                    if verify_remote(context, canonical, caption, profile_id):
                        confirmed = True
                        return dict(status='completed', upload_confirmed=True, video_url=canonical,
                                    message='Reel terkonfirmasi pada akun target.')
                page.wait_for_timeout(3000)
            return dict(status='needs_review', upload_confirmed=False,
                        message='Post sudah dicoba; identitas Reel belum terkonfirmasi. Jangan upload ulang.')
        finally:
            stop_background_page_activity(activity)
            # Preserve ambiguous submitted composer for the operator to inspect.
            if not submitted or confirmed:
                with suppress(Exception):
                    page.close()


def story_url(value: str, profile_id: str) -> str | None:
    parsed=urlparse(value)
    if parsed.scheme!='https' or parsed.hostname not in {'www.facebook.com','facebook.com'}:
        return None
    match=re.fullmatch(r'/stories/(\d+)/(\d+)/?',parsed.path)
    return f'https://www.facebook.com/stories/{profile_id}/{match[2]}/' if match and match[1]==profile_id else None


def created_story_url(payload: dict,profile_id: str) -> str | None:
    """Only a story-create mutation with matching actor can identify this post."""
    def visit(value,inside=False):
        if isinstance(value,dict):
            for key,node in value.items():
                entered=inside or key in {'story_create','story_create_with_relay'}
                if entered and key=='story' and isinstance(node,dict):
                    actors=node.get('actors') or []
                    if not any(isinstance(actor,dict) and str(actor.get('id'))==profile_id for actor in actors):continue
                    direct=story_url(str(node.get('url','')),profile_id)
                    if direct:return direct
                    identifier=str(node.get('id',''))
                    try:decoded=base64.b64decode(identifier+'===').decode()
                    except (ValueError,UnicodeError):decoded=''
                    match=re.fullmatch(r'S:_I:'+re.escape(profile_id)+r':(\d+)',decoded)
                    if match:return f'https://www.facebook.com/stories/{profile_id}/{match[1]}/'
                result=visit(node,entered)
                if result:return result
        elif isinstance(value,list):
            for node in value:
                result=visit(node,inside)
                if result:return result
        return None
    return visit(payload)


def verify_story(context,url: str,caption: str,profile_id: str) -> bool:
    """Caller must supply an ID returned by this exact story-create mutation."""
    canonical=story_url(url,profile_id)
    if not canonical or active_user(context)!=profile_id:return False
    page=new_background_page(context)
    try:
        page.goto(canonical,wait_until='domcontentloaded',timeout=45000)
        page.wait_for_timeout(2000)
        page.locator('video').first.wait_for(state='visible',timeout=15000)
        return active_user(context)==profile_id and story_url(page.url,profile_id)==canonical
    except Exception:return False
    finally:page.close()


def story_public_audience(page) -> bool:
    """Inspect the selected radio paired with Public; never change Story privacy."""
    settings=page.get_by_role('button',name=re.compile(r'^(Pengaturan privasi cerita|Story privacy settings)$',re.I))
    settings.click(timeout=15000)
    dialog=page.get_by_role('dialog',name=re.compile(r'^(Privasi cerita|Story privacy)$',re.I))
    dialog.wait_for(state='visible',timeout=15000)
    public=dialog.get_by_text('Publik',exact=True).filter(visible=True)
    if not public.count():public=dialog.get_by_text('Public',exact=True).filter(visible=True)
    verified=False
    if public.count()==1:
        verified=public.evaluate('''el => {
          let node=el;
          while(node && node.getAttribute('role')!=='dialog') {
            const inputs=node.querySelectorAll('[role="radio"],input[type="radio"]');
            if(inputs.length===1) {
              return inputs[0].getAttribute('aria-checked')==='true' || inputs[0].checked===true;
            }
            if(inputs.length>1) return false;
            node=node.parentElement;
          }
          return false;
        }''') is True
    # Close the named privacy dialog. Cancel can open a second confirmation
    # while the original dialog stays visible; no choice was changed here.
    dialog.get_by_role('button',name=re.compile(r'^(Tutup|Close)$',re.I)).click(timeout=10000)
    dialog.wait_for(state='hidden',timeout=10000)
    return verified


def probe_story_audience(profile_id):
    with connection() as context:
        if active_user(context)!=profile_id:return False
        page=new_background_page(context)
        try:
            page.goto('https://www.facebook.com/stories/create/',wait_until='domcontentloaded',timeout=45000)
            return story_public_audience(page) and active_user(context)==profile_id
        finally:page.close()


def upload_story(path: Path,caption: str,profile_id: str,checkpoint, *, destination=None) -> dict:
    """Publish once, reconcile only the matching create response, never replay Post."""
    from playwright.sync_api import expect
    with connection() as context:
        if destination:
            from facebook_identity import identity as target_identity
            identity=target_identity(context,destination)
        else:identity=session(context,expected_profile=profile_id)
        if not identity.get('account_verified'):raise RuntimeError(identity['message'])
        page=new_background_page(context);submitted=confirmed=False;created=[]
        activity=start_background_page_activity(page)
        def response_received(response):
            if not submitted or '/api/graphql' not in response.url:return
            try:
                text=response.text()
                # GraphQL may stream newline-delimited objects. Never persist
                # response bodies, upload tokens, browser cookies or signed URLs.
                for line in text.splitlines():
                    if 'story_create' not in line:continue
                    result=created_story_url(json.loads(line.removeprefix('for (;;);')),profile_id)
                    if result:created.append(result)
            except Exception:pass
        page.on('response',response_received)
        try:
            page.goto('https://www.facebook.com/stories/create/',wait_until='domcontentloaded',timeout=45000)
            page.locator('input[type="file"]').first.set_input_files(str(path),timeout=90000)
            post=page.get_by_role('button',name=re.compile(r'^(Bagikan ke Cerita|Share to story)$',re.I))
            post.wait_for(state='visible',timeout=120000)
            expect(post).to_be_enabled(timeout=120000)
            # Require visible Public proof. Do not silently change global Story privacy.
            if not story_public_audience(page):
                raise RuntimeError('Audiens publik Story belum terbukti; ditahan sebelum Bagikan.')
            if active_user(context)!=profile_id or destination and logged_user(context)!=destination['owner_id']:
                raise RuntimeError('Profil berubah sebelum Story dikirim.')
            checkpoint(submission_started=True,status='running',message='Mengirim Story; menunggu ID dari respons Facebook.')
            submitted=True;post.press('Enter',timeout=15000)
            deadline=time.monotonic()+90
            next_verification={}
            while time.monotonic()<deadline:
                for url in dict.fromkeys(created):
                    if url not in next_verification:
                        checkpoint(remote_story_url=url)
                    if time.monotonic()<next_verification.get(url,0):
                        continue
                    next_verification[url]=time.monotonic()+20
                    if verify_story(context,url,caption,profile_id):
                        confirmed=True
                        return dict(status='completed',upload_confirmed=True,video_url=url,
                                    message='Story terkonfirmasi dari ID publikasi pada akun target.')
                page.wait_for_timeout(2000)
            return dict(status='needs_review',upload_confirmed=False,
                message='Story sudah dikirim, tetapi identitas remote belum terbukti. Upload ulang diblokir.')
        finally:
            stop_background_page_activity(activity)
            if not submitted or confirmed:
                with suppress(Exception):
                    page.close()
