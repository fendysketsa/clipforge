#!/usr/bin/env python3
"""Browser regression for AI office motion; every API request uses a fixture."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from urllib.parse import urlsplit


def snapshot(phase):
    stamp = datetime.now(timezone.utc).isoformat()
    ids = ('production', 'quality', 'distribution', 'recovery', 'cleanup', 'facebook')
    stage = 'download' if phase == 1 else 'qc'
    activity = []
    for key in (*ids, 'director'):
        work = [dict(id='fixture-production', state='running', title='Video fixture',
            stage='Mengunduh sumber' if phase == 1 else 'Memeriksa kualitas', stage_key=stage,
            progress_percent=25 if phase == 1 else 75, job_id='fixture-job', upload_id=None,
            platform=None, kind='production', destination='history')] if key == 'production' else []
        activity.append(dict(id=key, available=True, state='running' if work else 'idle',
            running_count=len(work), queued_count=0, blocked_count=0, total_count=len(work),
            detail='Memantau antrean', work=work))
    return dict(version=1, control_version=1, enabled=True, worker_running=True,
        state='working', label='Kantor aktif', detail='Fixture', last_tick_at=stamp,
        next_tick_at=stamp, tasks=[], incidents=[], todos=[],
        departments=[dict(id=key, name=key.title(), role=key, state='working' if key == 'production' else 'waiting',
            detail='Fixture', active_count=1 if key == 'production' else 0) for key in ids],
        activity=dict(version=1, available=True, observed_at=stamp, departments=activity))


def main():
    from playwright.sync_api import expect, sync_playwright
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:3137')
    parser.add_argument('--report-dir', type=Path, default=Path('reports/office-run-repair-20261130'))
    parser.add_argument('--view', choices=('full', 'workspace', 'both'), default='both')
    args = parser.parse_args()
    args.report_dir.mkdir(parents=True, exist_ok=True)
    executable = shutil.which('google-chrome') or shutil.which('chromium')
    if not executable:
        raise SystemExit('Native Chromium is required for the WebGL regression')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True,
            args=['--no-sandbox', '--enable-unsafe-swiftshader'])
        errors, posts = [], []
        result = dict(mocked_apis=True)
        for workspace in ((False, True) if args.view == 'both' else (args.view == 'workspace',)):
            print('Checking ' + ('workspace' if workspace else 'full page'), flush=True)
            phase = [1]
            polls = [0]
            context = browser.new_context(viewport=dict(width=1280, height=900),
                device_scale_factor=1, reduced_motion='reduce' if workspace else 'no-preference')
            page = context.new_page()
            page.set_default_timeout(20_000)
            page.on('pageerror', lambda error: errors.append(error.stack or str(error)))

            def route_api(route):
                request = route.request
                path = urlsplit(request.url).path
                headers = {'access-control-allow-origin': '*'}
                if request.method == 'OPTIONS':
                    route.fulfill(status=204, headers=headers)
                    return
                if request.method != 'GET':
                    posts.append(path)
                    route.abort()
                    return
                if path == '/api/ai-office':
                    polls[0] += 1
                    value = snapshot(phase[0])
                elif path == '/api/uploads/attention':
                    value = dict(version=1, items=[], enabled=False, worker_running=False)
                elif path.endswith('/uploads') or path == '/api/jobs' or path == '/api/automation/viral-cc':
                    value = []
                elif path.endswith('/config'):
                    value = dict(enabled=False, default_tags=[], default_hashtags=[], auto_upload_count=2)
                else:
                    value = dict(active=False, enabled=False, logs=[])
                route.fulfill(json=value, headers=headers)

            page.route('**/api/**', route_api)
            page.goto(args.base_url + ('/#automation' if workspace else '/office'), wait_until='domcontentloaded')
            floor = page.locator('.office3dFloor')
            try:
                page.wait_for_function('document.querySelector(".office3dFloor")?.dataset.ready === "true"')
            except Exception:
                diagnostic = dict(errors=errors, body=page.locator('body').inner_text()[:3000])
                (args.report_dir / 'browser-failure.json').write_text(json.dumps(diagnostic, indent=2))
                print(json.dumps(diagnostic), flush=True)
                raise
            floor.scroll_into_view_if_needed()
            # The AI office master switch now defaults to OFF; the regression
            # turns it on before asserting the realtime motion.
            page.get_by_role('button', name='Nyalakan kantor AI 3D').click()
            if workspace:
                assert page.locator('.officeFloor').get_attribute('data-motion') == 'paused'
                page.get_by_role('button', name='Aktifkan gerak', exact=True).click()
                page.wait_for_function('document.querySelector(".officeFloor")?.dataset.motion === "live"')
            before = page.locator('[data-person="production"]').evaluate(
                '(e)=>({x:Number(e.dataset.worldX),z:Number(e.dataset.worldZ)})')
            phase[0] = 2
            page.wait_for_function('document.querySelector("[data-person=production]")?.dataset.stage === "qc"')
            # A camera pan cannot satisfy this check: these are world coordinates.
            page.wait_for_function('''before=>{const e=document.querySelector('[data-person="production"]');
                return e&&Math.hypot(Number(e.dataset.worldX)-before.x,Number(e.dataset.worldZ)-before.z)>.12}''',
                arg=before, timeout=45_000)
            after = page.locator('[data-person="production"]').evaluate(
                '(e)=>({x:Number(e.dataset.worldX),z:Number(e.dataset.worldZ),activity:e.dataset.activity})')
            assert polls[0] >= 2
            page.locator('.officeDockPill[data-department="quality"]').click()
            assert page.locator('.officeDockPill[data-department="quality"]').get_attribute('aria-pressed') == 'true'
            if workspace:
                page.get_by_role('button', name='Jeda gerak', exact=True).click()
                assert page.locator('.officeFloor').get_attribute('data-motion') == 'paused'
                position = 'e=>[e.dataset.worldX,e.dataset.worldZ]'
                frozen = page.locator('[data-person="production"]').evaluate(position)
                page.wait_for_timeout(350)
                assert page.locator('[data-person="production"]').evaluate(position) == frozen
                page.get_by_role('button', name='Aktifkan gerak', exact=True).click()
                assert page.locator('.officeFloor').get_attribute('data-motion') == 'live'
            page.screenshot(path=str(args.report_dir / ('workspace-fixed.png' if workspace else 'full-page-fixed.png')))
            result['workspace' if workspace else 'full_page'] = dict(polls=polls[0], before=before,
                after=after, selection=True, reduced_motion_override=workspace, pause_resume=workspace)
            (args.report_dir / ('workspace-verification.json' if workspace else 'full-page-verification.json')).write_text(
                json.dumps(result['workspace' if workspace else 'full_page'], indent=2))
            context.close()

        page = browser.new_page(viewport=dict(width=1100, height=800))
        page.on('pageerror', lambda error: errors.append(error.stack or str(error)))
        page.route('**/api/ai-office', lambda route: route.fulfill(
            json=snapshot(1), headers={'access-control-allow-origin': '*'}))
        page.add_init_script('''window.blockOfficeWebGL = true;
          const getContext = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
            return kind === 'webgl2' && window.blockOfficeWebGL ? null : getContext.call(this, kind, ...args);
          };''')
        page.goto(args.base_url + '/office', wait_until='domcontentloaded')
        expect(page.get_by_text('WebGL2 tidak bisa diaktifkan.', exact=False)).to_be_visible(timeout=20000)
        expect(page.get_by_role('img', name='Denah kantor studio')).to_be_visible()
        retry = page.get_by_role('button', name='Coba lagi 3D')
        page.evaluate('window.blockOfficeWebGL = false')
        retry.click()
        canvas = page.locator('.office3dFloor[data-ready="true"] .officeCanvas canvas')
        expect(canvas).to_be_visible(timeout=20000)
        canvas.evaluate("canvas => canvas.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
        expect(page.get_by_text('Koneksi grafis 3D terputus', exact=True)).to_be_visible()
        retry.click()
        expect(canvas).to_be_visible(timeout=20000)
        expect(canvas).to_have_count(1)
        result['webgl_retry'] = True
        browser.close()
    assert not errors, errors
    assert not posts, posts
    result.update(page_errors=errors, writes=posts)
    (args.report_dir / 'browser-failure.json').unlink(missing_ok=True)
    (args.report_dir / 'motion-verification.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
