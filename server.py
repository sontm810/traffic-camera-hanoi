#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SERVER GIAO THÔNG HÀ NỘI — xem camera + cảnh báo ùn tắc (prototype).

  GET  /                      → trang web: bản đồ + lưới 12 camera live stream
  GET  /camera/<id>/stream    → luồng video thời gian thực (MJPEG)
  GET  /camera/<id>/status    → phân tích ùn tắc hiện tại (JSON)
  GET  /api/cameras           → danh sách camera
  POST /api/check {lat,lng}   → GPS: tìm camera gần nhất → phân tích → cảnh báo

Chạy: cd ~/traffic-hanoi && ~/ai-project/.venv/bin/python server.py
Mở:   http://localhost:8090
"""
import json
import math
import os
import time

import cv2
import numpy as np
from flask import Flask, Response, jsonify, render_template, request

import congestion
import demo_scene
import fetcher
import notify

app = Flask(__name__)

with open("cameras.json", encoding="utf-8") as f:
    CONFIG = json.load(f)
CAMERAS = CONFIG["cameras"]
RADIUS = CONFIG.get("radius_m", 1500)

# Bộ phát cảnh động riêng cho từng camera (stream)
_SCENES = {}


def _scene(cid: str) -> demo_scene.LiveScene:
    if cid not in _SCENES:
        cam = next(c for c in CAMERAS if c["id"] == cid)
        kind = cam["source"].split(":", 1)[1] if cam["source"].startswith("demo:") else "free"
        _SCENES[cid] = demo_scene.LiveScene(kind, seed=abs(hash(cid)) % 1000)
    return _SCENES[cid]


def haversine(lat1, lng1, lat2, lng2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def nearest_camera(lat, lng):
    best, best_d = None, None
    for c in CAMERAS:
        d = haversine(lat, lng, c["lat"], c["lng"])
        if d <= RADIUS and (best_d is None or d < best_d):
            best, best_d = c, d
    return best, best_d


# ---------- CAMERA THẬT (ảnh do cycler chụp từ điện thoại) ----------
FRAMES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frames")


def _live_index():
    p = os.path.join(FRAMES_DIR, "index.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


@app.get("/api/live-cameras")
def api_live_cameras():
    idx = _live_index()
    items = [v for v in idx.values()]
    items.sort(key=lambda v: -v.get("ts", 0))
    return jsonify(items)


@app.get("/realframe/<slug>")
def realframe(slug):
    p = os.path.join(FRAMES_DIR, slug + ".jpg")
    if not os.path.exists(p):
        return "chưa có", 404
    with open(p, "rb") as f:
        buf = f.read()
    resp = Response(buf, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- GPS + CAMERA QUANH BẠN ----------
GPS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gps.json")


@app.get("/api/gps")
def api_gps():
    if os.path.exists(GPS_FILE):
        with open(GPS_FILE, encoding="utf-8") as f:
            g = json.load(f)
        if time.time() - g.get("ts", 0) < 600:      # GPS quá cũ thì báo cũ
            g["fresh"] = True
            return jsonify(g)
        g["fresh"] = False
        return jsonify(g)
    return jsonify({"fresh": False, "lat": None, "lng": None})


@app.get("/api/nearby")
def api_nearby():
    lat = request.args.get("lat", type=float)
    lng = request.args.get("lng", type=float)
    if lat is None or lng is None:
        if os.path.exists(GPS_FILE):
            with open(GPS_FILE, encoding="utf-8") as f:
                g = json.load(f)
            lat, lng = g.get("lat"), g.get("lng")
    if lat is None or lng is None:
        return jsonify([])
    cams = sorted(CAMERAS, key=lambda c: haversine(lat, lng, c["lat"], c["lng"]))
    out = []
    for c in cams[:8]:
        out.append({"id": c["id"], "name": c["name"], "address": c.get("address", ""),
                    "lat": c["lat"], "lng": c["lng"],
                    "distance_m": int(haversine(lat, lng, c["lat"], c["lng"]))})
    return jsonify(out)


# ---------- TRANG WEB ----------
@app.get("/")
def index():
    return render_template("map.html", cameras=CAMERAS)


# ---------- ẢNH CHỤP (dùng cho lưới camera — tránh nghẽn kết nối) ----------
@app.get("/camera/<cid>/snapshot")
def camera_snapshot(cid):
    if not any(c["id"] == cid for c in CAMERAS):
        return "không có camera", 404
    scene = _scene(cid)
    frame = np.array(scene.next_frame())
    small = cv2.resize(frame, (480, 270))
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if not ok:
        return "lỗi", 500
    resp = Response(buf.tobytes(), mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------- STREAM THỜI GIAN THỰC (MJPEG — 1 kết nối, dùng khi bấm vào camera) ----------
@app.get("/camera/<cid>/stream")
def camera_stream(cid):
    if not any(c["id"] == cid for c in CAMERAS):
        return "không có camera", 404
    scene = _scene(cid)

    def gen():
        while True:
            frame = np.array(scene.next_frame())
            small = cv2.resize(frame, (480, 270))
            ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if ok:
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" +
                       buf.tobytes() + b"\r\n")
            time.sleep(0.12)  # ~8 khung hình/giây

    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")


# ---------- PHÂN TÍCH ÙN TẮC ----------
@app.get("/camera/<cid>/status")
def camera_status(cid):
    cam = next((c for c in CAMERAS if c["id"] == cid), None)
    if cam is None:
        return jsonify({"error": "không có camera"}), 404
    f1, f2 = fetcher.get_two_frames(cam)
    return jsonify(congestion.analyze(f1, f2, cam.get("roi")))


# ---------- API ----------
@app.get("/api/cameras")
def api_cameras():
    return jsonify([{"id": c["id"], "name": c["name"], "address": c.get("address", ""),
                     "lat": c["lat"], "lng": c["lng"]} for c in CAMERAS])


@app.post("/api/check")
def api_check():
    data = request.get_json(force=True)
    lat, lng = float(data["lat"]), float(data["lng"])
    cam, dist = nearest_camera(lat, lng)
    if cam is None:
        return jsonify({"alert": False, "reason": "khong_co_camera_trong_ban_kinh"})

    f1, f2 = fetcher.get_two_frames(cam)
    result = congestion.analyze(f1, f2, cam.get("roi"))
    msg = (f"🚦 CẢNH BÁO GIAO THÔNG HÀ NỘI\n"
           f"📍 {cam['name']} — {cam.get('address','')}\n"
           f"🚗 Tình trạng: {result['label']} (điểm {result['score']}/100)\n"
           f"📏 Bạn cách camera ~{int(dist)}m")
    alert = result["level"] == "jam"
    sent = notify.send_alert(msg) if alert else False
    return jsonify({"alert": alert, "sent_telegram": sent,
                    "camera": cam["name"], "address": cam.get("address", ""),
                    "distance_m": int(dist), "analysis": result,
                    "message": msg if alert else None})


if __name__ == "__main__":
    print("🚦 Xem camera Hà Nội:  http://localhost:8090")
    app.run(host="127.0.0.1", port=8090, debug=False, threaded=True)
