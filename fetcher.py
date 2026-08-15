#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lấy ảnh chụp từ camera. Hỗ trợ 2 nguồn:
  - 'demo:free' / 'demo:jam' : ảnh giả lập (test pipeline)
  - 'url'                    : ảnh thật từ URL (iHanoi/Sở GTVT khi có)
Camera thật thường là ảnh tĩnh làm mới mỗi vài giây → chụp 2 frame cách nhau delay_s."""
import time
import numpy as np
import requests

import demo_scene


def get_snapshot(camera: dict, seed: int = 1) -> np.ndarray:
    src = camera.get("source", "")
    if src.startswith("demo:"):
        return np.array(demo_scene.generate(src.split(":", 1)[1], seed))
    if src.startswith("url"):
        url = camera["url"]
        r = requests.get(url, timeout=10)
        from PIL import Image
        import io
        return np.array(Image.open(io.BytesIO(r.content)).convert("RGB"))
    raise ValueError(f"source không hợp lệ: {src}")


def get_two_frames(camera: dict) -> tuple[np.ndarray, np.ndarray]:
    """2 khung hình cách nhau delay_s để đo ĐỘ DI CHUYỂN của xe."""
    f1 = get_snapshot(camera, seed=1)
    time.sleep(camera.get("delay_s", 3))
    f2 = get_snapshot(camera, seed=2)
    return f1, f2
