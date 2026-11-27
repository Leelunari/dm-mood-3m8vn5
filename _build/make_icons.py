#!/usr/bin/env python3
"""데일리 인스타무드 필터 앱 아이콘 (192 / 512 PNG + SVG). 외부 리소스 없이 PIL 로만 그린다."""
import pathlib

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parent.parent


def make(size):
    S = size * 4  # 슈퍼샘플링
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 배경: 딥 차콜 라운드 스퀘어
    d.rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.23), fill=(24, 26, 29, 255))

    # 스카이 그라디언트 판(사진 프레임 느낌)
    top = (228, 238, 245)
    bot = (143, 173, 195)
    grad = Image.new('RGB', (1, S), (0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / max(1, S - 1)
        gd.point((0, y), fill=(
            int(top[0] + (bot[0] - top[0]) * t),
            int(top[1] + (bot[1] - top[1]) * t),
            int(top[2] + (bot[2] - top[2]) * t),
        ))
    grad = grad.resize((S, S))

    mask = Image.new('L', (S, S), 0)
    md = ImageDraw.Draw(mask)
    m = S * 0.155
    md.rounded_rectangle((m, m, S - m, S - m), radius=int(S * 0.13), fill=255)
    img.paste(grad, (0, 0), mask)

    # 해(아침 햇살) — 프레임 안 우상단
    sun = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sun)
    sx, sy, sr = S * 0.645, S * 0.395, S * 0.098
    sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 253, 246, 255))
    sun = sun.filter(ImageFilter.GaussianBlur(S * 0.006))
    img.alpha_composite(sun)

    # 지평선(바다) — 아래쪽 밴드
    sea = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    sead = ImageDraw.Draw(sea)
    ytop = S * 0.66
    sead.rectangle((m, ytop, S - m, S - m), fill=(30, 34, 39, 46))
    img.alpha_composite(sea)

    # 얇은 화이트 라인 (프레임 아웃라인)
    line = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    ld = ImageDraw.Draw(line)
    ld.rounded_rectangle((m, m, S - m, S - m), radius=int(S * 0.13),
                         outline=(255, 255, 255, 190), width=max(2, int(S * 0.012)))
    img.alpha_composite(line)

    return img.resize((size, size), Image.LANCZOS)


for px in (192, 512):
    make(px).save(ROOT / ('icon-%d.png' % px))

svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192" width="192" height="192">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#e4eef5"/>
      <stop offset="1" stop-color="#8fadc3"/>
    </linearGradient>
  </defs>
  <rect width="192" height="192" rx="44" fill="#181a1d"/>
  <rect x="30" y="30" width="132" height="132" rx="25" fill="url(#sky)"/>
  <rect x="30" y="127" width="132" height="35" rx="0" fill="#1e2227" opacity="0.45"/>
  <circle cx="124" cy="76" r="19" fill="#fffdf6"/>
  <rect x="30" y="30" width="132" height="132" rx="25" fill="none" stroke="#ffffff" stroke-opacity="0.75" stroke-width="2.5"/>
</svg>
'''
(ROOT / 'icon.svg').write_text(svg, encoding='utf-8')
print('icons written')
