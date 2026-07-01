import requests, cv2, numpy as np, socket, time, easyocr

r = requests.get('http://127.0.0.1:5001/screen/snapshot', timeout=5)
img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
h, w = img.shape[:2]
print(f'Screen: {w}x{h}')

# Search the entire bottom half for "Permitir" text
full_bottom = img[500:h, :, :]
cv2.imwrite('C:\\Users\\X230\\Documents\\hid_controller\\full_bottom.png', full_bottom)

reader = easyocr.Reader(['es'], gpu=False)
results = reader.readtext(full_bottom)
print(f'\nFound {len(results)} text elements in bottom half:')
for bbox, text, conf in results:
    cx = int((bbox[0][0] + bbox[2][0]) / 2)
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 500
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')

# Also check: maybe the dialog is on the taskbar area?
# Check very bottom
taskbar = img[740:h, :, :]
results2 = reader.readtext(taskbar)
print(f'\nTaskbar text: {len(results2)} elements')
for bbox, text, conf in results2:
    cx = int((bbox[0][0] + bbox[2][0]) / 2)
    cy = int((bbox[0][1] + bbox[2][1]) / 2) + 740
    print(f'  "{text}" ({cx},{cy}) conf={conf:.2f}')

# Maybe the dialog is somewhere else entirely
# Let me check the entire screen for "Permitir"
print('\nSearching full screen for "Permitir"...')
reader_full = easyocr.Reader(['es'], gpu=False)
# Crop to center area where dialog likely is
center = img[100:650, 150:750]
results_full = reader_full.readtext(center)
print(f'Full search: {len(results_full)} elements')
for bbox, text, conf in results_full:
    if 'permitir' in text.lower() or 'acceso' in text.lower() or 'cancelar' in text.lower():
        cx = int((bbox[0][0] + bbox[2][0]) / 2) + 150
        cy = int((bbox[0][1] + bbox[2][1]) / 2) + 100
        print(f'  >>> "{text}" ({cx},{cy}) conf={conf:.2f}')
