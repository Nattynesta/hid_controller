import socket, threading, time, struct, io, json, logging, hashlib, gc
from PIL import Image
import mss, cv2
import numpy as np

logging.basicConfig(level=logging.INFO, format='[KVM] %(message)s')
logger = logging.getLogger('kvm_server')

class KVMServer:
    def __init__(self, host='0.0.0.0', port=5999, fps=15, quality=75, motion_threshold=0.02):
        self.host = host
        self.port = port
        self.target_fps = fps
        self.base_quality = quality
        self.motion_threshold = motion_threshold
        self.running = False
        self.clients = []
        self.sct = mss.mss()
        self.monitor = self.sct.monitors[1]
        
        # Aggressive optimizations
        self.scale_factor = 0.75  # Downscale to 75% for faster processing
        self.last_frame_small = None  # Tiny version for motion detection
        self.last_frame_hash = None
        self.min_quality = 40
        self.max_quality = 90
        self.frame_counter = 0
        self.gc_interval = 100  # Run GC every N frames
        
        # Always use ROI for speed
        self.use_roi = False  # Temporarily disabled for full screen capture
        self.roi_margin = 300  # pixels around cursor

    def _get_cursor_position(self):
        from pynput.mouse import Controller
        return Controller().position

    def _capture_frame(self):
        cursor = self._get_cursor_position()
        w, h = self.monitor['width'], self.monitor['height']
        
        if self.use_roi:
            # ROI centered on cursor
            roi_x = max(0, int(cursor[0] - self.roi_margin))
            roi_y = max(0, int(cursor[1] - self.roi_margin))
            roi_w = min(w - roi_x, self.roi_margin * 2)
            roi_h = min(h - roi_y, self.roi_margin * 2)
            
            monitor_roi = {
                'left': roi_x,
                'top': roi_y,
                'width': roi_w,
                'height': roi_h
            }
            sct_img = self.sct.grab(monitor_roi)
            img = Image.frombytes('RGB', sct_img.size, sct_img.rgb)
            roi_x_offset, roi_y_offset = roi_x, roi_y
        else:
            # Full screen capture
            sct_img = self.sct.grab(self.monitor)
            img = Image.frombytes('RGB', sct_img.size, sct_img.rgb)
            roi_x_offset, roi_y_offset = 0, 0
        
        # Downscale for faster processing
        if self.scale_factor < 1.0:
            new_size = (int(img.width * self.scale_factor), int(img.height * self.scale_factor))
            img = img.resize(new_size, Image.LANCZOS)
            
        return img, roi_x_offset, roi_y_offset

    def _calculate_motion(self, current, previous_small):
        if previous_small is None:
            return 1.0
        # Use already-downscaled images
        curr_arr = np.array(current)
        prev_arr = previous_small
        if curr_arr.shape != prev_arr.shape:
            return 1.0
        # Fast motion detection using 1/8th scale
        curr_small = curr_arr[::4, ::4]
        prev_small = prev_arr[::4, ::4]
        diff = cv2.absdiff(curr_small, prev_small)
        return float(diff.mean() / 255.0)

    def _compress_frame(self, img, motion):
        # Dynamic quality based on motion
        quality = int(self.base_quality + (self.max_quality - self.base_quality) * motion)
        quality = max(self.min_quality, min(self.max_quality, quality))
        
        buf = io.BytesIO()
        # Fast WebP compression
        img.save(buf, format='WEBP', quality=quality, method=4)  # method 4 is faster
        return buf.getvalue(), quality

    def _stream_loop(self, client_sock, addr):
        logger.info('Stream -> {} (optimized)'.format(addr))
        fps_sleep = 1.0 / self.target_fps
        frame_count = 0
        skipped = 0
        
        try:
            while self.running:
                t0 = time.time()
                img, roi_x, roi_y = self._capture_frame()
                motion = self._calculate_motion(img, self.last_frame_small)
                
                # Skip frames with no significant changes
                if motion < self.motion_threshold and self.last_frame_hash is not None:
                    skipped += 1
                    elapsed = time.time() - t0
                    if elapsed < fps_sleep:
                        time.sleep(fps_sleep - elapsed)
                    continue
                
                # Compress with dynamic quality
                frame_data, quality = self._compress_frame(img, motion)
                
                # Header: 4 bytes length + 1 byte quality + 1 byte flags + 4 bytes roi_x + 4 bytes roi_y
                flags = 0x01  # Always ROI
                header = struct.pack('>IBBII', len(frame_data), quality, flags, roi_x, roi_y)
                client_sock.sendall(header)
                client_sock.sendall(frame_data)
                
                # Update state with MINIMAL references
                self.last_frame_small = np.array(img.resize((160, 90), Image.NEAREST))  # Tiny 160x90 for motion
                self.last_frame_hash = hashlib.md5(frame_data).hexdigest()
                frame_count += 1
                
                # Periodic GC to prevent memory leaks
                if frame_count % self.gc_interval == 0:
                    gc.collect()
                
                elapsed = time.time() - t0
                if elapsed < fps_sleep:
                    time.sleep(fps_sleep - elapsed)
                    
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            logger.info('Stream end {} ({} frames, {} skipped)'.format(addr, frame_count, skipped))
            self.clients.remove(client_sock)
            try: client_sock.close()
            except: pass

    def _command_loop(self, client_sock, addr):
        logger.info('Command <- {}'.format(addr))
        buf = b''
        try:
            while self.running:
                chunk = client_sock.recv(4096)
                if not chunk: break
                buf += chunk
                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    cmd = json.loads(line.decode('utf-8'))
                    self._execute_command(cmd)
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        finally:
            logger.info('Command end {}'.format(addr))

    def _execute_command(self, cmd):
        action = cmd.get('action')
        if action == 'move': self._mouse_move(cmd['x'], cmd['y'])
        elif action == 'click': self._mouse_click(cmd.get('button', 'left'))
        elif action == 'scroll': self._mouse_scroll(cmd.get('dx', 0), cmd.get('dy', 0))
        elif action == 'key': self._key_press(cmd['keys'])
        elif action == 'type': self._key_type(cmd['text'])

    def _mouse_move(self, x, y):
        from pynput.mouse import Controller
        Controller().position = (x, y)

    def _mouse_click(self, button='left'):
        from pynput.mouse import Controller, Button
        Controller().click(getattr(Button, button), 1)

    def _mouse_scroll(self, dx, dy):
        from pynput.mouse import Controller
        Controller().scroll(dx, dy)

    def _key_press(self, keys):
        from pynput.keyboard import Controller, Key, KeyCode
        kb = Controller()
        for k in keys:
            if len(k) == 1: kb.press(k)
            else: kb.press(getattr(Key, k, KeyCode.from_char(k)))
        for k in reversed(keys):
            if len(k) == 1: kb.release(k)
            else: kb.release(getattr(Key, k, KeyCode.from_char(k)))

    def _key_type(self, text):
        from pynput.keyboard import Controller
        Controller().type(text)

    def start(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.port))
        server.listen(5)
        server.settimeout(1.0)
        self.running = True
        logger.info('KVM Server listening on {}:{} (ultra-optimized)'.format(self.host, self.port))
        logger.info('Streaming: {}x{} @ {}fps, scale={}, ROI={}'.format(
            self.monitor['width'], self.monitor['height'], self.target_fps, 
            self.scale_factor, self.use_roi))
        try:
            while self.running:
                try:
                    client_sock, addr = server.accept()
                    self.clients.append(client_sock)
                    threading.Thread(target=self._stream_loop, args=(client_sock, addr), daemon=True).start()
                    threading.Thread(target=self._command_loop, args=(client_sock, addr), daemon=True).start()
                except socket.timeout: continue
        except KeyboardInterrupt: pass
        finally:
            self.stop()
            server.close()

    def stop(self):
        self.running = False
        for c in self.clients:
            try: c.close()
            except: pass
        logger.info('KVM Server stopped')

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=5999)
    parser.add_argument('--fps', type=int, default=15)
    parser.add_argument('--quality', type=int, default=75)
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--motion-threshold', type=float, default=0.02)
    args = parser.parse_args()
    KVMServer(host=args.host, port=args.port, fps=args.fps, quality=args.quality, 
              motion_threshold=args.motion_threshold).start()
