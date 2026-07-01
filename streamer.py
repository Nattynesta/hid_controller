import cv2
import sys
import time
import argparse
from flask import Flask, Response, render_template_string, jsonify
from threading import Lock, Thread
import numpy as np

app = Flask(__name__)

class CameraFeed:
    def __init__(self, idx, name, fps=15, width=640, height=480):
        self.idx = idx
        self.name = name
        self.fps = fps
        self.target_w = width
        self.target_h = height
        self.frame = None
        self.running = True
        self.lock = Lock()
        self.cap = None
        self.actual_w = 0
        self.actual_h = 0
        self.error = None

    def open(self):
        self.cap = cv2.VideoCapture(self.idx, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.error = f"No se puede abrir camara {self.idx}"
            return False
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.target_w)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.target_h)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return True

    def capture_loop(self):
        while self.running:
            if self.cap:
                ret, f = self.cap.read()
                if ret:
                    with self.lock:
                        self.frame = f
                else:
                    time.sleep(0.01)
            else:
                time.sleep(0.1)

    def get_jpeg(self, quality=70):
        with self.lock:
            if self.frame is None:
                return None
            ret, buf = cv2.imencode('.jpg', self.frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if not ret:
                return None
            return buf.tobytes()

    def close(self):
        self.running = False
        if self.cap:
            self.cap.release()

HTML = """<!DOCTYPE html>
<html>
<head>
<title>KVM - OJOS</title>
<style>
* { margin:0; padding:0; box-sizing:border-box; background:#0a0a0a; color:#ddd; font-family:'Cascadia Code','Fira Code',monospace; }
body { display:flex; flex-direction:column; align-items:center; padding:20px; min-height:100vh; }
h1 { margin:10px 0; font-size:18px; color:#0f0; letter-spacing:2px; }
h1 span { color:#ff0; }
.grid { display:flex; gap:20px; flex-wrap:wrap; justify-content:center; width:100%; }
.feed { flex:1; min-width:320px; max-width:960px; }
.feed h2 { font-size:12px; color:#888; margin:5px 0; text-transform:uppercase; letter-spacing:1px; }
.feed h2 .dot { color:#0f0; }
.feed img { width:100%; border:1px solid #222; border-radius:4px; image-rendering:pixelated; }
.status { margin-top:15px; font-size:11px; color:#555; text-align:center; }
.info { font-size:11px; color:#666; margin-top:5px; }
</style>
</head>
<body>
<h1>KVM <span>></span> OJOS</h1>
<div class="grid">
  {% for cam in cams %}
  <div class="feed">
    <h2><span class="dot">●</span> {{ cam.name }}</h2>
    <img src="/{{ cam.route }}" id="{{ cam.route }}">
    <div class="info">{{ cam.w }}x{{ cam.h }} | intentando reconectar...</div>
  </div>
  {% endfor %}
</div>
<div class="status">ESP32: 192.168.100.213:54321</div>
<script>
{% for cam in cams %}
(function() {
  var img = document.getElementById('{{ cam.route }}');
  function refresh() {
    img.src = '/{{ cam.route }}?' + Date.now();
  }
  setInterval(refresh, 200);
})();
{% endfor %}
</script>
</body>
</html>"""

cameras = []

def generate(feed):
    while feed.running:
        jpg = feed.get_jpeg()
        if jpg:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + jpg + b'\r\n')
        time.sleep(1.0 / feed.fps)

@app.route('/')
def index():
    return render_template_string(HTML, cams=[
        {'route': f.name.lower().replace(' ', '_'), 'name': c.name, 'w': c.actual_w, 'h': c.actual_h}
        for c in cameras
    ])

@app.route('/env')
def env_feed():
    for c in cameras:
        if c.name == "ENTORNO":
            return Response(generate(c), mimetype='multipart/x-mixed-replace; boundary=frame')
    return "No disponible", 404

@app.route('/screen')
def screen_feed():
    for c in cameras:
        if c.name == "PANTALLA":
            return Response(generate(c), mimetype='multipart/x-mixed-replace; boundary=frame')
    return "No disponible", 404

@app.route('/status')
def status():
    return jsonify({
        c.name: {
            'index': c.idx,
            'resolution': f"{c.actual_w}x{c.actual_h}",
            'active': c.running,
            'error': c.error
        } for c in cameras
    })

def list_cameras(max_test=10):
    available = []
    for i in range(max_test):
        try:
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                ret, _ = cap.read()
                if ret:
                    available.append(i)
                cap.release()
        except:
            pass
    return available

def main():
    parser = argparse.ArgumentParser(description='KVM Multi-Camera Streamer')
    parser.add_argument('--env', type=int, default=None, help='Camera index for environment (webcam)')
    parser.add_argument('--screen', type=int, default=None, help='Camera index for screen (HDMI capture)')
    parser.add_argument('--port', type=int, default=5000, help='HTTP port')
    parser.add_argument('--fps', type=int, default=15, help='Target FPS')
    parser.add_argument('--width', type=int, default=640, help='Width')
    parser.add_argument('--height', type=int, default=480, help='Height')
    parser.add_argument('--list', action='store_true', help='List cameras and exit')
    args = parser.parse_args()

    if args.list:
        cams = list_cameras()
        if cams:
            print(f"Camaras disponibles: {cams}")
        else:
            print("No se encontraron camaras")
        return

    available = list_cameras()
    print(f"Camaras detectadas: {available}")

    if args.env is not None or args.screen is not None:
        env_idx = args.env
        screen_idx = args.screen
    else:
        if len(available) >= 2:
            env_idx = available[0]
            screen_idx = available[1]
        elif len(available) == 1:
            env_idx = available[0]
            screen_idx = None
            print("Solo 1 camara detectada. Usando solo ENTORNO.")
        else:
            print("ERROR: No se encontraron camaras")
            sys.exit(1)

    if env_idx is not None:
        feed = CameraFeed(env_idx, "ENTORNO", args.fps, args.width, args.height)
        if feed.open():
            cameras.append(feed)
            t = Thread(target=feed.capture_loop, daemon=True)
            t.start()
            print(f"ENTORNO: camara {env_idx} -> {feed.actual_w}x{feed.actual_h} @ /env")

    if screen_idx is not None:
        feed = CameraFeed(screen_idx, "PANTALLA", args.fps, args.width, args.height)
        if feed.open():
            cameras.append(feed)
            t = Thread(target=feed.capture_loop, daemon=True)
            t.start()
            print(f"PANTALLA: camara {screen_idx} -> {feed.actual_w}x{feed.actual_h} @ /screen")

    if not cameras:
        print("ERROR: No se pudo abrir ninguna camara")
        sys.exit(1)

    print(f"Servidor: http://0.0.0.0:{args.port}")
    print("Presiona Ctrl+C para salir")

    try:
        app.run(host='0.0.0.0', port=args.port, debug=False, threaded=True)
    except KeyboardInterrupt:
        pass
    finally:
        for c in cameras:
            c.close()

if __name__ == '__main__':
    main()
