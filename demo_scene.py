#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cảnh giao thông giả lập — hỗ trợ cả ảnh tĩnh (generate) lẫn STREAM liên tục (LiveScene).
Khi có nguồn camera thật: thay fetcher/stream bằng ảnh URL từ iHanoi/Sở GTVT."""
import random
from PIL import Image, ImageDraw

W, H = 640, 360
ROI = [0, 120, W, 240]
MAU_XE = [(200, 40, 40), (40, 120, 220), (240, 240, 240), (60, 180, 90)]


def _nen(d: ImageDraw):
    d.rectangle([0, 120, W, 240], fill=(70, 70, 72))          # mặt đường
    d.rectangle([0, 176, W, 184], fill=(255, 235, 90))        # vạch vàng giữa
    for x in range(0, W, 60):
        d.rectangle([x, 150, x + 28, 154], fill=(235, 235, 235))
        d.rectangle([x, 206, x + 28, 210], fill=(235, 235, 235))
    d.rectangle([0, 0, W, 40], fill=(130, 155, 180))          # trời
    for i in range(6):
        d.rectangle([i * 110, 60, i * 110 + 80, 118], fill=(110, 95, 80))
        d.rectangle([i * 110, 250, i * 110 + 80, 330], fill=(95, 80, 110))


def _ve_xe(d: ImageDraw, x, lane, mau, dai=34):
    y = 124 + lane * 58
    d.rounded_rectangle([x, y, x + dai, y + 22], 5, fill=mau)
    d.rectangle([x + 4, y + 22, x + 10, y + 26], fill=(20, 20, 20))
    d.rectangle([x + dai - 10, y + 22, x + dai - 4, y + 26], fill=(20, 20, 20))


def generate(kind: str, seed: int) -> Image.Image:
    """Ảnh tĩnh cho bộ phân tích 2 khung hình.
    Frame 2 (seed chẵn) = xe của frame 1 ĐÃ DI CHUYỂN (jam: nhích nhẹ, free: chạy xa)."""
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    _nen(d)
    n = 26 if kind == "jam" else 7
    shift = 2 if kind == "jam" else 90
    base = random.Random(1)                       # vị trí gốc giống nhau ở cả 2 frame
    rnd = random.Random(seed)
    for _ in range(n):
        lane = base.randint(0, 1)
        x = base.randint(0, W - 40)
        if seed % 2 == 0:                         # frame 2: xe đã di chuyển
            x = (x + rnd.randint(-shift, shift)) % (W - 20)
        _ve_xe(d, x, lane, rnd.choice(MAU_XE))
    return img


class LiveScene:
    """Cảnh CHUYỂN ĐỘNG liên tục — dùng cho stream thời gian thực.
    jam: nhiều xe bò từng chút · free: ít xe chạy nhanh."""

    def __init__(self, kind: str, seed: int = 1):
        self.kind = kind
        rnd = random.Random(seed)
        n = 26 if kind == "jam" else 7
        speed = (1 if kind == "jam" else 6) * rnd.choice([-1, 1])
        self.xe = [{"x": rnd.randint(0, W - 40), "lane": rnd.randint(0, 1),
                    "mau": rnd.choice(MAU_XE),
                    "v": speed * rnd.randint(1, 2)} for _ in range(n)]

    def next_frame(self) -> Image.Image:
        img = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(img)
        _nen(d)
        for x in self.xe:
            x["x"] = (x["x"] + x["v"]) % (W - 10)
            _ve_xe(d, x["x"], x["lane"], x["mau"])
        return img
