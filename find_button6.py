import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
h, w = img.shape[:2]

# Search below the warning text for the buttons
area3 = img[530:600, 200:750]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\buttons_search.png', area3)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(area3)
print('Buttons area:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 200
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 530
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')

# The "Permitir acceso" button in Windows Firewall is typically:
# - A highlighted/emphasized button
# - Located on the left or center-bottom
# Standard dialog button row: ~30px tall, buttons spaced by ~10px
# Usually centered or aligned to the right

# Let me also look for the visual button - it's usually a colored rectangle
# Search the whole bottom area for button-like shapes
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
bottom = gray[540:600, 300:700]

# Look for light rectangular buttons (Windows default buttons are light colored)
_, thresh = cv2.threshold(bottom, 200, 255, cv2.THRESH_BINARY)
contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
print(f'\nButton-like shapes (light rectangles):')
for c in contours:
    area = cv2.contourArea(c)
    if 2000 < area < 20000:
        x, y_btn, w_btn, h_btn = cv2.boundingRect(c)
        aspect = w_btn / h_btn if h_btn > 0 else 0
        if 2.5 < aspect < 6:  # button aspect ratio
            print(f'  Shape: x={x+300} y={y_btn+540} w={w_btn} h={h_btn} area={area}')

# Based on Windows Firewall dialog standard layout:
# "Permitir acceso" button center is typically around x=420-450, y=560-575
# Let me click the most likely positions
s = socket.socket()
s.settimeout(5)
s.connect(('127.0.0.1', 54322))

# Try the standard button positions for this dialog type
positions = [
    (420, 560),  # left button
    (450, 565),  # left button center
    (480, 560),  # center
    (520, 565),  # right button (cancel)
    (500, 555),  # above
]

for px, py in positions:
    print(f'Click ({px},{py})')
    s.sendall(f'MOUSE {px} {py} LEFT\r\n'.encode())
    time.sleep(0.8)

s.close()
print('Done')
