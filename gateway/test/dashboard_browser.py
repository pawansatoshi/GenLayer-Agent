"""Optional Chromium fixture checks. Run with Python Playwright on the local machine."""

import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIEWS = (320, 360, 390, 412, 768, 1440)
ASSETS = {"/dashboard":("index.html","text/html"), "/dashboard/status.css":("status.css","text/css"),
          "/dashboard/status.js":("status.js","text/javascript")}
FIXTURE = {"wallet":"0x"+"1"*40,"observed_at":"2026-12-09T03:00:00Z",
    "missions":[{"key":"wizard","done":True},{"key":"argue-fun","done":False,"potential_glp":150}],
    "mission_counts":{"completed":1,"open":1,"eligible":2},"account":{"verified_history_glp":700,
    "argue_history":{"amount":150,"observed_at":"2026-12-13T23:06:17Z","url":"https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49187804334/job/151315551626"},
    "pending_argue_glp":150,"recent":{"credited_glp":600}},"wizard":{"attempts_left":1,"active":True},
    "partners":[{"key":"pnp-ethpq","state":"credited","credited_glp":300,"pending_glp":0,"verified_runs_minimum":1}],
    "receipts":[{"task":"wizard","receipt_id":"example:1","status":"credited","credited_glp":50,"observed_at":"2026-12-09T02:00:00Z"},
        {"task":"wizard","receipt_id":"example:2","status":"credited","credited_glp":50,"observed_at":"2026-12-09T02:05:00Z"}],
    "odyssey":{"completed":["ask","bench","court"]},"schedule":{"successful_slots_24h":1,"slots":[
    {"nominal_at":"2026-12-09T00:17Z","state":"success","delay_minutes":24,"id":48198207482}],
    "last_success":{"created_at":"2026-12-09T00:41Z","id":48198207482},"next_nominal_at":"2026-12-09T04:17Z"},
    "research":[{"pr":107,"title":"leanPCS sumcheck","status":"open","superseded_by":152,"next_limit":22960}],
    "ethpq_board":json.loads((ROOT/"lib/ethpq-board.json").read_text())}


def run_view(browser, width):
    page=browser.new_page(viewport={'width':width,'height':850}, reduced_motion='reduce')
    state={'authorized':False,'offline':False,'mode':'running'}
    errors=[]
    page.on('pageerror', lambda fault: errors.append(str(fault)))

    def route(request):
        path=urlsplit(request.request.url).path
        if path in ASSETS:
            filename, content_type=ASSETS[path]
            return request.fulfill(status=200,body=(ROOT/'dashboard'/filename).read_text(),content_type=content_type)
        if path=='/dashboard/session':
            state['authorized']=request.request.method=='POST'
            return request.fulfill(status=204)
        if path=='/dashboard/control':
            if not state['authorized']:
                return request.fulfill(status=401,json={})
            if request.request.method=='POST':
                change=request.request.post_data_json
                if change['expected']!=state['mode']:
                    return request.fulfill(status=409,json={})
                state['mode']=change['mode']
            return request.fulfill(status=200,json={'mode':state['mode']})
        if path=='/dashboard/data':
            code=503 if state['offline'] else 200 if state['authorized'] else 401
            return request.fulfill(status=code,json=FIXTURE if code==200 else {})
        return request.fulfill(status=404)

    page.route('**/*',route)
    page.goto('http://control.test/dashboard')
    expect(page.get_by_role('heading',name='Owner access')).to_be_visible()
    if width <= 760:
        assert page.locator('.side').bounding_box()['height'] < 80
    page.get_by_label('Gateway owner code').fill('fixture-only')
    page.get_by_role('button',name='Open dashboard').click()
    expect(page.get_by_role('heading',name='Overview',exact=True)).to_be_visible()
    expect(page.locator('#overview-metrics')).to_contain_text('Unavailable')
    expect(page.locator('#control-mode')).to_have_text('Running')
    page.get_by_role('button',name='Stop new work').click()
    expect(page.locator('#control-mode')).to_have_text('Paused')
    page.get_by_role('button',name='Emergency halt').click()
    expect(page.locator('#control-mode')).to_have_text('Halted')
    expect(page.get_by_role('button',name='Stop new work')).to_be_disabled()
    state['offline']=True
    page.get_by_role('button',name='Refresh status').click()
    expect(page.locator('#message')).to_contain_text('Refresh failed')
    expect(page.get_by_role('button',name='Start',exact=True)).to_be_visible()
    state['offline']=False
    page.get_by_role('button',name='Start',exact=True).click()
    expect(page.locator('#control-mode')).to_have_text('Running')
    for key in ('missions','research','rewards','automation','activity','settings','overview'):
        page.get_by_role('navigation').get_by_role('link',name=key,exact=False).press('Enter')
        expect(page.get_by_role('navigation').get_by_role('link',name=key,exact=False)).to_have_attribute('aria-current','page')
        overflow = page.evaluate('''() => document.documentElement.scrollWidth > innerWidth &&
            [...document.querySelectorAll('main *, aside')].filter(node=>node.getBoundingClientRect().right > innerWidth + 1)
                .map(node=>[node.tagName,node.id,node.className]).slice(0,10)''')
        assert not overflow, (width,key,overflow)
        if key=='missions':
            expect(page.get_by_text('Manual play only',exact=False)).to_be_visible()
            expect(page.get_by_text('Account quota unconfirmed',exact=False)).to_be_visible()
            expect(page.get_by_text('Earlier task verification',exact=False)).to_be_visible()
            expect(page.get_by_text('Current run · 300 GLP credited · 0 GLP pending')).to_be_visible()
        if key=='research':
            expect(page.get_by_text('Staged Keccak literal pool',exact=True)).to_be_visible()
        if key=='activity':
            expect(page.locator('#activity-records')).to_contain_text('example:1')
            expect(page.locator('#activity-records')).to_contain_text('example:2')
    page.get_by_role('button',name='Switch color theme').click()
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    page.reload()
    expect(page.get_by_role('heading',name='Overview',exact=True)).to_be_visible()
    expect(page.locator('html')).to_have_attribute('data-theme','dark')
    state['offline']=True
    page.get_by_role('button',name='Refresh status').click()
    expect(page.locator('#message')).to_have_text('Refresh failed. The last verified snapshot is still displayed.')
    expect(page.locator('#overview-metrics')).to_contain_text('700 GLP')
    state['offline']=False
    capture=os.environ.get('DASHBOARD_SCREENSHOTS')
    if capture and width in (390,1440):
        page.get_by_role('button',name='Switch color theme').click()
        page.screenshot(path=f'{capture}/fixture-{width}.png',full_page=True)
    page.get_by_role('button',name='Sign out').click()
    expect(page.get_by_role('heading',name='Owner access')).to_be_visible()
    expect(page.locator('#overview-metrics')).to_be_empty()
    expect(page.locator('#owner-controls')).to_be_hidden()
    assert not errors, errors
    print(f'{width}px · owner controls, keyboard, navigation, no overflow, stale state and logout passed')
    page.close()


def run():
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get('DASHBOARD_CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
        for width in VIEWS:
            run_view(browser, width)
        browser.close()


if __name__=='__main__':
    run()
