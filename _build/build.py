#!/usr/bin/env python3
"""template.html + app.js -> index.html (단일 파일, 외부 요청 0건)"""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
tpl = (HERE / 'template.html').read_text(encoding='utf-8')
app = (HERE / 'app.js').read_text(encoding='utf-8')

marker = '/*__APP_JS__*/'
assert marker in tpl, 'marker missing'
out = tpl.replace(marker, app)
(ROOT / 'index.html').write_text(out, encoding='utf-8')
print('index.html', len(out), 'bytes')
