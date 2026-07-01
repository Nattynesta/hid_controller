import requests, time, base64
from typing import Optional

class KVMRemote:
    """Cliente HTTP optimizado para controlar KVM desde otra máquina"""
    def __init__(self, base_url: str = 'http://localhost:5998'):
        self.base_url = base_url
        self.session = requests.Session()

    def get_frame(self, save_path: Optional[str] = None) -> bytes:
        """Obtiene screenshot actual (WebP optimizado)"""
        r = self.session.get(f'{self.base_url}/frame', timeout=5)
        if save_path:
            with open(save_path, 'wb') as f:
                f.write(r.content)
        return r.content

    def status(self) -> dict:
        """Estado del servidor KVM"""
        r = self.session.get(f'{self.base_url}/status', timeout=5)
        return r.json()

    def vision(self) -> dict:
        """Análisis de visión optimizado (diferencial + caching)"""
        r = self.session.get(f'{self.base_url}/vision', timeout=5)
        return r.json()

    def click(self, x: int, y: int, button: str = 'left'):
        self.session.post(f'{self.base_url}/click', json={'x': x, 'y': y, 'button': button})

    def type_text(self, text: str):
        self.session.post(f'{self.base_url}/type', json={'text': text})

    def press_keys(self, keys: list):
        self.session.post(f'{self.base_url}/keys', json={'keys': keys})

    def find_and_click_text(self, pattern: str, lang: str = 'eng') -> dict:
        """Busca texto y hace click"""
        frame_data = self.get_frame('tmp_frame.webp')
        import cv2, numpy as np
        from vision import find_text
        frame = cv2.imread('tmp_frame.webp')
        result = find_text(frame, pattern, lang)
        if result:
            self.click(result['center'][0], result['center'][1])
            return {'found': True, 'clicked': True, **result}
        return {'found': False}


if __name__ == '__main__':
    import argparse, sys
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['status', 'frame', 'vision', 'click', 'type', 'keys', 'find'])
    parser.add_argument('--host', default='localhost')
    parser.add_argument('--port', default=5998)
    parser.add_argument('-x', type=int, help='X coordinate')
    parser.add_argument('-y', type=int, help='Y coordinate')
    parser.add_argument('-t', '--text', help='Text to type')
    parser.add_argument('-k', '--keys', nargs='+', help='Keys to press')
    parser.add_argument('-f', '--find', help='Text pattern to find and click')
    parser.add_argument('-s', '--save', help='Save frame to file')
    args = parser.parse_args()

    client = KVMRemote(f'http://{args.host}:{args.port}')

    if args.command == 'status':
        print(client.status())
    elif args.command == 'frame':
        data = client.get_frame(args.save or 'screenshot.webp')
        print(f'Frame saved to {args.save or "screenshot.webp"} ({len(data)} bytes)')
    elif args.command == 'vision':
        print(client.vision())
    elif args.command == 'click':
        if args.x is None or args.y is None:
            print('Error: --click needs -x and -y')
            sys.exit(1)
        client.click(args.x, args.y)
    elif args.command == 'type':
        if not args.text:
            print('Error: --type needs -t TEXT')
            sys.exit(1)
        client.type_text(args.text)
    elif args.command == 'keys':
        if not args.keys:
            print('Error: --keys needs -k KEY [KEY ...]')
            sys.exit(1)
        client.press_keys(args.keys)
    elif args.command == 'find':
        if not args.find:
            print('Error: --find needs -f PATTERN')
            sys.exit(1)
        print(client.find_and_click_text(args.find))
