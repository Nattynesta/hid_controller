import cv2
import numpy as np

class VisionAnalyzer:
    def analyze_frame(self, img):
        if img is None:
            return {"error": "no frame"}
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        avg_brightness = round(np.mean(gray), 1)
        avg_color = cv2.mean(img)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        _, thresh = cv2.threshold(blur, 128, 255, cv2.THRESH_BINARY)
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for c in contours:
            area = cv2.contourArea(c)
            if area > 100:
                x, y, cw, ch = cv2.boundingRect(c)
                regions.append({"x": x, "y": y, "w": cw, "h": ch, "area": int(area)})
        regions.sort(key=lambda a: a["area"], reverse=True)
        return {
            "resolution": f"{w}x{h}",
            "brightness": avg_brightness,
            "avg_color": {"b": round(avg_color[0], 1), "g": round(avg_color[1], 1), "r": round(avg_color[2], 1)},
            "regions": regions[:20],
            "region_count": len(regions),
        }
