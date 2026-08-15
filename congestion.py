#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Phân tích mức ùn tắc từ 2 khung hình camera bằng OpenCV (chạy thật, không cần train).

- density : trong vùng ROI (mặt đường), đếm pixel lệch màu so với màu nền đường
            → nhiều xe = density cao
- motion  : tỉ lệ pixel THAY ĐỔI giữa 2 khung hình → xe đang di chuyển
- score   = density*0.6 + motion*0.4  (0..100)
Camera thật cần khai báo ROI [x1,y1,x2,y2] trong cameras.json (vùng mặt đường).
"""
import cv2
import numpy as np

THRESHOLD_FREE, THRESHOLD_JAM = 25.0, 50.0
DEFAULT_ROI = [0, 0, 640, 360]


def _density(frame: np.ndarray, roi: list) -> float:
    x1, y1, x2, y2 = roi
    roi_img = frame[y1:y2, x1:x2]
    if roi_img.size == 0:
        return 0.0
    h, w, _ = roi_img.shape
    # màu nền đường = màu TRUNG VỊ của ROI (đa số là mặt đường)
    med = np.median(roi_img.reshape(-1, 3), axis=0)
    r, g, b = roi_img[:, :, 0].astype(int), roi_img[:, :, 1].astype(int), roi_img[:, :, 2].astype(int)
    dist = abs(r - med[0]) + abs(g - med[1]) + abs(b - med[2])
    # loại vạch kẻ đường: trắng sáng (R,G,B > 190) và vàng (R>170,G>140,B<130)
    white = (r > 190) & (g > 190) & (b > 190)
    yellow = (r > 170) & (g > 140) & (b < 130)
    vehicles = ((dist > 120) & ~white & ~yellow).sum()
    return min(100.0, vehicles / (h * w) * 100 * 4.0)


def _motion(f1: np.ndarray, f2: np.ndarray, roi: list) -> float:
    x1, y1, x2, y2 = roi
    g1 = cv2.cvtColor(f1[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY)
    g2 = cv2.cvtColor(f2[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY)
    g1 = cv2.GaussianBlur(g1, (5, 5), 0)
    g2 = cv2.GaussianBlur(g2, (5, 5), 0)
    d = cv2.absdiff(g1, g2)
    _, th = cv2.threshold(d, 25, 255, cv2.THRESH_BINARY)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    changed = cv2.countNonZero(th) if th.ndim == 2 else 0
    return min(100.0, changed / th.size * 100 * 2)


def analyze(f1: np.ndarray, f2: np.ndarray, roi: list = None) -> dict:
    roi = roi or DEFAULT_ROI
    density = _density(f1, roi)
    motion = _motion(f1, f2, roi)
    score = density * 0.6 + motion * 0.4
    if score < THRESHOLD_FREE:
        level, label = "free", "Thoáng"
    elif score < THRESHOLD_JAM:
        level, label = "normal", "Bình thường"
    else:
        level, label = "jam", "ÙN TẮC"
    return {"level": level, "label": label, "score": round(float(score), 1),
            "density": round(float(density), 1), "motion": round(float(motion), 1)}
