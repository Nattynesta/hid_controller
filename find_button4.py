import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
h, w = img.shape[:2]

# Full OCR of the dialog area (larger area)
area = img[300:500, 200:700]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\full_dialog.png', area)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(area)
print('All text in bottom dialog area:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 200
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 300
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')

# Based on Windows Firewall dialog layout:
# "Permitir acceso" button is typically at bottom-right of the dialog
# Below the description text "Permitir que Python se comunique..."
# Standard button size: ~120x30px
# Position: right side, below the text around y=450-480

s = socket.socket()
s.settimeout(5)
s.connect(('127.0.0.1', 54322))

# Try multiple button positions
positions = [
    (500, 450),  # below text, center
    (520, 460),  # right of center
    (550, 455),  # more right
    (570, 440),  # far right
]

for px, py in positions:
    print(f'Click at ({px},{py})')
    s.sendall(f'MOUSE {px} {py} LEFT\r\n'.encode())
    time.sleep(1)

s.close()
print('Done - clicked multiple positions')
