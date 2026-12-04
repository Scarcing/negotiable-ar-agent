"""Fast color/contour foreground extraction for the user's colored tangram set."""
import base64
import numpy as np
import cv2


def isolate_pieces(encoded):
    raw = base64.b64decode(encoded, validate=True)
    image = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.shape[0] * image.shape[1] > 2_000_000:
        raise ValueError("Invalid or oversized task image")
    height, width = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    candidate = ((hsv[:, :, 1] >= 70) & (hsv[:, :, 2] >= 65)).astype(np.uint8)
    # Estimate a dominant border surface. Remove only similar pixels connected to
    # the border, so an isolated same-colored piece inside the image can survive.
    edge = max(2, min(height, width) // 30)
    border = np.zeros((height, width), dtype=bool)
    border[:edge] = True; border[-edge:] = True; border[:, :edge] = True; border[:, -edge:] = True
    pixels = image[border]
    quantized = pixels // 24
    keys = quantized[:, 0].astype(int) * 121 + quantized[:, 1].astype(int) * 11 + quantized[:, 2]
    _, inverse, counts = np.unique(keys, return_inverse=True, return_counts=True)
    dominant = np.argmax(counts)
    surface_fraction = float(counts[dominant] / len(pixels))
    if surface_fraction >= 0.18:
        reference = np.median(lab[border][inverse == dominant], axis=0)
        similar = (np.linalg.norm(lab - reference, axis=2) < 24).astype(np.uint8)
        count, labels = cv2.connectedComponents(similar, connectivity=8)
        border_labels = np.unique(labels[border & (similar > 0)])
        border_labels = border_labels[border_labels != 0]
        candidate[np.isin(labels, border_labels)] = 0
    # A depth mask can make every image edge gray while a brown tabletop remains
    # inside it. Reject broad, rectangular brown support regions independently.
    # Triangle-shaped orange pieces do not satisfy the rectangular fill test.
    wood = (((hsv[:, :, 0] >= 5) & (hsv[:, :, 0] < 28) & (hsv[:, :, 2] < 220)) & (candidate > 0)).astype(np.uint8)
    _, wood_labels, wood_stats, _ = cv2.connectedComponentsWithStats(wood, connectivity=8)
    for label in range(1, len(wood_stats)):
        _, _, w, h, area = wood_stats[label]
        if area > width * height * 0.15 and area / max(1, w * h) > 0.75:
            candidate[wood_labels == label] = 0
    kernel = np.ones((3, 3), dtype=np.uint8)
    candidate = cv2.morphologyEx(candidate, cv2.MORPH_OPEN, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, connectivity=8)
    keep = np.zeros_like(candidate)
    for label in range(1, count):
        x, y, w, h, area = stats[label]
        if area >= max(12, width * height * 0.0008) and max(w, h) / max(1, min(w, h)) < 18:
            keep[labels == label] = 1
    keep = cv2.dilate(keep, kernel, iterations=1)
    output = np.full_like(image, 46)
    output[keep > 0] = image[keep > 0]
    candidates = []
    # Color groups can separate touching differently colored pieces. These are
    # candidates, not an assertion that every physical piece has been counted.
    bands = [("red", 0, 12), ("orange", 12, 25), ("yellow", 25, 38), ("green", 38, 85),
             ("cyan", 85, 100), ("blue", 100, 135), ("purple", 135, 171), ("red", 171, 180)]
    for color, low, high in bands:
        mask = (((hsv[:, :, 0] >= low) & (hsv[:, :, 0] < high)) & (keep > 0)).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), dtype=np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < max(15, width * height * 0.0015, np.count_nonzero(keep) * 0.025): continue
            x, y, w, h = cv2.boundingRect(contour)
            perimeter = cv2.arcLength(contour, True)
            polygon = cv2.approxPolyDP(contour, max(1.5, perimeter * 0.025), True)
            shape = "triangle" if len(polygon) == 3 else "quadrilateral" if len(polygon) == 4 else "uncertain polygon"
            candidates.append({"color": color, "shape": shape, "x": round(x / width, 3), "y": round(y / height, 3),
                               "width": round(w / width, 3), "height": round(h / height, 3), "areaFraction": round(area / (width * height), 4),
                               "vertices": [[round(float(point[0][0]) / width, 3), round(float(point[0][1]) / height, 3)] for point in polygon]})
    candidates.sort(key=lambda item: -item["areaFraction"])
    success, jpeg = cv2.imencode(".jpg", output, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not success: raise RuntimeError("Could not encode isolated task image")
    return base64.b64encode(jpeg).decode(), {"mode": "colored_piece_segmentation", "retainedFraction": round(float(keep.mean()), 4), "candidates": candidates[:12]}
