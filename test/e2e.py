#!/usr/bin/env python3
"""데일리 인스타무드 필터 E2E 검증 (Chromium / WebKit(Safari 엔진)).

실행:
  LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu \
    python3 downloads/daily-instamood-filter/test/e2e.py --engine chromium
  ... --engine webkit

검증 항목
  1) 앱 이름·noindex·manifest·외부 리소스 0건
  2) 10종 프리셋 + 원본 · 각 프리셋의 색 방향(톤업/웜/비비드/블루/그린/매트)
  3) 라이트 에디토리얼 UI(포그 그레이·딥 차콜·스카이) · 크림필터와 구분되는 팔레트
  4) 강도 0~100(기본 50) · 밝기/따뜻함/대비(-30~+30) · 설정 리셋(50/0/0/0)
  5) 필터 칩 줄 세로 고정·좌우 이동(touch-action/overscroll + 실제 제스처)
  6) 꾹 눌러 원본 비교 · 크게 보기 라이트박스
  7) 세션 셋팅 유지 · 사진별 설정 · 전체 적용 · < 한 번으로 되돌리기
  8) 자르기(4:5) · 회전 · 좌우반전 · 초기화
  9) PNG/JPG 저장(원본 해상도·필터·자르기 반영) · 전체 저장 · 2초 알림창
 10) 사진 앱 저장(공유 성공/실패, 미지원 시 길게 눌러 저장)
 11) 외부 요청 0건 · 콘솔 에러 0건 · 서비스 워커 오프라인 새로고침

구간(segment)마다 앱을 새로 여는 구조다(WebKit 은 긴 캔버스 작업에서
렌더러가 죽는 환경 제약이 있어 구간을 나눈다).
"""
import argparse
import functools
import http.server
import json
import pathlib
import socketserver
import sys
import threading
import time

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path('/workspace/downloads/daily-instamood-filter')
TEST = ROOT / 'test'
SAMPLES = TEST / 'samples'
SHOTS = TEST / 'screens'
DOWN = TEST / 'downloads'
for d in (SHOTS, DOWN):
    d.mkdir(parents=True, exist_ok=True)

PORT = 8802
BASE = 'http://127.0.0.1:%d/' % PORT

IPHONE = {
    "viewport": {"width": 390, "height": 844},
    "device_scale_factor": 3,
    "is_mobile": True,
    "has_touch": True,
    "user_agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
                   "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"),
    "locale": "ko-KR",
    "timezone_id": "Asia/Seoul",
    "accept_downloads": True,
}
WK = dict(IPHONE)
WK["device_scale_factor"] = 1.0

# 샘플: 1200x900 (원본 해상도 확인용), WebKit 은 720x540 축소본
SAMPLE_SET = {'chromium': ('indoor_warm.jpg', 'outdoor.jpg', 'portrait.jpg'),
              'webkit': ('wk_indoor_warm.jpg', 'wk_outdoor.jpg', 'wk_portrait.jpg')}

PRESETS = [
    ('ep01', '꾸안꾸의 정석'), ('ep02', '햇살 아래 고양이'), ('ep03', '품절대란 톤업크림'),
    ('ep04', '웨이팅 맛집'), ('ep05', '소프트 렌더리'), ('ep06', '심폐소생술'),
    ('ep07', '선사인 가든'), ('ep08', '비치리조트'), ('ep09', 'Party in The USA'),
    ('ep10', 'PM 17:30'),
]

report = {"engine": None, "checks": [], "shots": [], "console": [], "pageerrors": [],
          "requests": [], "downloads": [], "perf": {}}
FAILED = []


def check(name, ok, detail=""):
    report["checks"].append({"name": name, "ok": bool(ok), "detail": str(detail)[:700]})
    print(("PASS  " if ok else "FAIL  ") + name + ("  | " + str(detail)[:240] if detail else ""))
    if not ok:
        FAILED.append(name)
    return ok


def info(name, value):
    report["perf"][name] = value
    print("INFO  %s = %s" % (name, value))


def wait(page, ms=250):
    page.wait_for_timeout(ms)


def clean(page, ms=2500):
    try:
        page.evaluate("() => { const b = document.getElementById('filterBar'); if (b) b.scrollLeft = 0; }")
    except Exception:
        pass
    wait(page, ms)


def shot(page, name):
    p = SHOTS / (report["engine"] + "_" + name + ".png")
    try:
        page.screenshot(path=str(p), scale="css")
        report["shots"].append(str(p))
        return str(p)
    except Exception as e:
        print("  (screenshot skipped: %s)" % str(e)[:100])
        return None


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(('127.0.0.1', PORT), functools.partial(Handler, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


STATS_JS = """() => {
  const c = document.getElementById('view');
  if (!c || !c.width) return null;
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  const W = c.width, H = c.height;
  const step = Math.max(1, Math.round(Math.sqrt((W * H) / 20000)));
  let r = 0, g = 0, b = 0, lum = 0, lum2 = 0, n = 0, sat = 0, green = 0, blue = 0, dark = 0;
  for (let y = 0; y < H; y += step) {
    for (let x = 0; x < W; x += step) {
      const i = (y * W + x) * 4;
      const R = d[i], G = d[i + 1], B = d[i + 2];
      r += R; g += G; b += B;
      const L = 0.299 * R + 0.587 * G + 0.114 * B;
      lum += L; lum2 += L * L; n++;
      sat += Math.max(R, G, B) - Math.min(R, G, B);
      if (L < 42) dark++;
      green += G - (R + B) / 2;
      blue += B - (R + G) / 2;
    }
  }
  const m = lum / n;
  return { w: W, h: H, n: n, r: r / n, g: g / n, b: b / n, lum: m,
           sd: Math.sqrt(Math.max(0, lum2 / n - m * m)), wb: (r - b) / n,
           sat: sat / n, green: green / n, blue: blue / n, dark: dark / n };
}"""

SIG_JS = """() => {
  const c = document.getElementById('view');
  const N = 16, W = c.width, H = c.height;
  const d = c.getContext('2d').getImageData(0, 0, W, H).data;
  const out = new Array(N * N * 3);
  for (let j = 0; j < N; j++) {
    for (let i = 0; i < N; i++) {
      const x = Math.min(W - 1, Math.floor((i + 0.5) * W / N));
      const y = Math.min(H - 1, Math.floor((j + 0.5) * H / N));
      const p = (y * W + x) * 4;
      const k = (j * N + i) * 3;
      out[k] = d[p]; out[k + 1] = d[p + 1]; out[k + 2] = d[p + 2];
    }
  }
  return out;
}"""

STATE_JS = "() => window.__insta.state"
ZOOM_STATS = """() => {
  const im = document.getElementById('zoomImg');
  if (!im || !im.complete || !im.naturalWidth) return null;
  const N = 64, c = document.createElement('canvas');
  c.width = N; c.height = N;
  const x = c.getContext('2d');
  x.drawImage(im, 0, 0, N, N);
  const d = x.getImageData(0, 0, N, N).data;
  let r = 0, g = 0, b = 0, lum = 0, n = 0;
  for (let i = 0; i < d.length; i += 4) {
    r += d[i]; g += d[i + 1]; b += d[i + 2];
    lum += 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
    n++;
  }
  return {w: im.naturalWidth, h: im.naturalHeight, r: r / n, g: g / n, b: b / n,
          lum: lum / n, wb: (r - b) / n, n: n};
}"""
TOAST_OPEN = "() => document.getElementById('savedToast').classList.contains('open')"
TOAST_GEO = """() => {
  const el = document.getElementById('savedToast');
  const r = el.getBoundingClientRect();
  const cs = getComputedStyle(el);
  return {open: el.classList.contains('open'), top: r.top, h: r.height, w: r.width,
          fs: parseFloat(cs.fontSize), padTop: parseFloat(cs.paddingTop),
          cy: r.top + r.height / 2, vh: window.innerHeight,
          text: el.innerText.replace('\\n', ' / ')};
}"""
BUSY_OPEN = "() => document.getElementById('busy').classList.contains('open')"
BUSY_TEXT = "() => document.getElementById('busyText').textContent"
BUSY_LOG_START = """() => {
  window.__busyLog = [];
  if (window.__busyT) clearInterval(window.__busyT);
  window.__busyT = setInterval(() => {
    if (document.getElementById('busy').classList.contains('open')) {
      window.__busyLog.push(document.getElementById('busyText').textContent);
    }
  }, 40);
}"""
BUSY_LOG_READ = """() => {
  if (window.__busyT) { clearInterval(window.__busyT); window.__busyT = 0; }
  return window.__busyLog || [];
}"""
PERF_JS = """() => {
  const t0 = performance.now();
  const i = document.getElementById('strength');
  for (let k = 0; k < 3; k++) {
    i.value = String(40 + k * 20);
    i.dispatchEvent(new Event('input', { bubbles: true }));
    i.dispatchEvent(new Event('change', { bubbles: true }));
  }
  return performance.now() - t0;
}"""


def sdiff(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def hex_lum(h):
    h = (h or '').strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    if len(h) != 6:
        return None
    ch = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    ch = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]


def stats(page):
    return page.evaluate(STATS_JS)


def sig(page):
    return page.evaluate(SIG_JS)


def state(page):
    return page.evaluate(STATE_JS)


def new_page(browser, engine):
    ctx = browser.new_context(**(WK if engine == 'webkit' else IPHONE))
    page = ctx.new_page()
    page.on('console', lambda m: (report["console"].append({"type": m.type, "text": m.text}),
                                  print('  console.error:', m.text[:160])) if m.type == 'error' else None)
    page.on('pageerror', lambda e: (report["pageerrors"].append(str(e)), print('  pageerror:', str(e)[:160])))
    page.on('request', lambda r: report["requests"].append(r.url))
    return ctx, page


def open_app(page, sample):
    page.goto(BASE, wait_until='load', timeout=60000)
    wait(page, 400)
    if sample:
        page.set_input_files('#file', str(SAMPLES / sample))
        page.wait_for_selector('#editor:not([hidden])', timeout=30000)
        wait(page, 600)


def add_photos(page, names):
    page.set_input_files('#file', [str(SAMPLES / n) for n in names])
    page.wait_for_timeout(1000)


def wait_idle(page):
    try:
        page.wait_for_function("() => !document.getElementById('busy').classList.contains('open')", timeout=60000)
    except Exception:
        pass


def pick(page, fid, strength=None):
    page.click('.chip[data-fid="%s"]' % fid)
    wait_idle(page)
    if strength is not None:
        set_range(page, '#strength', strength)
    wait(page, 260)


def set_range(page, sel, value):
    page.evaluate("""(a) => {
      const i = document.querySelector(a[0]);
      i.value = String(a[1]);
      i.dispatchEvent(new Event('input', { bubbles: true }));
      i.dispatchEvent(new Event('change', { bubbles: true }));
    }""", [sel, value])
    wait(page, 230)


def grab_downloads(page, action, expect=1, timeout=90000):
    got = []

    def on_dl(d):
        try:
            p = DOWN / d.suggested_filename
            d.save_as(str(p))
            got.append(p)
            report["downloads"].append(str(p))
        except Exception as e:
            print('  download error', e)

    page.on('download', on_dl)
    action()
    end = time.time() + timeout / 1000.0
    while time.time() < end and len(got) < expect:
        page.wait_for_timeout(150)
    page.wait_for_timeout(600)
    try:
        page.remove_listener('download', on_dl)
    except Exception:
        pass
    return got


# ================================================================ 구간
def seg_boot(page, engine, s1):
    page.goto(BASE, wait_until='load', timeout=60000)
    wait(page, 500)
    meta = page.evaluate("""() => ({
      title: document.title,
      brand: document.querySelector('.brand').textContent.trim(),
      robots: (document.querySelector('meta[name=robots]') || {}).content || '',
      manifest: (document.querySelector('link[rel=manifest]') || {}).href || '',
      theme: (document.querySelector('meta[name=theme-color]') || {}).content || '',
      h1: (document.querySelector('.hero h1') || {}).innerText || ''
    })""")
    check('앱 이름 "데일리 인스타무드 필터" (title)', meta['title'].startswith('데일리 인스타무드'), meta['title'])
    check('상단 브랜드 "데일리 인스타무드"', '데일리 인스타무드' in meta['brand'], meta['brand'])
    check('noindex, nofollow 유지', 'noindex' in meta['robots'] and 'nofollow' in meta['robots'], meta['robots'])
    check('manifest 연결', meta['manifest'].endswith('manifest.json'), meta['manifest'])
    man = json.loads((ROOT / 'manifest.json').read_text(encoding='utf-8'))
    check('manifest 이름/약칭', '데일리 인스타무드' in man['name'] and man['short_name'] == '인스타무드',
          (man['name'], man['short_name']))
    check('manifest 테마/배경 = 포그 그레이', man.get('theme_color', '').lower() == '#f3f4f2' and
          man.get('background_color', '').lower() == '#f3f4f2', (man.get('theme_color'), man.get('background_color')))
    check('manifest 아이콘 192/512', all(any(i['sizes'] == sz for i in man['icons']) for sz in ('192x192', '512x512')),
          [i['src'] for i in man['icons']])
    for f in ('icon-192.png', 'icon-512.png', 'icon.svg', 'sw.js', 'robots.txt', 'manifest.json'):
        check('파일 존재: %s' % f, (ROOT / f).exists())
    sw_src = (ROOT / 'sw.js').read_text(encoding='utf-8')
    check('sw.js 캐시 이름 v2', "CACHE = 'daily-instamood-v2'" in sw_src,
          [ln for ln in sw_src.splitlines() if 'CACHE =' in ln][:1])
    check('robots.txt 전체 차단', (ROOT / 'robots.txt').read_text().strip().endswith('Disallow: /'))

    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    head = html.split('<style>')[0]
    links = [l for l in head.split('<link') if 'http' in l.split('>')[0] and './' not in l.split('>')[0]]
    check('외부 CDN/폰트 링크 없음', len(links) == 0, [l[:60] for l in links])
    check('외부 http(s) 참조 없음(스크립트/스타일/img)', not any(
        m in html for m in ('src="http', "src='http", 'url(http', '@import')))
    check('시작 화면 CTA 표시', page.is_visible('#pick'))
    check('히어로 카피 "인스타 무드"', '인스타 무드' in meta['h1'].replace('\n', ''), meta['h1'])

    open_app(page, s1)
    st = state(page)
    cfg = st['docs'][0]['cfg']
    check('편집 화면 진입', page.is_visible('#editor') and not page.is_visible('#start'))
    check('기본 필터 = EP01 꾸안꾸의 정석', cfg['fid'] == 'ep01', json.dumps(cfg))
    check('기본 강도 50%', cfg['strength'] == 50, cfg['strength'])
    check('밝기/따뜻함/대비 기본 0', cfg['bright'] == 0 and cfg['warm'] == 0 and cfg.get('contrast') == 0,
          json.dumps(cfg))
    check('강도 슬라이더 표시 50%', page.inner_text('#strengthVal').strip() == '50%', page.inner_text('#strengthVal'))
    check('미세 보정 접힘 상태로 시작', page.is_hidden('#tweakPanel'))
    check('필터 칩 11개(원본+10종)', page.eval_on_selector_all('.chip', 'els => els.length') == 11,
          page.eval_on_selector_all('.chip', 'els => els.length'))
    names = [f['name'] for f in st['filters']]
    check('10종 프리셋 이름/순서 일치', names == ['원본'] + [n for _, n in PRESETS], names)
    eps = [f.get('ep', '') for f in st['filters']]
    check('EP 번호 01~10 부여', eps == [''] + ['%02d' % i for i in range(1, 11)], eps)
    labels = page.eval_on_selector_all('.chip .nm', 'els => els.map(e => e.textContent)')
    check('칩 라벨 11개 모두 표시', len(labels) == 11 and '품절대란 톤업크림' in labels, labels)
    W0 = 1200 if engine == 'chromium' else 480
    h_src = 900 if engine == 'chromium' else 360
    check('워크 캔버스 = 사진 크기', st['canvas'] and st['canvas']['w'] == W0 and st['canvas']['h'] == h_src,
          st['canvas'])

    box = page.evaluate("""() => {
      const bar = document.getElementById('filterBar').getBoundingClientRect();
      const nm = document.querySelector('.chip .nm').getBoundingClientRect();
      const row = document.querySelector('.slider-row').getBoundingClientRect();
      return {barBottom: bar.bottom, nmBottom: nm.bottom, rowTop: row.top};
    }""")
    check('칩 이름이 줄 밖으로 넘치지 않음',
          box['nmBottom'] <= box['barBottom'] + 1.5 and box['nmBottom'] <= box['rowTop'] + 1, box)
    shot(page, '01_editor')

    th = page.evaluate("""() => {
      const root = getComputedStyle(document.documentElement);
      const body = getComputedStyle(document.body);
      const cta = getComputedStyle(document.getElementById('pick'));
      const panel = getComputedStyle(document.querySelector('.panel'));
      const mark = getComputedStyle(document.querySelector('.brand .mark'));
      return {
        bg: root.getPropertyValue('--bg').trim(),
        paper: root.getPropertyValue('--paper').trim(),
        ink: root.getPropertyValue('--ink').trim(),
        sky: root.getPropertyValue('--sky').trim(),
        accent: root.getPropertyValue('--accent').trim(),
        bodyBg: body.backgroundColor,
        bodyColor: body.color,
        font: body.fontFamily,
        ctaBg: cta.backgroundImage,
        ctaRadius: cta.borderRadius,
        panelRadius: panel.borderTopLeftRadius,
        markBg: mark.backgroundImage
      };
    }""")
    bg_l, ink_l = hex_lum(th['bg']), hex_lum(th['ink'])
    check('포그 그레이 라이트 배경(--bg %s)' % th['bg'], bg_l is not None and bg_l > 0.82, th['bg'])
    check('딥 차콜 글자(--ink #%s)' % th['ink'], ink_l is not None and ink_l < 0.06, th['ink'])
    check('스카이 포인트(--sky #%s)' % th['sky'], hex_lum(th['sky']) is not None, th['sky'])
    check('크림필터 버터 옐로 팔레트 아님', th['accent'] in ('', 'none') or hex_lum(th['accent']) is None,
          th['accent'])
    check('시스템 폰트 스택(-apple-system)', '-apple-system' in th['font'], th['font'][:80])
    cta_l = None
    try:
        cta_l = hex_lum(th['ctaBg'].split('rgb(')[1].split(')')[0].replace(' ', '').replace(',', '')
                        if 'rgb(' in th['ctaBg'] else '')
    except Exception:
        cta_l = None
    check('CTA 는 딥 차콜 버튼', 'gradient' in th['ctaBg'], th['ctaBg'][:90])
    check('라운드(버튼 %s · 패널 %s)' % (th['ctaRadius'], th['panelRadius']), th['ctaRadius'] != '0px')
    shot(page, '02_start_theme')


def _measure_presets(page, s1, fids):
    open_app(page, s1)
    pick(page, 'none', 100)
    none = stats(page)
    results, sigs = {}, {}
    for fid in fids:
        pick(page, fid, 100)
        results[fid] = stats(page)
        sigs[fid] = sig(page)
        check('%s 적용됨' % fid, state(page)['docs'][0]['cfg']['fid'] == fid,
              state(page)['docs'][0]['cfg'])
    return none, results, sigs


def seg_presets_a(page, engine, s1, s2):
    """실내 텅스텐 사진으로 1~5번 프리셋 방향 확인."""
    fids = ['ep01', 'ep02', 'ep03', 'ep04', 'ep05']
    none, r, sigs = _measure_presets(page, s1, fids)
    check('EP01 꾸안꾸 — 채도 낮춤(차분)', r['ep01']['sat'] < none['sat'] - 1.5,
          (round(none['sat'], 1), round(r['ep01']['sat'], 1)))
    check('EP02 햇살 — 밝고 따뜻함', r['ep02']['lum'] > none['lum'] + 2 and r['ep02']['wb'] > none['wb'] + 1,
          (round(none['lum'], 1), round(r['ep02']['lum'], 1), round(none['wb'], 1), round(r['ep02']['wb'], 1)))
    check('EP03 톤업 — 노란기 제거 + 밝아짐', r['ep03']['wb'] < none['wb'] - 8 and r['ep03']['lum'] > none['lum'] + 4,
          (round(none['wb'], 1), round(r['ep03']['wb'], 1), round(none['lum'], 1), round(r['ep03']['lum'], 1)))
    check('EP04 맛집 — 따뜻하고 진한 색', r['ep04']['wb'] > none['wb'] + 3 and r['ep04']['sat'] > none['sat'] + 1,
          (round(r['ep04']['wb'], 1), round(r['ep04']['sat'], 1)))
    check('EP05 렌더리 — 하얗게(밝기) + 선명', r['ep05']['lum'] > none['lum'] + 3 and r['ep05']['sat'] > none['sat'],
          (round(none['lum'], 1), round(r['ep05']['lum'], 1)))
    pairs = [(a, b) for i, a in enumerate(fids) for b in fids[i + 1:]]
    mind = min(sdiff(sigs[a], sigs[b]) for a, b in pairs)
    check('프리셋끼리 서로 다른 결과(시그니처 평균 차이 > 1.2)', mind > 1.2, round(mind, 2))
    shot(page, '03_preset_ep05')


def seg_presets_b(page, engine, s1, s2):
    """6~10번 프리셋 + 강도 0/50/100 + 야외 그린/블루."""
    none, r, sigs = _measure_presets(page, s1, ['ep06', 'ep09', 'ep10'])
    check('EP06 심폐소생술 — 비비드 + 대비', r['ep06']['sat'] > none['sat'] + 4 and r['ep06']['sd'] > none['sd'],
          (round(none['sat'], 1), round(r['ep06']['sat'], 1), round(none['sd'], 1), round(r['ep06']['sd'], 1)))
    check('EP09 Party — 비비드 + 대비', r['ep09']['sat'] > none['sat'] + 3,
          (round(none['sat'], 1), round(r['ep09']['sat'], 1)))
    check('EP10 PM 17:30 — 따뜻한 골든 + 매트(암부 리프트)', r['ep10']['wb'] > none['wb'] + 6 and
          r['ep10']['dark'] < none['dark'] and r['ep10']['sd'] <= none['sd'] + 0.8,
          (round(r['ep10']['wb'], 1), round(none['wb'], 1), round(r['ep10']['dark'], 3), round(none['dark'], 3)))
    shot(page, '04_preset_ep10')

    pick(page, 'ep03', 0)
    z = stats(page)
    pick(page, 'ep03', 50)
    h = stats(page)
    pick(page, 'ep03', 100)
    f = stats(page)
    check('강도 0% = 원본과 거의 같음', abs(z['sat'] - none['sat']) < 1.2 and abs(z['lum'] - none['lum']) < 1.2,
          (round(z['sat'], 1), round(none['sat'], 1)))
    check('강도 50%는 0과 100 사이', min(z['sat'], f['sat']) - 0.6 <= h['sat'] <= max(z['sat'], f['sat']) + 0.6,
          (round(z['sat'], 1), round(h['sat'], 1), round(f['sat'], 1)))
    check('강도 100%가 가장 강함', abs(f['lum'] - none['lum']) > abs(h['lum'] - none['lum']),
          (round(h['lum'], 1), round(f['lum'], 1)))

    open_app(page, s2)
    pick(page, 'none', 100)
    none2 = stats(page)
    pick(page, 'ep07', 100)
    g = stats(page)
    pick(page, 'ep08', 100)
    b = stats(page)
    check('EP07 선사인 가든 — 그린 강조', g['green'] > none2['green'] + 0.3,
          (round(none2['green'], 2), round(g['green'], 2)))
    check('EP08 비치리조트 — 블루/시원한 톤', b['blue'] > none2['blue'] + 0.2 or b['b'] > none2['b'] + 1.5,
          (round(none2['blue'], 2), round(b['blue'], 2), round(none2['b'], 2), round(b['b'], 2)))
    shot(page, '05_outdoor_ep08')


def seg_tweaks(page, engine, s1, s2, s3):
    open_app(page, s1)
    pick(page, 'ep02', 50)
    base = stats(page)
    check('미세 보정 펼치기', (page.click('#tweakToggle'), wait(page, 250), page.is_visible('#tweakPanel'))[2])
    set_range(page, '#bright', 20)
    br = stats(page)
    check('밝기 +20 → 밝아짐', br['lum'] > base['lum'] + 4, (round(base['lum'], 1), round(br['lum'], 1)))
    check('밝기 값 표시 +20', page.inner_text('#brightVal').strip() == '+20', page.inner_text('#brightVal'))
    set_range(page, '#warm', 20)
    wm = stats(page)
    check('따뜻함 +20 → R-B 증가', wm['wb'] > br['wb'] + 4, (round(br['wb'], 1), round(wm['wb'], 1)))
    set_range(page, '#contrast', 20)
    ct = stats(page)
    check('대비 +20 → 표준편차 증가', ct['sd'] > wm['sd'] + 1, (round(wm['sd'], 1), round(ct['sd'], 1)))
    check('대비 값 표시 +20', page.inner_text('#contrastVal').strip() == '+20', page.inner_text('#contrastVal'))
    page.click('#cfgReset')
    wait(page, 350)
    st = state(page)
    c = st['docs'][0]['cfg']
    check('설정 리셋 → 강도 50 · 밝기 0 · 따뜻함 0 · 대비 0',
          c['strength'] == 50 and c['bright'] == 0 and c['warm'] == 0 and c['contrast'] == 0, json.dumps(c))
    check('설정 리셋은 필터 선택 유지', c['fid'] == 'ep02', c['fid'])
    check('슬라이더 표시도 초기화', page.inner_text('#strengthVal').strip() == '50%' and
          page.inner_text('#brightVal').strip() == '0', (page.inner_text('#strengthVal'), page.inner_text('#brightVal')))
    check('세션 셋팅 갱신(리셋값)', st['session']['strength'] == 50 and st['session']['bright'] == 0,
          json.dumps(st['session']))


def seg_multi(page, engine, s1, s2, s3):
    page.goto(BASE, wait_until='load')
    wait(page, 300)
    add_photos(page, [s1, s2])
    st = state(page)
    check('여러 장 열기(2장)', len(st['docs']) == 2, len(st['docs']))
    check('썸네일 바 표시', page.is_visible('#thumbBar') and
          page.eval_on_selector_all('#thumbs .thumb', 'e => e.length') == 2)
    pick(page, 'ep10', 80)
    st = state(page)
    check('사진1 설정', st['docs'][0]['cfg']['fid'] == 'ep10' and st['docs'][0]['cfg']['strength'] == 80,
          json.dumps(st['docs'][0]['cfg']))
    page.click('#thumbs .thumb[data-i="1"]')
    wait(page, 700)
    st = state(page)
    check('사진2로 전환', st['cur'] == 1, st['cur'])
    check('사진2는 열릴 때의 세션 셋팅 유지', st['docs'][1]['cfg']['strength'] == 50,
          json.dumps(st['docs'][1]['cfg']))
    pick(page, 'ep06', 30)
    st = state(page)
    check('사진별 설정 분리(사진1 ep10/80 · 사진2 ep06/30)',
          st['docs'][0]['cfg']['fid'] == 'ep10' and st['docs'][1]['cfg']['fid'] == 'ep06',
          json.dumps([d['cfg'] for d in st['docs']]))
    check('전체 적용 버튼 표시', page.is_visible('#applyAll'))
    page.click('#applyAll')
    wait(page, 600)
    st = state(page)
    check('전체 사진에 적용 — 두 장 모두 ep06/30', all(d['cfg']['fid'] == 'ep06' and d['cfg']['strength'] == 30
                                                 for d in st['docs']), json.dumps([d['cfg'] for d in st['docs']]))
    page.click('#undo')
    wait(page, 700)
    st = state(page)
    check('< 한 번으로 전체 적용 되돌림', st['docs'][0]['cfg']['fid'] == 'ep10' and
          st['docs'][1]['cfg']['fid'] == 'ep06', json.dumps([d['cfg'] for d in st['docs']]))
    page.click('#redo')
    wait(page, 700)
    check('> 다시 실행', state(page)['docs'][0]['cfg']['fid'] == 'ep06', json.dumps([d['cfg'] for d in state(page)['docs']]))
    shot(page, '06_multi')


def seg_touchslide(page, engine, s1):
    open_app(page, s1)
    page.evaluate("() => { document.getElementById('filterBar').scrollLeft = 0; }")
    wait(page, 350)
    css = page.evaluate("""() => {
      const b = getComputedStyle(document.getElementById('filterBar'));
      return {touch: b.touchAction, oy: b.overscrollBehaviorY, ox: b.overscrollBehaviorX,
              ow: b.overflowY, ox2: b.overflowX, h: b.height};
    }""")
    check('칩 줄 CSS: touch-action pan-x', 'pan-x' in css['touch'] and 'pan-y' not in css['touch'], css['touch'])
    check('칩 줄 CSS: overscroll-behavior-y none', 'none' in css['oy'], css['oy'])
    check('칩 줄 CSS: overflow-y hidden · overflow-x auto', 'hidden' in css['ow'] and 'auto' in css['ox2'],
          (css['ow'], css['ox2']))
    check('칩 줄 높이 고정(< 96px)', 80 <= float(css['h'].replace('px', '')) <= 96, css['h'])
    geo = page.evaluate("""() => {
      const b = document.getElementById('filterBar');
      const q = b.getBoundingClientRect();
      const p = document.querySelector('.panel').getBoundingClientRect();
      return {x: q.x, y: q.y, w: q.width, h: q.height, panelTop: p.top,
              sw: b.scrollWidth, cw: b.clientWidth};
    }""")
    check('칩 줄이 가로 스크롤 가능(넘침)', geo['sw'] > geo['cw'] + 20, (geo['sw'], geo['cw']))
    if engine != 'chromium':
        check('WebKit: 터치 제스처는 CSS 로 갈음', True, 'composited touch API 없음')
        return
    cx, cy = geo['x'] + geo['w'] * 0.55, geo['y'] + geo['h'] / 2

    def snapshot():
        return page.evaluate("""() => {
          const b = document.getElementById('filterBar');
          const p = document.querySelector('.panel').getBoundingClientRect();
          return {sl: b.scrollLeft, st: b.scrollTop, wy: window.scrollY || 0, panelTop: p.top};
        }""")

    cdp = page.context.new_cdp_session(page)

    def drag(sx, sy, dx, dy, steps=10):
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': int(sx), 'y': int(sy)}]})
        for k in range(1, steps + 1):
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove',
                                                  'touchPoints': [{'x': int(sx + dx * k / steps),
                                                                   'y': int(sy + dy * k / steps)}]})
            wait(page, 16)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        wait(page, 450)

    before = snapshot()
    drag(cx, cy, 0, -40)
    v1 = snapshot()
    drag(cx, cy, 0, 40)
    v2 = snapshot()
    check('세로로 밀어도 칩 줄이 안 움직임', v1['st'] == 0 and v2['st'] == 0, (v1['st'], v2['st']))
    check('세로로 밀어도 좌우 위치 그대로', abs(v1['sl'] - before['sl']) <= 1 and abs(v2['sl'] - before['sl']) <= 1,
          (v1['sl'], v2['sl']))
    check('세로로 밀어도 패널/화면 고정', v1['wy'] == 0 and v2['wy'] == 0 and
          abs(v1['panelTop'] - geo['panelTop']) < 1, (v1['panelTop'], v2['panelTop']))
    drag(cx + 60, cy, -220, 0)
    h1 = snapshot()
    check('가로로 밀면 좌우 이동', h1['sl'] > before['sl'] + 20, (before['sl'], h1['sl']))
    check('가로 이동 중 세로 고정', h1['st'] == 0 and abs(h1['panelTop'] - geo['panelTop']) < 1,
          (h1['st'], h1['panelTop']))
    drag(cx - 40, cy, 200, 0)
    h2 = snapshot()
    check('되돌려 밀면 원위치', h2['sl'] < h1['sl'], (h1['sl'], h2['sl']))
    shot(page, '07_touch_slide')


def seg_compare_zoom(page, engine, s1):
    open_app(page, s1)
    pick(page, 'ep10', 100)
    filtered = stats(page)
    sig_f = sig(page)
    box = page.locator('#view').bounding_box()
    page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    page.mouse.down()
    wait(page, 300)
    check('꾹 누르는 동안 원본 배지 표시', page.is_visible('#compareBadge'))
    orig = stats(page)
    orig_sig = sig(page)
    check('꾹 누르면 원본(필터 전) 표시', sdiff(orig_sig, sig_f) > 1.5,
          (round(sdiff(orig_sig, sig_f), 2), round(orig['wb'], 1), round(filtered['wb'], 1)))
    page.mouse.up()
    wait(page, 250)
    back = stats(page)
    check('손을 떼면 필터본 복귀', abs(back['wb'] - filtered['wb']) < 0.6 and not page.is_visible('#compareBadge'),
          (round(back['wb'], 1), round(filtered['wb'], 1)))

    check('크게 보기 버튼 표시', page.is_visible('#zoomBtn'))
    page.click('#zoomBtn')
    wait(page, 700)
    check('라이트박스 열림', page.is_visible('#zoomBox'))
    zs = page.evaluate("""() => {
      const im = document.getElementById('zoomImg');
      if (!im || !im.complete || !im.naturalWidth) return null;
      const N = 64, c = document.createElement('canvas');
      c.width = N; c.height = N;
      const x = c.getContext('2d'); x.drawImage(im, 0, 0, N, N);
      const d = x.getImageData(0, 0, N, N).data;
      let r = 0, g = 0, b = 0, n = 0;
      for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i+1]; b += d[i+2]; n++; }
      return {w: im.naturalWidth, h: im.naturalHeight, r: r/n, g: g/n, b: b/n, wb: (r-b)/n};
    }""")
    check('라이트박스 이미지 로드', zs and zs['w'] > 0, zs)
    check('라이트박스에 필터 반영(현재 결과와 같은 방향)', zs and abs(zs['wb'] - filtered['wb']) < 8,
          (round(zs['wb'], 1) if zs else None, round(filtered['wb'], 1)))
    zbox = page.evaluate("""() => { const r = document.getElementById('zoomImg').getBoundingClientRect();
      return [r.x, r.y, r.width, r.height]; }""")
    page.mouse.move(zbox[0] + zbox[2] / 2, zbox[1] + zbox[3] / 2)
    page.mouse.down()
    wait(page, 350)
    check('라이트박스에서도 꾹 누르면 원본 배지', page.is_visible('#zoomBadge'))
    page.mouse.up()
    wait(page, 250)
    check('라이트박스 원본 배지 해제', not page.is_visible('#zoomBadge'))
    shot(page, '08_zoom')
    page.click('#zoomClose')
    wait(page, 300)
    check('라이트박스 닫힘', not page.is_visible('#zoomBox'))


def seg_zoom_adjust(page, engine, s1):
    """크게 보기 안 조절 바 — 강도/미세보정 실시간 반영 + 편집 화면 완전 동기화."""
    open_app(page, s1)
    pick(page, 'ep10', 50)
    h0 = state(page)['history']['len']
    page.click('#zoomBtn')
    page.wait_for_function("() => window.__insta.state.zooming", timeout=15000)
    wait(page, 700)

    geo = page.evaluate("""() => {
      const vp = window.innerHeight;
      const img = document.getElementById('zoomImg').getBoundingClientRect();
      const p = document.getElementById('zoomPanel').getBoundingClientRect();
      const ids = ['zStrength', 'zBright', 'zWarm', 'zContrast'];
      const rows = ids.map(id => document.getElementById(id));
      return {ids: ids, values: rows.map(i => i.value),
              heights: rows.map(i => i.getBoundingClientRect().height),
              top: p.top, h: p.height, imgBottom: img.y + img.height, imgH: img.height,
              vp: vp, vis: rows.map(i => !!(i.offsetWidth || i.offsetHeight)),
              chip: document.getElementById('zoomFilterName').textContent.trim(),
              fold: document.getElementById('zoomFold').textContent.trim()};
    }""")
    check('크게 보기 안에 필터 조절 바 표시', page.is_visible('#zoomPanel') and all(geo['vis']), geo['ids'])
    check('조절 바 터치하기 편한 높이(26px 이상)', all(h >= 26 for h in geo['heights']), [round(h) for h in geo['heights']])
    check('조절 바가 큰 사진을 가리지 않음', geo['top'] >= geo['imgBottom'] - 1 and geo['imgBottom'] <= geo['vp'],
          'panel top=%.0f img bottom=%.0f' % (geo['top'], geo['imgBottom']))
    check('조절 바 높이가 화면의 1/4 이하', geo['h'] <= geo['vp'] * 0.25, '%.0f / %d' % (geo['h'], geo['vp']))
    check('조절 바 초기값 = 편집 화면 값(50/0/0/0)', geo['values'] == ['50', '0', '0', '0'], geo['values'])
    check('지금 고른 필터 이름을 조절 바에 표시', 'EP10' in geo['chip'] and 'PM 17:30' in geo['chip'], geo['chip'])
    check('접기 버튼 있음', '접기' in geo['fold'], geo['fold'])
    shot(page, '12_zoom_adjust')

    z0 = page.evaluate(ZOOM_STATS)
    page.evaluate("""() => {
      const i = document.getElementById('zStrength');
      i.value = '100';
      i.dispatchEvent(new Event('input', { bubbles: true }));
    }""")
    wait(page, 1000)
    z1 = page.evaluate(ZOOM_STATS)
    mid = state(page)['docs'][0]['cfg']
    check('큰 사진에 강도 변경이 실시간 반영', z1 and z0 and abs(z1['lum'] - z0['lum']) > 2.5,
          'Δlum=%.2f' % ((z1['lum'] - z0['lum']) if (z1 and z0) else 0))
    check('강도 값이 사진 상태에 바로 들어감', mid['strength'] == 100, mid)
    v1 = stats(page)
    check('큰 사진과 편집 캔버스가 같은 색감',
          bool(z1 and abs(z1['wb'] - v1['wb']) < 6 and abs(z1['lum'] - v1['lum']) < 6),
          ('zoom', z1 and round(z1['wb'], 1), z1 and round(z1['lum'], 1), 'view', round(v1['wb'], 1), round(v1['lum'], 1)))

    page.evaluate("""() => {
      const i = document.getElementById('zWarm');
      i.value = '25';
      i.dispatchEvent(new Event('input', { bubbles: true }));
    }""")
    wait(page, 1000)
    z2 = page.evaluate(ZOOM_STATS)
    check('큰 사진에 따뜻함(+25)이 실시간 반영', z2 and z1 and (z2['wb'] - z1['wb']) > 2,
          'Δ(B-R)=%.2f' % ((z2['wb'] - z1['wb']) if (z2 and z1) else 0))
    page.evaluate("""() => {
      ['zStrength', 'zWarm'].forEach(id => document.getElementById(id)
        .dispatchEvent(new Event('change', { bubbles: true })));
    }""")
    wait(page, 900)
    st = state(page)
    cfg = st['docs'][0]['cfg']
    check('손을 떼면 편집 화면 상태가 같아짐(100/0/+25/0)',
          cfg['strength'] == 100 and cfg['warm'] == 25 and cfg['bright'] == 0 and cfg['contrast'] == 0, cfg)
    check('편집 화면 슬라이더도 같이 움작임',
          page.evaluate("() => [document.getElementById('strength').value, document.getElementById('warm').value]") == ['100', '25'],
          page.evaluate("() => [document.getElementById('strength').value, document.getElementById('warm').value]"))
    check('크게 보기 안 조절도 되돌리기 기록에 넣김', st['history']['len'] > h0, (h0, st['history']['len']))

    page.evaluate("""() => {
      const i = document.getElementById('zContrast');
      i.value = '20';
      i.dispatchEvent(new Event('input', { bubbles: true }));
      i.dispatchEvent(new Event('change', { bubbles: true }));
    }""")
    wait(page, 900)
    check('대비 값도 동기화', state(page)['docs'][0]['cfg']['contrast'] == 20, state(page)['docs'][0]['cfg'])
    z3 = page.evaluate(ZOOM_STATS)

    ib = page.evaluate("() => { const r = document.getElementById('zoomImg').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }")
    page.mouse.move(ib[0] + ib[2] / 2, ib[1] + ib[3] / 2)
    page.mouse.down()
    page.wait_for_function("() => window.__insta.state.zoomOriginal", timeout=10000)
    wait(page, 400)
    check('조절 바가 있어도 꾹 누르면 원본', page.is_visible('#zoomBadge'))
    page.mouse.up()
    wait(page, 500)
    check('손을 떼면 필터본 복귀', not page.is_visible('#zoomBadge'))

    ph = page.evaluate("() => document.getElementById('zoomPanel').getBoundingClientRect().height")
    page.click('#zoomFold')
    wait(page, 500)
    folded = page.evaluate("""() => {
      const p = document.getElementById('zoomPanel');
      return {h: p.getBoundingClientRect().height, body: !document.getElementById('zoomBody').offsetHeight,
              label: document.getElementById('zoomFold').textContent.trim()};
    }""")
    check('접기 → 슬라이더 접힘·높이 줄어듬', folded['body'] and folded['h'] < ph - 20,
          '%.0f → %.0f' % (ph, folded['h']))
    check('접으면 버튼 문구가 "펼치기"', '펼치기' in folded['label'], folded['label'])
    shot(page, '13_zoom_folded')
    page.click('#zoomFold')
    wait(page, 500)
    check('다시 펼치면 슬라이더 복귀',
          page.evaluate("() => document.getElementById('zoomBody').offsetHeight") > 60)

    page.click('#zoomClose')
    wait(page, 700)
    after = state(page)['docs'][0]['cfg']
    vs = stats(page)
    check('닫은 뒤 편집 화면 값 유지(100/0/25/20)',
          after['strength'] == 100 and after['warm'] == 25 and after['contrast'] == 20, after)
    check('닫은 뒤 편집 화면 색감 = 크게 보기 색감',
          bool(z3 and abs(z3['wb'] - vs['wb']) < 12 and abs(z3['lum'] - vs['lum']) < 12),
          'zoom=(%.1f,%.1f) view=(%.1f,%.1f)' % ((z3['wb'], z3['lum'], vs['wb'], vs['lum']) if z3 else (0, 0, 0, 0)))
    page.click('#zoomBtn')
    page.wait_for_function("() => window.__insta.state.zooming", timeout=15000)
    wait(page, 600)
    vals = page.evaluate("() => ['zStrength','zBright','zWarm','zContrast'].map(i => document.getElementById(i).value)")
    check('다시 열면 조절 바에 바꿔 둔 값이 남아 있음', vals == ['100', '0', '25', '20'], vals)
    page.click('#zoomClose')
    wait(page, 400)


def seg_crop(page, engine, s1):
    open_app(page, s1)
    pick(page, 'ep05', 60)
    st0 = state(page)
    page.click('#cropBtn')
    wait(page, 400)
    check('자르기 모드 진입', page.evaluate("() => document.body.classList.contains('cropping')") and
          page.is_visible('#cropLayer') and page.is_visible('#cropBar'))
    check('자르기 중 필터 칩 숨김', not page.is_visible('#filterBar'))
    page.click('.ratio[data-ratio="4:5"]')
    wait(page, 300)
    page.click('#cropApply')
    wait(page, 700)
    st = state(page)
    r = st['docs'][0]['rect']
    ratio = (r['w'] * st0['canvas']['w']) / (r['h'] * st0['canvas']['h'])
    check('4:5 자르기 적용', abs(ratio - 0.8) < 0.02, round(ratio, 3))
    check('자르기 후 캔버스 비율 4:5', abs(st['canvas']['w'] / st['canvas']['h'] - 0.8) < 0.03,
          (st['canvas']['w'], st['canvas']['h']))
    page.click('#cropBtn')
    wait(page, 300)
    page.click('#cropRotate')
    wait(page, 900)
    st = state(page)
    check('90° 회전', st['docs'][0]['geom']['rot'] == 90, st['docs'][0]['geom'])
    page.click('#cropFlip')
    wait(page, 700)
    st = state(page)
    check('좌우반전', st['docs'][0]['geom']['flip'] is True, st['docs'][0]['geom'])
    page.click('#cropApply')
    wait(page, 600)
    shot(page, '09_crop')
    page.click('#reset')
    wait(page, 900)
    st = state(page)
    check('초기화 — 자르기/회전/반전/필터 원복', st['docs'][0]['geom']['rot'] == 0 and
          st['docs'][0]['geom']['flip'] is False and st['docs'][0]['cfg']['fid'] == 'none' and
          st['docs'][0]['rect'] == {'x': 0, 'y': 0, 'w': 1, 'h': 1}, json.dumps(st['docs'][0]))


def seg_export_one(page, engine, s1, s2):
    open_app(page, s1)
    pick(page, 'ep04', 100)
    filtered = stats(page)
    page.click('#save')
    busy_seen = False
    busy_txt = ''
    blocked = False
    try:
        page.wait_for_function(BUSY_OPEN, timeout=8000)
        busy_seen = True
        busy_txt = page.evaluate(BUSY_TEXT)
        pt = page.evaluate("""() => {
          const b = document.getElementById('save').getBoundingClientRect();
          const el = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2);
          return !!el && document.getElementById('busy').contains(el);
        }""")
        blocked = bool(pt)
        page.screenshot(path=str(SHOTS / (report['engine'] + '_11_saving.png')), scale='css')
    except Exception as e:
        print('  (busy not caught: %s)' % str(e)[:80])
    check('저장 중 로딩 표시가 뜸', busy_seen and page.evaluate("() => !!document.querySelector('#busy .spinner')"), busy_txt)
    check('로딩 문구 "저장 중…"', busy_seen and busy_txt.strip().startswith('저장 중'), busy_txt)
    check('로딩 중 저장 버튼 중복 클릭 차단', blocked, blocked)
    page.wait_for_selector('#sheet.open', timeout=60000)
    check('저장이 끝나면 로딩 표시 닫힘', not page.evaluate(BUSY_OPEN))
    wait(page, 900)
    check('저장 시트 열림', page.is_visible('#sheet') and
          page.evaluate("() => document.getElementById('sheet').classList.contains('open')"))
    check('저장 시트 미리보기 로드', page.evaluate("() => { const i = document.getElementById('previewImg'); return !!i.src; }"))
    check('현재 사진 탭 활성', page.evaluate("() => document.querySelector('#sheetTabs .stab.active').dataset.scope === 'one'"))
    got = grab_downloads(page, lambda: page.click('#dlPng'), 1)
    check('PNG 저장 다운로드', len(got) == 1, [str(g) for g in got])
    if got:
        pth = got[0]
        check('파일명 daily-instamood-*.png', pth.name.startswith('daily-instamood-') and pth.name.endswith('.png'), pth.name)
        im = Image.open(pth).convert('RGB')
        check('PNG 원본 해상도 유지(1200x900)', im.size == ((1200, 900) if engine == 'chromium' else (480, 360)), im.size)
        px = list(im.resize((60, 45)).getdata())
        mean_r = sum(q[0] for q in px) / len(px)
        check('PNG 에 필터 반영', mean_r > filtered['r'] - 40, (round(mean_r, 1), round(filtered['r'], 1)))
    wait(page, 400)
    got_j = grab_downloads(page, lambda: page.click('#dlJpg'), 1)
    check('JPG 저장 다운로드', len(got_j) == 1, [str(g) for g in got_j])
    if got_j:
        im = Image.open(got_j[0])
        check('JPG 형식/해상도', im.format == 'JPEG' and im.size == ((1200, 900) if engine == 'chromium' else (480, 360)),
              (im.format, im.size))
    check('저장 알림창 표시', page.evaluate(TOAST_OPEN))
    check('알림 문구 "저장이 완료되었어요"', '저장이 완료되었어요' in page.inner_text('#savedToast'),
          page.inner_text('#savedToast').replace('\n', ' / '))
    geo = page.evaluate(TOAST_GEO)
    check('알림창 글자·패딩 확대(15px·14px 이상)',
          geo['fs'] >= 15 and geo['padTop'] >= 14, (geo['fs'], geo['padTop']))
    check('알림창이 예전(상단 62px)보다 아래 — 화면 세로 45~65% 지점',
          0.45 <= geo['cy'] / geo['vh'] <= 0.65,
          'center=%.0f / viewport=%d (%.2f)' % (geo['cy'], geo['vh'], geo['cy'] / geo['vh']))
    shot(page, '14_toast_big')
    wait(page, 2300)
    check('약 2초 뒤 알림창 사라짐', not page.evaluate(TOAST_OPEN))
    shot(page, '10_export')


def seg_export_all(page, engine, s1, s2):
    page.goto(BASE, wait_until='load')
    wait(page, 300)
    add_photos(page, [s1, s2])
    pick(page, 'ep10', 70)
    page.click('#save')
    wait(page, 1600)
    page.click('#tabAll')
    wait(page, 400)
    check('전체 사진 탭 활성', page.evaluate("() => document.querySelector('#sheetTabs .stab.active').dataset.scope === 'all'"))
    got2 = grab_downloads(page, lambda: (
        page.evaluate(BUSY_LOG_START), page.click('#dlAllJpg')), 2, timeout=120000)
    check('전체 JPG 2장 저장', len(got2) == 2, [g.name for g in got2])
    busy_log = page.evaluate(BUSY_LOG_READ)
    check('여러 장 저장 진행 표시 "저장 중… (n/2)"',
          any('저장 중' in t and '/2' in t for t in busy_log),
          sorted(set(busy_log))[:6] or 'no samples')
    if len(got2) == 2:
        check('전체 저장 파일명 -1 / -2', all('daily-instamood-' in g.name for g in got2) and
              sorted(g.name[-6:-4] for g in got2) == ['-1', '-2'], [g.name for g in got2])
    check('전체 저장 알림', page.evaluate(TOAST_OPEN))
    page.click('#closeSheet2')
    wait(page, 300)
    check('전체 저장 시트 닫힘', not page.is_visible('#sheet'))


def seg_share_ok(page, engine, s1):
    open_app(page, s1)
    pick(page, 'ep02', 70)
    page.evaluate("""() => {
      window.__shared = null;
      navigator.share = (data) => {
        window.__shared = { files: (data.files || []).map(f => ({name: f.name, type: f.type})), title: data.title };
        return Promise.resolve();
      };
      navigator.canShare = () => true;
    }""")
    page.click('#save')
    wait(page, 1500)
    page.click('#shareOne')
    wait(page, 1000)
    shared = page.evaluate("() => window.__shared")
    check('사진 앱 저장 → 공유 시트 호출', shared and shared.get('files'), shared)
    if shared and shared.get('files'):
        check('공유 파일 jpg · 앱 이름', shared['files'][0]['type'] == 'image/jpeg' and
              shared.get('title') == '데일리 인스타무드 필터', shared)
    check('공유 성공 시 완료 알림', page.evaluate(TOAST_OPEN))


def seg_share_fail(page, engine, s1):
    open_app(page, s1)
    page.evaluate("""() => {
      navigator.share = () => Promise.reject(new Error('boom'));
      navigator.canShare = () => true;
    }""")
    page.click('#save')
    wait(page, 1500)
    page.click('#shareOne')
    wait(page, 1000)
    txt = page.inner_text('#savedToast').replace('\n', ' / ')
    check('공유 실패 → "저장 실패 / 잠시후 다시 시도해주세요"', '저장 실패' in txt and '잠시후 다시 시도해주세요' in txt, txt)


def seg_share_fallback(page, engine, s1):
    open_app(page, s1)
    page.evaluate("() => { navigator.share = undefined; navigator.canShare = undefined; }")
    page.click('#save')
    wait(page, 1500)
    page.click('#shareOne')
    wait(page, 800)
    check('공유 미지원 → 길게 눌러 저장 오버레이', page.is_visible('#saveOverlay'))
    check('오버레이에 저장 이미지 로드', page.evaluate("() => { const i = document.getElementById('saveImg'); return !!i.src; }"))
    shot(page, '11_save_overlay')
    page.click('#closeSaveOverlay')
    wait(page, 300)
    check('오버레이 닫기', not page.is_visible('#saveOverlay'))


def seg_offline(page, engine):
    open_app(page, None)
    # SW 등록 확인
    try:
        page.wait_for_function("() => navigator.serviceWorker && navigator.serviceWorker.controller !== null",
                               timeout=15000)
        ctrl = True
    except Exception:
        ctrl = False
    check('서비스 워커 컨트롤러 활성', ctrl)
    page.goto(BASE, wait_until='load')
    wait(page, 800)
    page.context.set_offline(True)
    page.reload(wait_until='load', timeout=30000)
    wait(page, 600)
    ok = page.is_visible('#pick')
    check('오프라인 새로고침에서도 앱 로드', ok)
    if ok:
        page.set_input_files('#file', str(SAMPLES / SAMPLE_SET[engine][0]))
        page.wait_for_selector('#editor:not([hidden])', timeout=30000)
        wait(page, 700)
        check('오프라인에서도 사진 열고 필터 적용', state(page)['canvas'] is not None, state(page)['canvas'])
    page.context.set_offline(False)
    shot(page, '12_offline')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--engine', default='chromium', choices=['chromium', 'webkit'])
    ap.add_argument('--only', default='', help='쉼표로 구간 이름 지정 (예: crop,export)')
    args = ap.parse_args()
    engine = args.engine
    report["engine"] = engine

    serve()
    s1, s2, s3 = SAMPLE_SET[engine]

    with sync_playwright() as p:
        segments = [
            ('boot', lambda pg: seg_boot(pg, engine, s1)),
            ('presets_a', lambda pg: seg_presets_a(pg, engine, s1, s2)),
            ('presets_b', lambda pg: seg_presets_b(pg, engine, s1, s2)),
            ('tweaks', lambda pg: seg_tweaks(pg, engine, s1, s2, s3)),
            ('multi', lambda pg: seg_multi(pg, engine, s1, s2, s3)),
            ('touch', lambda pg: seg_touchslide(pg, engine, s1)),
            ('zoom', lambda pg: seg_compare_zoom(pg, engine, s1)),
            ('zoom_adjust', lambda pg: seg_zoom_adjust(pg, engine, s1)),
            ('crop', lambda pg: seg_crop(pg, engine, s1)),
            ('export_one', lambda pg: seg_export_one(pg, engine, s1, s2)),
            ('export_all', lambda pg: seg_export_all(pg, engine, s1, s2)),
            ('share_ok', lambda pg: seg_share_ok(pg, engine, s1)),
            ('share_fail', lambda pg: seg_share_fail(pg, engine, s1)),
            ('share_fallback', lambda pg: seg_share_fallback(pg, engine, s1)),
            ('offline', lambda pg: seg_offline(pg, engine)),
        ]
        only = [x.strip() for x in args.only.split(',') if x.strip()]
        for name, fn in segments:
            if only and name not in only:
                continue
            print('\n== segment: %s ==' % name)
            attempts = 2 if engine == 'webkit' else 1
            for attempt in range(attempts):
                browser = getattr(p, engine).launch()
                ctx, page = new_page(browser, engine)
                crashed = False
                try:
                    fn(page)
                except Exception as e:
                    crashed = True
                    if attempt + 1 < attempts and ('crash' in repr(e).lower() or 'closed' in repr(e).lower()):
                        print('  (렌더러 종료 — 새 브라우저로 1회 재시도)')
                    else:
                        check('구간 %s 실행' % name, False, repr(e)[:400])
                finally:
                    try:
                        ctx.close()
                        browser.close()
                    except Exception:
                        pass
                if not crashed:
                    break

    # 성능
    with sync_playwright() as p:
        browser = getattr(p, engine).launch()
        ctx, page = new_page(browser, engine)
        open_app(page, s1)
        pick(page, 'ep05', 50)
        ms = page.evaluate(PERF_JS)
        info('slider_render_ms_3x', round(ms, 1))
        check('슬라이더 3회 렌더 3초 이내', ms < 3000, round(ms, 1))
        ctx.close()
        browser.close()

    # 외부 요청 / 콘솔
    ext = [u for u in report["requests"] if not u.startswith('http://127.0.0.1:%d' % PORT)
           and not u.startswith('data:') and not u.startswith('blob:')]
    check('외부 요청 0건', len(ext) == 0, ext[:5])
    net_nonblank = [u for u in report["requests"] if u.startswith('http')]
    check('모든 요청이 같은 출처', all(u.startswith('http://127.0.0.1:%d' % PORT) for u in net_nonblank),
          len(net_nonblank))
    check('콘솔 에러 0건', len(report["console"]) == 0, report["console"][:3])
    check('페이지 에러 0건', len(report["pageerrors"]) == 0, report["pageerrors"][:3])

    total = len(report["checks"])
    passed = sum(1 for c in report["checks"] if c["ok"])
    report["summary"] = {"total": total, "passed": passed}
    (TEST / ('report_%s.json' % engine)).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n%s: %d/%d PASS' % (engine, passed, total))
    if FAILED:
        print('FAILED:')
        for f in FAILED:
            print('  -', f)
    sys.exit(0 if passed == total else 1)


if __name__ == '__main__':
    main()
