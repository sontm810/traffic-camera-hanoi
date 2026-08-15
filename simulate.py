#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mô phỏng một chiếc xe đang di chuyển: lần lượt đi qua các điểm GPS
gần camera Hà Nội và gọi /api/check như app điện thoại sẽ làm.
(Trên điện thoại thật: Termux 'termux-location' hoặc app Android gửi GPS tới đây.)

Chạy:  cd ~/traffic-hanoi && ~/ai-project/.venv/bin/python simulate.py
"""
import json
import time
import urllib.request

URL = "http://127.0.0.1:8090/api/check"

# Lộ trình mô phỏng: Ngã Tư Sở → Láng Hạ → Cầu Giấy (đi qua 3 vùng camera)
ROUTE = [
    ("Khởi hành - gần Ngã Tư Sở", 21.0045, 105.8180),
    ("Đang tới Ngã Tư Sở",        21.0038, 105.8168),
    ("Đang trên Láng Hạ",         21.0150, 105.8160),
    ("Gần ngã ba Láng Hạ - Thái Hà", 21.0189, 105.8164),
    ("Đang tới Cầu Giấy",         21.0300, 105.8060),
    ("Gần Cầu Giấy (Xuân Thủy)",  21.0354, 105.8012),
]


def call(lat, lng):
    req = urllib.request.Request(
        URL, data=json.dumps({"lat": lat, "lng": lng}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


if __name__ == "__main__":
    print("🚗 Mô phỏng xe di chuyển qua Hà Nội...\n")
    for name, lat, lng in ROUTE:
        print(f"📍 {name} ({lat:.4f}, {lng:.4f})")
        try:
            res = call(lat, lng)
            if res["alert"]:
                print(f"   🚨 CẢNH BÁO: {res['camera']} — {res['analysis']['label']} (score {res['analysis']['score']})")
                print(f"   📨 Tin nhắn đã gửi: {res['sent_telegram']}")
            else:
                reason = res.get("reason", "bình thường")
                print(f"   ✅ Không cảnh báo ({reason})")
        except Exception as e:
            print(f"   ❌ Lỗi: {e}")
        time.sleep(2)
    print("\n🏁 Hết lộ trình.")
