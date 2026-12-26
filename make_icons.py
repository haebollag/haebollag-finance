#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""해볼락 재무(finance.haebollag.com) PWA 아이콘 7종을 Pillow로 직접 렌더링 (외부 API 없음).

앱 헤더 로고(인라인 SVG: 세이지 사각형 + 크림 막대 3개 + 금화 동전)와 같은 그림을
1024 그리드에서 4배 슈퍼샘플링해 그린다.

출력:
  icon-192.png           192×192  라운드(RGBA, 반지름 25%) PWA 'any'
  icon-512.png           512×512  라운드(RGBA) PWA 'any'
  icon-maskable-512.png  512×512  세이지 풀블리드 + 내용 80% (사방 세이프 존)
  apple-touch-icon.png   180×180  불투명 풀블리드(RGB)
  favicon-32.png         32×32    라운드
  favicon-16.png         16×16    라운드
  favicon.ico            16/32/48 멀티사이즈 ICO
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))

SAGE = (79, 116, 89)        # #4f7459
SAGE_DK = (63, 94, 72)      # 살짝 진한 세이지(하단 띠)
CREAM = (246, 239, 226)     # #f6efe2 — 막대
GOLD = (240, 197, 106)      # #f0c56a — 동전
GOLD_EDGE = (138, 90, 28)   # #8a5a1c — 동전 테두리


def _rounded(d, box, r, fill):
    d.rounded_rectangle(box, radius=r, fill=fill)


def render(size, maskable=False, opaque=False):
    """size×size RGBA(또는 RGB) 아이콘."""
    S = 4096  # 4× 슈퍼샘플링 후 LANCZOS 축소
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 배경 — 라운드(기본) / 풀블리드(maskable·apple)
    if maskable or opaque:
        d.rectangle([0, 0, S - 1, S - 1], fill=SAGE)
    else:
        _rounded(d, [0, 0, S - 1, S - 1], int(S * 0.25), SAGE)

    # maskable 은 안전 영역(가운데 80%)에 내용을 줄여 배치
    k = 0.80 if maskable else 1.0

    def X(v):  # 48 그리드 좌표 → 픽셀
        return int((24 + (v - 24) * k) * S / 48)

    def R(x0, y0, x1, y1, r, fill):
        _rounded(d, [X(x0), X(y0), X(x1), X(y1)], int(r * S / 48 * k), fill)

    # 막대 3개 (세로 막대그래프)
    R(8, 28, 15, 39, 2, CREAM)
    R(19, 20, 26, 39, 2, CREAM)
    R(30, 13, 37, 39, 2, CREAM)

    # 금화 동전 (오른쪽 위)
    cx, cy, r = X(35), X(12.5), 6.8 * S / 48 * k
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GOLD, outline=GOLD_EDGE, width=max(2, int(1.9 * S / 48 * k)))

    # 동전 가운데 ₩ 표시(밝은 점 1개)
    r2 = r * 0.30
    d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], fill=CREAM)

    return img.resize((size, size), Image.LANCZOS)


def main():
    out = ROOT
    render(192).save(os.path.join(out, "icon-192.png"))
    render(512).save(os.path.join(out, "icon-512.png"))
    render(512, maskable=True).save(os.path.join(out, "icon-maskable-512.png"))
    render(180, opaque=True).convert("RGB").save(os.path.join(out, "apple-touch-icon.png"))
    f32 = render(32)
    f16 = render(16)
    f48 = render(48)
    f32.save(os.path.join(out, "favicon-32.png"))
    f16.save(os.path.join(out, "favicon-16.png"))
    f48.save(
        os.path.join(out, "favicon.ico"),
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48)],
    )
    print("finance icons done")


if __name__ == "__main__":
    main()
