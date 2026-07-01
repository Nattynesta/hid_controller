import socket, threading, time, struct, io, json, logging, cv2
import numpy as np
from http.server import HTTPServer, BaseHTTPRequestHandler
from queue import Queue

logging.basicConfig(level=logging.INFO, format='[KVM-C] %(message)s')
logger = logging.getLogger('kvm_client')

class KVMClient:
    def __init__(self, host='localhost', port=5999, http_port=5998):
        self.server_host = host
        self.server_port = port
        self.http_port = http_port
        self.running = False
        self.sock = None
        self.latest_frame = None
        self.frame_queue = Queue(maxsize=5)
        self.screen_size = (0, 0)
        self.frame_quality = 75
        self.roi_info = None
        self.full_buffer = None
        self.scale_factor = 0.75  # Match server scale

    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.connect((self.server_host, self.server_port))
        self.sock.settimeout(2.0)
        self.running = True
        logger.info('Connected to {}:{} (ultra-optimized)'.format(self.server_host, self.server_port))
        threading.Thread(target=self._receive_loop, daemon=True).start()
        self._start_http_server()

    def _receive_loop(self):
        buf = b''
        frame_count = 0
        while self.running:
            try:
                # Header: 4 bytes length + 1 byte quality + 1 byte flags + 4 bytes roi_x + 4 bytes roi_y
                while len(buf) < 14:
                    chunk = self.sock.recv(65536)
                    if not chunk: raise ConnectionError('Server disconnected')
                    buf += chunk
                
                frame_len, quality, flags, roi_x, roi_y = struct.unpack('>IBBII', buf[:14])
                buf = buf[14:]
                
                while len(buf) < frame_len:
                    chunk = self.sock.recv(65536)
                    if not chunk: raise ConnectionError('Server disconnected')
                    buf += chunk
                
                frame_data = buf[:frame_len]
                buf = buf[frame_len:]
                
                # Decode WebP
                img = cv2.imdecode(np.frombuffer(frame_data, np.uint8), cv2.IMREAD_COLOR)
                if img is not None:
                    self.screen_size = (img.shape[1], img.shape[0])
                    self.frame_quality = quality
                    
                    # Store ROI info for potential expansion
                    self.roi_info = {'x': roi_x, 'y': roi_y, 'w': img.shape[1], 'h': img.shape[0]}
                    
                    if self.frame_queue.full(): self.frame_queue.get_nowait()
                    self.frame_queue.put_nowait(img)
                    self.latest_frame = img
                    frame_count += 1
            except (ConnectionResetError, BrokenPipeError, socket.timeout) as e:
                if self.running:
                    logger.error('Receive error: {}'.format(e))
                    time.sleep(1)
                    try: self.connect()
                    except: pass
                break
        if frame_count > 0:
            logger.info('Received {} frames'.format(frame_count))

    def get_frame(self):
        if self.latest_frame is not None:
            return self.latest_frame.copy()
        return None

    def send_command(self, action, **kwargs):
        cmd = json.dumps({'action': action, **kwargs}) + '\n'
        try:
            self.sock.sendall(cmd.encode('utf-8'))
        except:
            logger.error('Failed to send command')

    def mouse_move(self, x, y):
        self.send_command('move', x=x, y=y)

    def mouse_click(self, button='left'):
        self.send_command('click', button=button)

    def mouse_scroll(self, dx=0, dy=0):
        self.send_command('scroll', dx=dx, dy=dy)

    def key_press(self, keys):
        self.send_command('key', keys=keys)

    def key_type(self, text):
        self.send_command('type', text=text)

    def click_at(self, x, y, button='left'):
        # Scale coordinates to match server ROI
        self.mouse_move(x, y)
        time.sleep(0.05)
        self.mouse_click(button)

    def double_click_at(self, x, y):
        self.mouse_move(x, y)
        time.sleep(0.05)
        self.mouse_click('left')
        time.sleep(0.1)
        self.mouse_click('left')

    def _start_http_server(self):
        client = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/frame':
                    frame = client.get_frame()
                    if frame is None:
                        self.send_response(503)
                        self.send_header('Content-Type', 'text/plain')
                        self.end_headers()
                        self.wfile.write(b'No frame available')
                        return

                    _, buf = cv2.imencode('.webp', frame, [cv2.IMWRITE_WEBP_QUALITY, 85])
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/webp')
                    self.send_header('Content-Length', len(buf))
                    self.end_headers()
                    self.wfile.write(buf.tobytes())

                elif self.path == '/status':
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    resp = json.dumps({
                        'connected': client.running,
                        'screen_size': client.screen_size,
                        'quality': client.frame_quality,
                        'roi': client.roi_info,
                        'server': '{}:{}'.format(client.server_host, client.server_port)
                    }).encode()
                    self.wfile.write(resp)

                elif self.path == '/vision':
                    frame = client.get_frame()
                    if frame is None:
                        self.send_response(503)
                        self.end_headers()
                        return

                    from vision import VisionAnalyzer
                    if not hasattr(client, 'vision_analyzer'):
                        client.vision_analyzer = VisionAnalyzer()
                    results = client.vision_analyzer.analyze_frame(frame)
                    results['screen_size'] = list(frame.shape[:2])
                    results['quality'] = client.frame_quality
                    results['roi'] = client.roi_info
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.end_headers()
                    self.wfile.write(json.dumps(results).encode())

                else:
                    self.send_response(404)
                    self.end_headers()

            def do_POST(self):
                content_length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(content_length) if content_length else b''

                if self.path == '/command':
                    try:
                        cmd = json.loads(body)
                        client.send_command(cmd['action'], **{k: v for k, v in cmd.items() if k != 'action'})
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'OK')
                    except Exception as e:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(str(e).encode())

                elif self.path == '/click':
                    try:
                        data = json.loads(body)
                        client.click_at(data.get('x', 0), data.get('y', 0), data.get('button', 'left'))
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'OK')
                    except Exception as e:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(str(e).encode())

                elif self.path == '/type':
                    try:
                        data = json.loads(body)
                        client.key_type(data.get('text', ''))
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'OK')
                    except Exception as e:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(str(e).encode())

                elif self.path == '/keys':
                    try:
                        data = json.loads(body)
                        client.key_press(data.get('keys', []))
                        self.send_response(200)
                        self.end_headers()
                        self.wfile.write(b'OK')
                    except Exception as e:
                        self.send_response(400)
                        self.end_headers()
                        self.wfile.write(str(e).encode())

                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format, *args):
                pass

        t = threading.Thread(target=HTTPServer(('0.0.0.0', self.http_port), Handler).serve_forever, daemon=True)
        t.start()
        logger.info('HTTP API on port {}'.format(self.http_port))

    def start_display(self):
        logger.info('Display mode: press Q to quit')
        while self.running:
            frame = self.get_frame()
            if frame is not None:
                cv2.imshow('KVM', frame)
            if cv2.waitKey(30) & 0xFF == ord('q'):
                self.running = False
                break
        cv2.destroyAllWindows()

    def stop(self):
        self.running = False
        if self.sock:
            self.sock.close()

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--server', default='localhost')
    parser.add_argument('--port', type=int, default=5999)
    parser.add_argument('--http', type=int, default=5998)
    parser.add_argument('--display', action='store_true', help='Show display window')
    args = parser.parse_args()

    client = KVMClient(host=args.server, port=args.port, http_port=args.http)
    client.connect()

    if args.display:
        client.start_display()
    else:
        logger.info('Running headless. Use HTTP API on port %d', args.http)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    client.stop()
