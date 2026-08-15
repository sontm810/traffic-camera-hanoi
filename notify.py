#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gửi cảnh báo qua Telegram bot.
Cấu hình: biến môi trường TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
(mặc định chat_id=5604052307 — chat Telegram của chủ máy).
Nếu chưa có token → in ra console (chế độ test)."""
import os

import requests

DEFAULT_CHAT_ID = "5604052307"
API = "https://api.telegram.org/bot{token}/sendMessage"


def send_alert(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", DEFAULT_CHAT_ID).strip()
    if not token:
        print(f"  📢 [telegram chưa cấu hình — in ra console] {text}")
        return False
    r = requests.post(API.format(token=token),
                      json={"chat_id": chat, "text": text}, timeout=10)
    ok = r.status_code == 200
    print(f"  📨 Telegram: {'OK' if ok else 'LỖI ' + str(r.status_code)}")
    return ok
