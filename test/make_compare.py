#!/usr/bin/env python3
"""10종 프리셋 Before/After 비교 이미지 생성 (한글 폰트 포함, 외부 전송 없음)."""
import pathlib

from PIL import Image, ImageDraw, ImageFont

PREV = pathlib.Path('/workspace/downloads/daily-instamood-filter/test/preview')
FONT = '/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf'
FONT_B = '/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf'

PRESETS = [
    ('ep01', 'EP 01', '꾸안꾸의 정석', '톤 다운 · 차분한 고급'),
    ('ep02', 'EP 02', '햇살 아래 고양이', '아침 햇살 · 화사한 자연광'),
    ('ep03', 'EP 03', '품절대란 톤업크림', '노란기 제거 · 맑고 투명'),
    ('ep04', 'EP 04', '웨이팅 맛집', '음식 색감 · 먹음직하게'),
    ('ep05', 'EP 05', '소프트 렌더리', '하얀 건 더 하얗게 · 색은 선명하게'),
    ('ep06', 'EP 06', '심폐소생술', '비비드 · 생동감 리셋'),
    ('ep07', 'EP 07', '선사인 가든', '봄여름 · 청량한 그린'),
    ('ep08', 'EP 08', '비치리조트', '바다·하늘 · 이국적 블루'),
    ('ep09', 'EP 09', 'Party in The USA', '생기 비비드 · 균형 잡힌 대비'),
    ('ep10', 'EP 10', 'PM 17:30', '노을 골든 · 빈티지 매트'),
]


def f(size, bold=False):
    try:
        return ImageFont.truetype(FONT_B if bold else FONT, size)
    except Exception:
        return ImageFont.truetype(FONT, size)


def pairs_sheet(scene, title, out, cols=2, cell_w=380, cell_h=300):
    tw = cell_w * 2 + 14          # before | after
    th = cell_h
    rows = (len(PRESETS) + cols - 1) // cols
    pad = 26
    label_h = 54
    W = pad * 2 + cols * (tw + pad)
    H = pad * 2 + 64 + rows * (th + label_h + 16)
    sh = Image.new('RGB', (W, H), '#f3f4f2')
    d = ImageDraw.Draw(sh)
    d.text((pad, 22), title, fill='#1b1d20', font=f(24, True))
    d.text((pad, 52), 'BEFORE / AFTER — strength 100%', fill='#3f6480', font=f(13))
    for i, (fid, ep, name, sub) in enumerate(PRESETS):
        cx = pad + (i % cols) * (tw + pad)
        cy = pad + 64 + (i // cols) * (th + label_h + 16)
        d.rounded_rectangle((cx - 6, cy - 6, cx + tw + 6, cy + th + label_h), radius=14, fill='#ffffff',
                            outline='#e2e4e2')
        before = Image.open(PREV / ('canvas_%s_none.jpg' % scene)).convert('RGB')
        after = Image.open(PREV / ('canvas_%s_%s.jpg' % (scene, fid))).convert('RGB')
        for j, im in enumerate((before, after)):
            im = im.copy()
            im.thumbnail((cell_w, cell_h))
            x = cx + j * (cell_w + 14) + 4
            y = cy + 4
            sh.paste(im, (x, y))
            tag = 'BEFORE' if j == 0 else 'AFTER'
            d.rounded_rectangle((x + 8, y + 8, x + 8 + 62, y + 28), radius=9,
                                fill='#ffffff' if j == 0 else '#1b1d20')
            d.text((x + 16, y + 11), tag, fill='#6b7480' if j == 0 else '#ffffff', font=f(11, True))
        d.text((cx + 2, cy + th + 8), ep, fill='#3f6480', font=f(12, True))
        d.text((cx + 46, cy + th + 4), name, fill='#1b1d20', font=f(17, True))
        d.text((cx + 2, cy + th + 30), sub, fill='#8a9099', font=f(12))
    sh.save(out, quality=92)
    print(out, sh.size)


def grid_sheet(scenes, out, cell_w=230):
    cols = len(PRESETS) + 1
    W = 20 + cols * (cell_w + 8)
    rows = len(scenes)
    H = 20 + 66 + rows * (int(cell_w * 0.75) + 46)
    sh = Image.new('RGB', (W, H), '#f3f4f2')
    d = ImageDraw.Draw(sh)
    d.text((20, 18), '데일리 인스타무드 필터 — 10종 한눈 비교', fill='#1b1d20', font=f(24, True))
    d.text((20, 50), '원본 → EP01~EP10 · strength 100% · on-device', fill='#3f6480', font=f(12))
    heads = [('원본', 'none')] + [(ep, fid) for fid, ep, _n, _s in PRESETS]
    for i, (lab, _fid) in enumerate(heads):
        d.text((20 + i * (cell_w + 8) + 4, 88), lab, fill='#6b7480' if i == 0 else '#1b1d20', font=f(12, True))
    for r, (scene, sname) in enumerate(scenes):
        y = 66 + 40 + r * (int(cell_w * 0.75) + 46)
        d.text((20, y - 16), sname, fill='#8a9099', font=f(12))
        for c, (lab, fid) in enumerate(heads):
            im = Image.open(PREV / ('canvas_%s_%s.jpg' % (scene, fid))).convert('RGB')
            im.thumbnail((cell_w, int(cell_w * 0.75)))
            sh.paste(im, (20 + c * (cell_w + 8), y))
    sh.save(out, quality=91)
    print(out, sh.size)


def hero(scene, fid, out, title):
    before = Image.open(PREV / ('canvas_%s_none.jpg' % scene)).convert('RGB')
    after = Image.open(PREV / ('canvas_%s_%s.jpg' % (scene, fid))).convert('RGB')
    cw = 760
    before.thumbnail((cw, 900))
    after.thumbnail((cw, 900))
    W = before.width + after.width + 48
    H = max(before.height, after.height) + 96
    sh = Image.new('RGB', (W, H), '#f3f4f2')
    d = ImageDraw.Draw(sh)
    d.text((24, 20), title, fill='#1b1d20', font=f(22, True))
    d.text((24, 50), 'BEFORE', fill='#8a9099', font=f(12, True))
    d.text((before.width + 40, 50), 'AFTER', fill='#3f6480', font=f(12, True))
    sh.paste(before, (24, 76))
    sh.paste(after, (before.width + 40, 76))
    sh.save(out, quality=93)
    print(out, sh.size)


if __name__ == '__main__':
    pairs_sheet('portrait', '데일리 인스타무드 — 인물 Before/After', PREV / 'compare_portrait_pairs.jpg')
    pairs_sheet('indoor', '데일리 인스타무드 — 실내(텅스텐) Before/After', PREV / 'compare_indoor_pairs.jpg')
    grid_sheet([('portrait', '인물 · 야외 자연광'), ('indoor', '실내 · 텅스텐 조명'),
                ('outdoor', '야외 · 붉은 옷'), ('ref_dog', '반려견 · 잔디'), ('ref_beach', '야외 · 그린/화이트')],
               PREV / 'compare_all_10_grid.jpg')
    hero('indoor', 'ep03', PREV / 'hero_indoor_ep03.jpg', 'EP 03 품절대란 톤업크림 — 실내 노란기 제거')
