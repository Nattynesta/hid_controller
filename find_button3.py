import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
h, w = img.shape[:2]

# The firewall dialog is centered. Buttons are at the bottom.
# Standard Windows dialog buttons: ~40-50px tall, ~15px padding from bottom
# Dialog bottom-right button area
# Dialog center is around x=400, width ~320
# So buttons area: x=350 to x=570, y=380 to y=420

# Let's search the full lower portion
bottom_full = img[370:440, 300:600]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\buttons_area.png', bottom_full)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(bottom_full)
print(f'Found {len(results)} text elements:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 300
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 370
    print(f'  "{text}" conf={conf:.2f} -> ({cx},{cy})')

# The "Permitir acceso" button is typically on the left or center-bottom of firewall dialogs
# Standard position for this specific dialog: around x=380-420, y=400-415
# Let me try clicking the typical button position based on dialog layout
# Windows Firewall dialog button is centered-left of the bottom row

# Try: based on dialog at x=246, w=308, the button would be near the right side
# of the dialog, around x=480, y=400

s = socket.socket()
s.settimeout(5)
s.connect(('127.0.0.1', 54322))

# Click at the typical "Permitir acceso" button position
# The dialog bottom is around y=400, button is on the right side
# Let's try position based on the standard Windows firewall dialog layout
target_x = 480
target_y = 400
print(f'\nTrying click at ({target_x},{target_y})')
s.sendall(f'MOUSE {target_x} {target_y} LEFT\r\n'.encode())
time.sleep(0.5)
s.close()
