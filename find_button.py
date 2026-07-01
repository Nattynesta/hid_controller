import requests, json, cv2, numpy as np

# Get current frame
r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)

# Crop the dialog area (based on region R0)
dialog = img[140:360, 230:570]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\dialog_crop.png', dialog)

# Try OCR on the cropped dialog
import easyocr
reader = easyocr.Reader(['es', 'en'], gpu=False)
results = reader.readtext(dialog)
print(f'Found {len(results)} text elements:')
for bbox, text, conf in results:
    # Convert crop coords back to screen coords
    center_x = int((bbox[0][0] + bbox[2][0]) / 2) + 230
    center_y = int((bbox[0][1] + bbox[2][1]) / 2) + 140
    print(f'  "{text}" conf={conf:.2f} screen_pos=({center_x},{center_y})')
    if 'permitir' in text.lower():
        print(f'\n>>> ENCONTRADO: Permitir Acceso en ({center_x},{center_y})')
        # Click it
        import socket, time
        # Use KVM TCP
        s = socket.socket()
        s.settimeout(5)
        s.connect(('127.0.0.1', 54322))
        # Move mouse to position and click
        s.sendall(f'MOUSE {center_x} {center_y} LEFT\r\n'.encode())
        time.sleep(0.5)
        s.close()
        print('CLICK sent!')
