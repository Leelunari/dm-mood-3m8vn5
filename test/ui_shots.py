#!/usr/bin/env python3
"""UI 스크린샷 캡처 (디자인 확인용)."""
import functools
import http.server
import pathlib
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path('/workspace/downloads/daily-instamood-filter')
PORT = 8804


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
OUT = ROOT / 'test' / 'screens'
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2,
                        is_mobile=True, has_touch=True, locale='ko-KR')
    pg = ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto('http://127.0.0.1:%d/' % PORT)
    pg.wait_for_timeout(600)
    pg.screenshot(path=str(OUT / 'ui_start.png'))
    pg.screenshot(path=str(OUT / 'ui_start_full.png'), full_page=True)
    pg.set_input_files('#file', '/workspace/downloads/cream-filter/test/samples/portrait.jpg')
    pg.wait_for_selector('#editor:not([hidden])')
    pg.wait_for_timeout(1200)
    pg.screenshot(path=str(OUT / 'ui_editor.png'))
    pg.click('#tweakToggle')
    pg.wait_for_timeout(400)
    pg.screenshot(path=str(OUT / 'ui_editor_tweak.png'))
    pg.click('#zoomBtn')
    pg.wait_for_timeout(600)
    pg.screenshot(path=str(OUT / 'ui_zoom.png'))
    pg.click('#zoomClose')
    pg.wait_for_timeout(200)
    pg.click('#save')
    pg.wait_for_timeout(1500)
    pg.screenshot(path=str(OUT / 'ui_sheet.png'))
    pg.click('#closeSheet')
    pg.click('#helpBtn')
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(OUT / 'ui_help.png'))
    print('ERRS', errs)
    b.close()
