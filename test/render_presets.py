#!/usr/bin/env python3
"""프리셋 10종 렌더 확인용 도구.

샘플 사진마다 10종 프리셋 + 원본을 캔버스에서 그대로 캡처해
접촉 시트(contact sheet)로 묶는다. 튜닝할 때 눈으로 확인하는 용도.

실행:
  LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu \
    python3 downloads/daily-instamood-filter/test/render_presets.py
"""
import functools
import http.server
import pathlib
import socketserver
import threading

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path('/workspace/downloads/daily-instamood-filter')
OUT = ROOT / 'test' / 'preview'
OUT.mkdir(parents=True, exist_ok=True)
PORT = 8801
BASE = 'http://127.0.0.1:%d/' % PORT

# (파일, 라벨) — 로컬 확인용 샘플
SCENES = [
    ('/workspace/downloads/cream-filter/test/samples/portrait.jpg', 'portrait'),
    ('/workspace/downloads/cream-filter/test/samples/outdoor.jpg', 'outdoor'),
    ('/workspace/downloads/cream-filter/test/samples/indoor_warm.jpg', 'indoor'),
    ('/workspace/downloads/cream-filter/test/samples/product.jpg', 'product'),
]
REF = ROOT / 'ref' / 'all'
REF_FILES = [('af4d47fb243d7.jpg', 'ref_cafe'), ('19574c1db3c23.jpg', 'ref_dog'),
             ('b76cf037b4b53.jpg', 'ref_beach'), ('d750d252663b9.jpg', 'ref_food')]

FIDS = ['none', 'ep01', 'ep02', 'ep03', 'ep04', 'ep05', 'ep06', 'ep07', 'ep08', 'ep09', 'ep10']


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(Handler, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def sheet(paths, labels, out, cols=6, cell=(300, 300)):
    rows = (len(paths) + cols - 1) // cols
    W, H = cell[0], cell[1] + 20
    sh = Image.new('RGB', (cols * W, rows * H), 'white')
    d = ImageDraw.Draw(sh)
    for i, (p, lab) in enumerate(zip(paths, labels)):
        im = Image.open(p).convert('RGB')
        im.thumbnail((cell[0] - 8, cell[1] - 8))
        x, y = (i % cols) * W, (i // cols) * H
        sh.paste(im, (x + 4, y + 20))
        d.text((x + 6, y + 5), lab, fill='black')
    sh.save(out)
    print('sheet', out, sh.size)


def main():
    serve()
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={'width': 420, 'height': 900}, device_scale_factor=1,
                            is_mobile=True, has_touch=True, locale='ko-KR')
        page = ctx.new_page()
        page.goto(BASE, wait_until='load')
        page.wait_for_selector('#pick')

        scenes = [(s, n) for s, n in SCENES if pathlib.Path(s).exists()]
        for f, n in REF_FILES:
            if (REF / f).exists():
                scenes.append((str(REF / f), n))

        for path, name in scenes:
            page.goto(BASE, wait_until='load')
            page.set_input_files('#file', path)
            page.wait_for_selector('#editor:not([hidden])')
            page.wait_for_timeout(900)
            # 프리셋 자체의 색을 보려고 강도 100%로 올린다
            page.evaluate("""() => { const i = document.getElementById('strength'); i.value='100'; i.dispatchEvent(new Event('input',{bubbles:true})); i.dispatchEvent(new Event('change',{bubbles:true})); }""")
            page.wait_for_timeout(300)
            caps, labs = [], []
            for fid in FIDS:
                page.click('#filterBar .chip[data-fid="%s"]' % fid)
                page.wait_for_timeout(140)
                cap = OUT / ('canvas_%s_%s.jpg' % (name, fid))
                data = page.evaluate("() => document.getElementById('view').toDataURL('image/jpeg', 0.93)")
                import base64
                cap.write_bytes(base64.b64decode(data.split(',')[1]))
                caps.append(str(cap))
                labs.append(fid)
            sheet(caps, labs, OUT / ('sheet_%s.png' % name), cols=6, cell=(420, 420))
        b.close()


if __name__ == '__main__':
    main()
