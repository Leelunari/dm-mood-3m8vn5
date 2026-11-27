#!/usr/bin/env python3
"""WebKit 저장(내보내기) 동작 프로브."""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = '/workspace/downloads/daily-instamood-filter'
PORT = 8807


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(H, directory=ROOT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

with sync_playwright() as p:
    b = p.webkit.launch()
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1,
                        is_mobile=True, has_touch=True, locale='ko-KR', accept_downloads=True)
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: print('ERR', e))
    pg.on('download', lambda d: print('DL', d.suggested_filename))
    pg.goto('http://127.0.0.1:%d/' % PORT)
    pg.set_input_files('#file', ROOT + '/test/samples/wk_indoor_warm.jpg')
    pg.wait_for_selector('#editor:not([hidden])')
    pg.wait_for_timeout(700)
    print('opened')
    pg.click('.chip[data-fid="ep04"]')
    pg.wait_for_timeout(400)
    print('filtered')
    pg.click('#save')
    pg.wait_for_timeout(1500)
    print('sheet?', pg.evaluate("() => document.getElementById('sheet').classList.contains('open')"))
    print('preview?', pg.evaluate("() => !!document.getElementById('previewImg').src"))
    pg.click('#dlPng')
    pg.wait_for_timeout(1200)
    print('png clicked')
    print('toast', pg.evaluate("() => document.getElementById('savedToast').className"))
    b.close()
print('DONE')
