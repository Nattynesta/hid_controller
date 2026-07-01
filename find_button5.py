import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
h, w = img.shape[:2]

# Search the very bottom of the dialog for the button
# The dialog text ends around y=476, buttons are below that
button_area = img[470:550, 200:750]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\button_search.png', button_area)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(button_area)
print('Button area text:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 200
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 470
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')
    if 'permitir' in text.lower() or 'acceso' in text.lower() or 'cancel' in text.lower():
        print(f'  >>> BUTTON TEXT found at ({cx},{cy})')

# In Windows Firewall dialog, "Permitir acceso" is typically:
# - Left button, around x=380-420, y=500-515
# Or the dialog might be taller. Let me search even lower.
area2 = img[500:600, 200:750]
results2 = reader.readtext(area2)
print('\nLower area text:')
for bbox, text, conf in results2:
    cx = int((bbox[0][0] + bbox[2][0]) / 2) + 200
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 500
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')
