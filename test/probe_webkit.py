#!/usr/bin/env python3
"""WebKit 크래시 지점 확인용 프로브 (샘플 크기별)."""
import functools
import http.server
import pathlib
import socketserver
import sys
import threading

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path('/workspace/downloads/daily-instamood-filter')
PORT = 8806
TMP = pathlib.Path('/workspace/downloads/daily-instamood-filter/test/tmp')
TMP.mkdir(parents=True, exist_ok=True)


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(H, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

W = int(sys.argv[1]) if len(sys.argv) > 1 else 720
src = ROOT / 'test/samples/indoor_warm.jpg'
im = Image.open(src)
k = W / im.width
small = TMP / ('w%d.jpg' % W)
im.resize((W, int(im.height * k))).save(small, quality=88)

with sync_playwright() as p:
    b = p.webkit.launch()
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1,
                        is_mobile=True, has_touch=True, locale='ko-KR')
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: print('ERR', e))
    pg.goto('http://127.0.0.1:%d/' % PORT)
    pg.set_input_files('#file', str(small))
    pg.wait_for_selector('#editor:not([hidden])')
    pg.wait_for_timeout(700)
    print('opened', W, pg.evaluate("() => window.__insta.state.canvas"))
    pg.evaluate("""() => { const i=document.getElementById('strength'); i.value='60';
      i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true})); }""")
    pg.click('.chip[data-fid="ep05"]')
    pg.wait_for_timeout(500)
    print('filter ok')
    pg.click('#cropBtn')
    pg.wait_for_timeout(300)
    print('crop mode ok')
    pg.click('.ratio[data-ratio="4:5"]')
    pg.wait_for_timeout(300)
    print('ratio ok')
    pg.click('#cropApply')
    pg.wait_for_timeout(900)
    print('apply ok', pg.evaluate("() => window.__insta.state.canvas"))
    pg.click('#cropBtn'); pg.wait_for_timeout(300)
    pg.click('#cropRotate'); pg.wait_for_timeout(800)
    print('rotate ok', pg.evaluate("() => window.__insta.state.canvas"))
    pg.click('#cropFlip'); pg.wait_for_timeout(600)
    print('flip ok')
    pg.click('#cropApply'); pg.wait_for_timeout(700)
    print('apply2 ok', pg.evaluate("() => window.__insta.state.canvas"))
    pg.click('#reset'); pg.wait_for_timeout(800)
    print('reset ok', pg.evaluate("() => window.__insta.state.canvas"))
    b.close()
print('DONE')
