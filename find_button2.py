import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)

# Crop lower area where the button should be (below the dialog)
# Dialog is at y=166-340 approx, button is below that
bottom = img[340:450, 200:600]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\button_area.png', bottom)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(bottom)
print(f'Found {len(results)} text elements in button area:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 200
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 340
    print(f'  "{text}" conf={conf:.2f} screen_pos=({cx},{cy})')
    if 'permitir' in text.lower() or 'acceso' in text.lower():
        print(f'>>> FOUND: ({cx},{cy})')
        s = socket.socket()
        s.settimeout(5)
        s.connect(('127.0.0.1', 54322))
        s.sendall(f'MOUSE {cx} {cy} LEFT\r\n'.encode())
        time.sleep(0.5)
        s.close()
        print('CLICK SENT!')
        break
