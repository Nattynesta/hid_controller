import cv2
import numpy as np
import time
import json
import argparse
import requests
from io import BytesIO
from flask import Flask, Response, jsonify, request
from threading import Lock, Thread
import easyocr
import base64
from PIL import Image

app = Flask(__name__)

STREAMER_URL = "http://127.0.0.1:5000"
SCREEN_URL = "http://127.0.0.1:5002"
env_frame = None
screen_frame = None
env_lock = Lock()
screen_lock = Lock()
env_last = None
screen_last = None
reader = None
reader_loaded = False

def mjpeg_loop(name, url, route, lock, buf_ref, last_ref):
    while True:
        try:
            resp = requests.get(f"{url}/{route}", stream=True, timeout=30)
            chunks = b""
            for chunk in resp.iter_content(chunk_size=8192):
                chunks += chunk
                while True:
                    start = chunks.find(b"\xff\xd8")
                    if start < 0:
                        break
                    end = chunks.find(b"\xff\xd9", start)
                    if end < 0:
                        break
                    jpg = chunks[start:end+2]
                    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
                    if img is not None:
                        with lock:
                            prev = buf_ref[0]
                            if prev is not None:
                                last_ref[0] = prev.copy()
                            buf_ref[0] = img
                    chunks = chunks[end+2:]
        except Exception as e:
            time.sleep(1)

def frame_loop(interval=0.1):
    global env_frame, screen_frame
    ef, sf, el, sl = [None], [None], [None], [None]

    Thread(target=mjpeg_loop, args=("env", STREAMER_URL, "env", env_lock, ef, el), daemon=True).start()
    Thread(target=mjpeg_loop, args=("screen", SCREEN_URL, "screen", screen_lock, sf, sl), daemon=True).start()

    while True:
        env_frame = ef[0]
        screen_frame = sf[0]
        global env_last, screen_last
        env_last = el[0]
        screen_last = sl[0]
        time.sleep(interval)

def get_env_frame():
    with env_lock:
        if env_frame is None:
            return None
        return env_frame.copy()

def get_screen_frame():
    with screen_lock:
        if screen_frame is None:
            return None
        return screen_frame.copy()

def img_to_b64(img):
    ret, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return base64.b64encode(buf).decode()

def init_ocr():
    global reader, reader_loaded
    try:
        print("[OCR] Cargando modelo...")
        reader = easyocr.Reader(["en", "es"], gpu=False)
        reader_loaded = True
        print("[OCR] Listo")
    except Exception as e:
        print(f"[OCR] Error: {e}")

def do_ocr(img, max_pixels=200*150):
    if not reader_loaded:
        return []
    try:
        h, w = img.shape[:2]
        if w * h > max_pixels:
            scale = (max_pixels / (w * h)) ** 0.5
            nw, nh = int(w * scale), int(h * scale)
            if nw < 50:
                nw = 50
                nh = int(50 * h / w)
            small = cv2.resize(img, (nw, nh))
        else:
            scale = 1.0
            small = img
        container = []
        def run():
            try:
                container.append(reader.readtext(small))
            except:
                container.append([])
        t = Thread(target=run, daemon=True)
        t.start()
        t.join(timeout=5)
        if not container:
            return []
        ocr_out = container[0]
        results = []
        for b, t, c in ocr_out:
            if scale != 1.0:
                b = [[int(p[0]/scale), int(p[1]/scale)] for p in b]
            results.append({"text": t, "confidence": round(float(c), 3), "bbox": b})
        return results
    except Exception as e:
        return [{"text": "", "error": str(e)}]

def detect_regions(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blur, 128, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    regions = []
    for c in contours:
        area = cv2.contourArea(c)
        if area > 100:
            x, y, w, h = cv2.boundingRect(c)
            regions.append({"x": x, "y": y, "w": w, "h": h, "area": int(area)})
    regions.sort(key=lambda a: a["area"], reverse=True)
    return regions[:20]

def detect_motion(current, previous):
    if current is None or previous is None:
        return {"motion": False, "reason": "no reference"}
    diff = cv2.absdiff(current, previous)
    gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blur, 30, 255, cv2.THRESH_BINARY)
    motion_px = cv2.countNonZero(thresh)
    total = current.shape[0] * current.shape[1]
    pct = (motion_px / total) * 100
    return {"motion": pct > 1.0, "change_pct": round(pct, 2), "pixels": motion_px}

def img_stats(img):
    h, w = img.shape[:2]
    avg = cv2.mean(img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return {
        "resolution": f"{w}x{h}",
        "brightness": round(np.mean(gray), 1),
        "avg_color": {"b": round(avg[0], 1), "g": round(avg[1], 1), "r": round(avg[2], 1)},
    }

def resize_if_big(img, max_w=800):
    h, w = img.shape[:2]
    if w > max_w:
        scale = max_w / w
        return cv2.resize(img, (max_w, int(h * scale)))
    return img

def analyze(img, prev, with_ocr=False):
    if img is None:
        return None
    small = resize_if_big(img)
    stats = img_stats(img)
    regions = detect_regions(small)
    motion = detect_motion(small, resize_if_big(prev) if prev is not None else None)
    ocr_results = do_ocr(small) if (reader_loaded and with_ocr) else []
    text = " ".join(r["text"] for r in ocr_results)
    return {
        "stats": stats,
        "motion": motion,
        "regions": regions[:10],
        "ocr": {"text": text[:500], "items": len(ocr_results)},
    }

@app.route("/")
def index():
    return jsonify({
        "service": "KVM Vision Server",
        "sources": {"env": STREAMER_URL, "screen": SCREEN_URL},
        "endpoints": {
            "/status": "health",
            "/env/describe": "environment frame stats",
            "/env/ocr": "environment text",
            "/env/analyze": "full env analysis",
            "/screen/describe": "screen frame stats",
            "/screen/ocr": "screen text",
            "/screen/analyze": "full screen analysis",
            "/env/snapshot": "environment JPEG",
            "/screen/snapshot": "screen JPEG",
            "/tg/send/screen": "send screen via Telegram",
            "/tg/send/env": "send environment via Telegram",
            "/tg/msg": "send text via Telegram",
        }
    })

@app.route("/status")
def status():
    with env_lock:
        e = env_frame is not None
        er = f"{env_frame.shape[1]}x{env_frame.shape[0]}" if e else "N/A"
    with screen_lock:
        s = screen_frame is not None
        sr = f"{screen_frame.shape[1]}x{screen_frame.shape[0]}" if s else "N/A"
    return jsonify({
        "env": {"frame": e, "resolution": er},
        "screen": {"frame": s, "resolution": sr},
        "ocr_loaded": reader_loaded,
    })

@app.route("/env/snapshot")
def env_snapshot():
    img = get_env_frame()
    if img is None:
        return "No frame", 503
    ret, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return Response(buf.tobytes(), mimetype="image/jpeg")

@app.route("/screen/snapshot")
def screen_snapshot():
    img = get_screen_frame()
    if img is None:
        return "No frame", 503
    ret, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return Response(buf.tobytes(), mimetype="image/jpeg")

@app.route("/env/describe")
def env_describe():
    img = get_env_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    return jsonify(analyze(img, env_last, with_ocr=False))

@app.route("/screen/describe")
def screen_describe():
    img = get_screen_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    return jsonify(analyze(img, screen_last, with_ocr=False))

@app.route("/env/ocr")
def env_ocr():
    img = get_env_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    results = do_ocr(img)
    return jsonify({"results": results, "text": " ".join(r["text"] for r in results)})

@app.route("/screen/ocr")
def screen_ocr():
    img = get_screen_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    results = do_ocr(img)
    return jsonify({"results": results, "text": " ".join(r["text"] for r in results)})

@app.route("/env/analyze")
def env_analyze():
    img = get_env_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    return jsonify(analyze(img, env_last, with_ocr=True))

@app.route("/screen/analyze")
def screen_analyze():
    img = get_screen_frame()
    if img is None:
        return jsonify({"error": "no frame"}), 503
    return jsonify(analyze(img, screen_last))

@app.route("/diff")
def diff():
    with env_lock:
        e = env_frame.copy() if env_frame is not None else None
        el = env_last.copy() if env_last is not None else None
    with screen_lock:
        s = screen_frame.copy() if screen_frame is not None else None
        sl = screen_last.copy() if screen_last is not None else None
    return jsonify({"env": detect_motion(e, el), "screen": detect_motion(s, sl)})

# ─── Telegram ──────────────────────────────────────────────
TELEGRAM_TOKEN = None
TELEGRAM_CHAT = None

def tg_send_photo(img, caption=""):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT:
        return {"ok": False, "error": "Telegram no configurado"}
    try:
        ret, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendPhoto"
        files = {"photo": ("screenshot.jpg", buf.tobytes(), "image/jpeg")}
        data = {"chat_id": TELEGRAM_CHAT, "caption": caption[:200] if caption else ""}
        r = requests.post(url, files=files, data=data, timeout=15)
        return {"ok": r.ok, "status": r.status_code}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def tg_send_msg(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT:
        return {"ok": False}
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": TELEGRAM_CHAT, "text": text[:1000]}, timeout=10)
        return {"ok": r.ok}
    except:
        return {"ok": False}

@app.route("/tg/send/<source>")
def tg_send(source):
    if source == "screen":
        img = get_screen_frame()
    elif source == "env":
        img = get_env_frame()
    else:
        return jsonify({"error": "source must be 'screen' or 'env'"}), 400
    if img is None:
        return jsonify({"error": "no frame"}), 503
    cap = request.args.get("caption", f"KVM {source}")
    result = tg_send_photo(img, cap)
    return jsonify(result)

@app.route("/tg/msg")
def tg_msg():
    text = request.args.get("text", "")
    if not text:
        return jsonify({"error": "text param required"}), 400
    return jsonify(tg_send_msg(text))

@app.route("/tg/status")
def tg_status():
    return jsonify({
        "configured": bool(TELEGRAM_TOKEN and TELEGRAM_CHAT),
        "endpoints": {
            "/tg/send/screen": "send screen capture",
            "/tg/send/env": "send environment camera",
            "/tg/msg": "send text message",
        }
    })

# ─── Main ─────────────────────────────────────────────────
def main():
    global reader, reader_loaded, STREAMER_URL, SCREEN_URL, TELEGRAM_TOKEN, TELEGRAM_CHAT
    import os
    parser = argparse.ArgumentParser(description="KVM Vision Server")
    parser.add_argument("--port", type=int, default=5001)
    parser.add_argument("--streamer", default="http://127.0.0.1:5000")
    parser.add_argument("--screen-source", default="http://127.0.0.1:5002")
    parser.add_argument("--no-ocr", action="store_true", help="Skip OCR model load")
    parser.add_argument("--fps", type=float, default=5, help="Frame fetch rate")
    parser.add_argument("--tg-token", help="Telegram bot token (or TELEGRAM_BOT_TOKEN env)")
    parser.add_argument("--tg-chat", help="Telegram chat ID (or TELEGRAM_CHAT_ID env)")
    args = parser.parse_args()

    STREAMER_URL = args.streamer
    SCREEN_URL = args.screen_source
    TELEGRAM_TOKEN = args.tg_token or os.environ.get("TELEGRAM_BOT_TOKEN")
    TELEGRAM_CHAT = args.tg_chat or os.environ.get("TELEGRAM_CHAT_ID")

    if TELEGRAM_TOKEN and TELEGRAM_CHAT:
        print(f"[Telegram] Bot configurado (chat: {TELEGRAM_CHAT})")
    else:
        print("[Telegram] No configurado. Usa --tg-token y --tg-chat")

    print(f"[Vision] Streamer: {STREAMER_URL}  Screen: {SCREEN_URL}")
    print(f"[Vision] Puerto: {args.port}")

    t = Thread(target=frame_loop, args=(1.0/args.fps,), daemon=True)
    t.start()

    if not args.no_ocr:
        Thread(target=init_ocr, daemon=True).start()
    else:
        print("[Vision] OCR desactivado")

    print(f"[Vision] http://0.0.0.0:{args.port}/status")
    print("Endpoints: /env/* /screen/* /diff /status /tg/*")

    app.run(host="0.0.0.0", port=args.port, debug=False, threaded=True)

if __name__ == "__main__":
    main()
