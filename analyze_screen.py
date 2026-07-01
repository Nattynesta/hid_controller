import requests, json
r = requests.get('http://127.0.0.1:5001/screen/analyze', timeout=30)
d = r.json()
print('OCR text:', d['ocr']['text'][:500] if d['ocr']['text'] else '(none)')
print('Regions:', len(d['regions']))
for i, reg in enumerate(d['regions'][:15]):
    cx = reg['x'] + reg['w'] // 2
    cy = reg['y'] + reg['h'] // 2
    print(f'  R{i}: x={reg["x"]} y={reg["y"]} w={reg["w"]} h={reg["h"]} cx={cx} cy={cy} area={reg["area"]}')
