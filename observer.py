#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MẮT QUAN SÁT (observer) — xem camera iHanoi GẦN VỊ TRÍ NGƯỜI DÙNG (GPS điện thoại),
chụp vùng video → YOLO đếm xe → đánh giá ùn tắc → lưu frames/ cho web local.

NGUYÊN TẮC: app iHanoi chính thức, tài khoản người dùng, màn hình chính điện thoại người dùng.
Không chặn traffic, không đụng server, không upload gì. Chạy: python observer.py
"""
import json
import os
import re
import subprocess
import time
import unicodedata

import numpy as np
from PIL import Image

ADB = "adb"
BASE = os.path.expanduser("~/traffic-hanoi")
FRAMES_DIR = os.path.join(BASE, "frames")
INDEX = os.path.join(FRAMES_DIR, "index.json")
os.makedirs(FRAMES_DIR, exist_ok=True)

VIDEO_CROP = (0, 150, 1080, 800)     # vùng video trên màn hình chi tiết camera
WAIT_OPEN = 8                        # giây chờ camera mở
TOP_N = 3                            # chỉ quan sát N camera gần nhất
LOOP_SLEEP = 40                      # giây giữa 2 vòng quan sát

# Ngưỡng ùn tắc theo số xe đếm được (tinh chỉnh dần theo thực tế)
THRESHOLD_NORMAL, THRESHOLD_JAM = 5, 12


def sh(*args, timeout=30):
    return subprocess.run([ADB] + list(args), capture_output=True, text=True,
                          timeout=timeout).stdout


def adb_tap(x, y):
    sh("shell", "input", "tap", str(x), str(y))


def adb_key(k):
    sh("shell", "input", "keyevent", str(k))


def shot(path):
    with open(path, "wb") as f:
        f.write(subprocess.run([ADB, "exec-out", "screencap", "-p"],
                               capture_output=True).stdout)


def ocr_words(img_path):
    r = subprocess.run(["tesseract", img_path, "-", "--psm", "3", "-l", "vie+eng", "tsv"],
                       capture_output=True, text=True)
    words = []
    for line in r.stdout.splitlines()[1:]:
        p = line.split("\t")
        if len(p) == 12 and p[11].strip() and float(p[10] or 0) > 30:
            words.append({"x": int(p[6]), "y": int(p[7]), "t": p[11].strip()})
    return words


def lines_from(words, gap=25):
    lines = []
    for w in sorted(words, key=lambda w: w["y"]):
        for ln in lines:
            if abs(ln["y"] - w["y"]) < gap:
                ln["words"].append(w)
                ln["y"] = int(np.mean([x["y"] for x in ln["words"]]))
                break
        else:
            lines.append({"y": w["y"], "words": [w]})
    out = []
    for ln in lines:
        ln["words"].sort(key=lambda w: w["x"])
        out.append({"y": ln["y"], "text": " ".join(w["t"] for w in ln["words"])})
    return sorted(out, key=lambda l: l["y"])


def screen_text():
    shot("/tmp/obs_screen.png")
    return " ".join(l["text"] for l in lines_from(ocr_words("/tmp/obs_screen.png")))


def ensure_camera_list(max_steps=4):
    """Điều hướng về màn hình danh sách camera giao thông."""
    for _ in range(max_steps):
        t = screen_text()
        if "Camera giao thông" in t and ("PTZ" in t or "Quan tâm" in t or "km" in t):
            return True
        if "Giao thông" in t and "Camera giao" in t and "PTZ" not in t:
            adb_tap(250, 1470)          # tile Camera giao thông (màn hình tiện ích)
            time.sleep(5)
            continue
        adb_key(4)                      # BACK
        time.sleep(2)
    return "Camera giao thông" in screen_text()


def find_ptz_rows():
    shot("/tmp/obs_list.png")
    lines = lines_from(ocr_words("/tmp/obs_list.png"))
    rows = []
    for i, ln in enumerate(lines):
        if "PTZ" not in ln["text"] or ln["y"] < 320:
            continue
        if rows and ln["y"] - rows[-1]["tap_y"] < 60:
            continue  # cùng hàng (OCR tách dòng)
        name = ln["text"].strip()
        # nếu dòng chỉ là mã ID (vd "C070.10-PTZ" hoặc "PTZ") → ghép dòng phía trên
        if (re.match(r"^C?\d", name) or len(name) < 6) and i > 0 and ln["y"] - lines[i-1]["y"] < 80:
            name = lines[i-1]["text"].strip() + " " + name
        # bỏ phần mã ID cuối tên
        name = re.sub(r"[-–]\s*C?[\d.]+\s*-?\s*PTZ.*$", "", name).strip()
        # kèm dòng địa chỉ phía dưới (để xác minh khu vực)
        extra = []
        for j in range(i + 1, min(i + 3, len(lines))):
            if lines[j]["y"] - ln["y"] < 150:
                extra.append(lines[j]["text"])
            else:
                break
        rows.append({"tap_y": ln["y"], "name": name, "text": name + " " + " ".join(extra)})
    return rows[:TOP_N]


def slugify(name):
    name = unicodedata.normalize("NFD", name)
    name = "".join(c for c in name if not unicodedata.combining(c))
    return re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()[:60] or "cam"


def load_model():
    from ultralytics import YOLO
    model = YOLO(os.path.join(BASE, "yolov8n.pt"))
    return model


def analyze_frame(model, crop_path):
    """YOLO đếm xe → mức ùn tắc. Màn hình trống (video chưa tải) → 'unknown'."""
    img = np.array(Image.open(crop_path).convert("L"))
    if img.std() < 8:                     # ảnh gần như một màu = chưa có hình
        return {"level": "unknown", "label": "Chưa tải", "count": 0,
                "vehicles": {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0, "person": 0}}
    res = model.predict(crop_path, conf=0.3, verbose=False, device="cuda")[0]
    names = res.names
    veh = {"car": 0, "motorcycle": 0, "bus": 0, "truck": 0, "person": 0}
    for b in res.boxes:
        c = names[int(b.cls)]
        if c in veh:
            veh[c] += 1
    count = veh["car"] + veh["bus"] + veh["truck"] + 0.4 * veh["motorcycle"]
    if count < THRESHOLD_NORMAL:
        level, label = "free", "Thoáng"
    elif count < THRESHOLD_JAM:
        level, label = "normal", "Bình thường"
    else:
        level, label = "jam", "ÙN TẮC"
    return {"level": level, "label": label,
            "count": round(count, 1), "vehicles": veh}


def load_index():
    if os.path.exists(INDEX):
        with open(INDEX, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_index(idx):
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)


def read_gps():
    """Đọc GPS điện thoại (best effort) → lưu gps.json cho web."""
    try:
        out = sh("shell", "dumpsys", "location")
        m = re.search(r"last location=Location\[(\S+) ([-0-9.]+),([-0-9.]+) hAcc=([0-9.]+)[^]]*et=([+-][0-9hms]+)", out)
        if m:
            lat, lng, hacc = float(m.group(2)), float(m.group(3)), float(m.group(4))
            gps = {"lat": lat, "lng": lng, "hacc": hacc, "ts": time.time()}
            with open(os.path.join(BASE, "gps.json"), "w") as f:
                json.dump(gps, f)
            return gps
    except Exception:
        pass
    return None


def district_from_gps(lat, lng):
    """Reverse geocode GPS → quận/phường (Nominatim, cache 15 phút)."""
    cache = os.path.join(BASE, "district.json")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            c = json.load(f)
        if (time.time() - c.get("ts", 0) < 900 and abs(c["lat"] - lat) < 0.01
                and abs(c["lng"] - lng) < 0.01):
            return c.get("district")
    import urllib.parse
    import urllib.request
    url = (f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lng}"
           "&format=json&addressdetails=1")
    req = urllib.request.Request(url, headers={"User-Agent": "traffic-observer/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read())
        addr = d.get("address", {})
        district = (addr.get("suburb") or addr.get("quarter")
                    or addr.get("neighbourhood") or addr.get("county") or "")
        with open(cache, "w", encoding="utf-8") as f:
            json.dump({"ts": time.time(), "lat": lat, "lng": lng, "district": district}, f)
        return district
    except Exception:
        return None


def _norm(s):
    """Chuẩn hóa: bỏ dấu tiếng Việt + chữ thường (khớp với OCR hay rớt dấu)."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def tap_district_chip(district):
    """Đổi khu vực lọc trong app iHanoi: chip = dropdown hiện lựa chọn →
    bấm chip → chọn phường cần trong danh sách xổ xuống."""
    if not district:
        return False
    key = _norm(district)

    def current_chip():
        shot("/tmp/obs_list.png")
        for ln in lines_from(ocr_words("/tmp/obs_list.png")):
            t = ln["text"]
            # chip ngắn, có "phường" (OCR có thể rớt dấu), giữa tab và danh sách
            if 300 < ln["y"] < 750 and "phuong" in _norm(t) and len(t) < 30:
                return ln
        return None

    chip = current_chip()
    if chip is None:
        return False
    adb_tap(540, chip["y"])                     # mở dropdown
    time.sleep(3)
    shot("/tmp/obs_drop.png")
    ward_lines = [ln for ln in lines_from(ocr_words("/tmp/obs_drop.png"))
                  if "phuong" in _norm(ln["text"])]
    if len(ward_lines) <= 3:                    # dropdown không mở
        print(f"  ⚠️ Không mở được dropdown khu vực")
        return False
    target = next((ln for ln in ward_lines if key in _norm(ln["text"])), None)
    if target is None:
        print("  ⚠️ Không thấy phường cần trong dropdown")
        adb_key(4); time.sleep(1)
        return False
    adb_tap(540, target["y"])
    time.sleep(4)
    print(f"  🏷️ Đã chọn khu vực: {target['text'].strip()}")
    return True


def main():
    print("🧿 MẮT QUAN SÁT — quan sát camera gần vị trí GPS của bạn")
    sh("shell", "svc", "power", "stayon", "true")
    sh("shell", "cmd", "location", "set-location-enabled", "true")
    model = load_model()
    idx = load_index()
    last_district = None
    # ÉP khu vực: chỉ áp dụng MỘT LẦN lúc khởi động (tránh bấm lại làm rối)
    forced = os.environ.get("OBSERVE_DISTRICT", "").strip()
    if forced:
        if ensure_camera_list():
            print(f"  🗺️ Ép khu vực: {forced}")
            if tap_district_chip(forced):
                last_district = forced
                time.sleep(4)
        else:
            print("  ⚠️ Không vào được danh sách để lọc khu vực")
    while True:
        try:
            gps = read_gps()
            if gps:
                print(f"📍 GPS: {gps['lat']:.5f}, {gps['lng']:.5f} (sai số {gps['hacc']:.0f}m)")
            if not ensure_camera_list():
                print("⚠️ Không vào được danh sách camera — thử lại")
                time.sleep(10)
                continue
            # lọc khu vực theo GPS tự động (chỉ khi quận đổi; KHÔNG ép nếu đã set OBSERVE_DISTRICT)
            if gps and not forced:
                district = district_from_gps(gps["lat"], gps["lng"])
                if district and district != last_district:
                    print(f"  🗺️ Khu vực quan sát: {district}")
                    tap_district_chip(district)
                    last_district = district
            rows = find_ptz_rows()
            # XÁC MINH: nếu ép khu vực mà camera không thuộc quận đó → lọc lại
            if forced and rows:
                def rows_in_district():
                    txt = " ".join(r.get("text", "") for r in rows).lower()
                    return _norm(forced) in _norm(txt)
                for attempt in range(3):
                    if rows_in_district():
                        break
                    print(f"  ⚠️ Camera chưa đúng khu vực {forced} (lần {attempt+1}) — lọc lại")
                    tap_district_chip(forced)
                    time.sleep(5)
                    rows = find_ptz_rows()
            if not rows:
                print("⏳ Chưa thấy camera trên màn hình — chờ 10s")
                time.sleep(10)
                continue
            print(f"👀 Quan sát {len(rows)} camera gần nhất:")
            for r in rows:
                adb_tap(540, r["tap_y"])
                time.sleep(WAIT_OPEN)
                shot("/tmp/obs_view.png")
                t = screen_text()
                if "PTZ" not in t and "Chi tiết" not in t and "LIVE" not in t:
                    adb_key(4); time.sleep(2)
                    continue
                img = Image.open("/tmp/obs_view.png").convert("RGB")
                crop = img.crop(VIDEO_CROP)
                crop_path = "/tmp/obs_crop.png"
                crop.save(crop_path)
                analysis = analyze_frame(model, crop_path)
                # địa chỉ từ màn hình chi tiết
                addr = ""
                for l in lines_from(ocr_words("/tmp/obs_view.png")):
                    if "Phường" in l["text"] and "Thành phố" in l["text"] and len(l["text"]) > 25:
                        addr = l["text"].strip()
                        break
                slug = slugify(r["name"] or "cam")
                frame_path = os.path.join(FRAMES_DIR, slug + ".jpg")
                crop.save(frame_path, "JPEG", quality=80)
                idx[slug] = {"name": r["name"], "address": addr, "ts": time.time(),
                             "slug": slug, "analysis": analysis}
                save_index(idx)
                print(f"  📸 {r['name']}: {analysis['label']} "
                      f"({analysis['vehicles']}) — điểm xe {analysis['count']}")
                if analysis["level"] == "jam":
                    print(f"  🚨 ÙN TẮC tại {r['name']} — cân nhắc đổi đường!")
                adb_key(4); time.sleep(2)
            print(f"😴 Ngủ {LOOP_SLEEP}s rồi quan sát lại...")
            time.sleep(LOOP_SLEEP)
        except Exception as e:
            print("LỖI:", e)
            time.sleep(10)


if __name__ == "__main__":
    main()
