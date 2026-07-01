import http.server
import urllib.request
import io
import sys

PORT = 5997
TARGET = "http://localhost:5998"

HTML = """<!DOCTYPE html><html><head>
<meta charset="utf-8">
<title>KVM Viewer</title>
<style>
body{margin:0;background:#111;display:flex;justify-content:center;align-items:center;height:100vh}
img{max-width:100vw;max-height:100vh;image-rendering:pixelated}
</style></head><body>
<img id="frame" src="/frame" />
<script>
setInterval(function(){document.getElementById('frame').src='/frame?'+Date.now()}, 200);
</script></body></html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/' or self.path == '/view':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(HTML.encode())
        elif self.path.startswith('/frame'):
            try:
                req = urllib.request.Request(TARGET + '/frame')
                resp = urllib.request.urlopen(req, timeout=3)
                data = resp.read()
                self.send_response(200)
                self.send_header('Content-Type', 'image/webp')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                self.send_response(503)
                self.end_headers()
                self.wfile.write(b'KVM not available: ' + str(e).encode())
        elif self.path == '/status':
            try:
                req = urllib.request.Request(TARGET + '/status')
                resp = urllib.request.urlopen(req, timeout=3)
                data = resp.read()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(data)
            except Exception as e:
                self.send_response(503)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(b'{"error":"' + str(e).encode() + b'"}')
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'404')
    def log_message(self, format, *args):
        pass

server = http.server.HTTPServer(('0.0.0.0', PORT), Handler)
print(f'KVM Viewer on http://0.0.0.0:{PORT}')
server.serve_forever()
