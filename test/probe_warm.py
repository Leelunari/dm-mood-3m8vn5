#!/usr/bin/env python3
"""warm 슬라이더 동작 확인용 프로브."""
import functools
import http.server
import socketserver
import threading

from playwright.sync_api import sync_playwright

ROOT = '/workspace/downloads/daily-instamood-filter'
PORT = 8805


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(H, directory=ROOT))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

STATS = """() => {
  const c = document.getElementById('view');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let r=0,b=0,n=0; const N=d.length;
  for (let i=0;i<N;i+=4*11){ r+=d[i]; b+=d[i+2]; n++; }
  return {r:r/n,b:b/n,wb:(r-b)/n,cfg: window.__insta.state.docs[0].cfg};
}"""

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto('http://127.0.0.1:%d/' % PORT)
    pg.set_input_files('#file', '/workspace/downloads/daily-instamood-filter/test/samples/indoor_warm.jpg')
    pg.wait_for_selector('#editor:not([hidden])')
    pg.wait_for_timeout(900)
    print('base', pg.evaluate(STATS))
    pg.click('#tweakToggle')
    pg.wait_for_timeout(200)
    for v in (20, -20):
        pg.evaluate("""(v) => { const i = document.getElementById('warm'); i.value=String(v);
          i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true})); }""", v)
        pg.wait_for_timeout(600)
        print('warm', v, pg.evaluate(STATS))
    b.close()
