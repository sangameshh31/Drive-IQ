from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np


@dataclass
class PreprocessResult:
    original_bgr: np.ndarray
    gray: np.ndarray
    denoised: np.ndarray
    thresh: np.ndarray
    edges: np.ndarray
    plate_crop: np.ndarray | None
    plate_bbox: tuple[int, int, int, int] | None  # x,y,w,h
    method: str


def load_image_bytes(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image. Please upload a valid JPG/PNG image.")
    return img


def resize_for_processing(image: np.ndarray, max_width: int = 1280) -> np.ndarray:
    h, w = image.shape[:2]
    if w <= max_width:
        return image
    scale = max_width / float(w)
    new_size = (max_width, int(h * scale))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


def preprocess_plate(image_bgr: np.ndarray) -> PreprocessResult:
    """Preprocess image and attempt to locate a plate-like region."""
    image = resize_for_processing(image_bgr)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    # noise reduction
    denoised = cv2.bilateralFilter(gray, 11, 17, 17)
    # contrast enhancement
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # edges for contour detection
    edges = cv2.Canny(enhanced, 30, 200)

    plate_crop = None
    plate_bbox = None
    method = "full_image_fallback"

    contours, _ = cv2.findContours(edges.copy(), cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:30]

    h_img, w_img = gray.shape[:2]
    img_area = h_img * w_img
    best_candidate = None
    best_score = -1.0

    for cnt in contours:
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        x, y, w, h = cv2.boundingRect(approx if len(approx) >= 4 else cnt)
        if w < 60 or h < 20:
            continue
        aspect = w / float(h)
        area = w * h
        area_ratio = area / float(img_area)
        # typical plate aspect ratios roughly 2 to 6; allow some slack
        if aspect < 1.5 or aspect > 7.5:
            continue
        if area_ratio < 0.005 or area_ratio > 0.6:
            continue
        # rectangularity
        rect_area = w * h
        hull_area = cv2.contourArea(cnt) or 1.0
        solidity = hull_area / rect_area
        # score: prefer plausible aspect, medium size, decent solidity
        aspect_score = 1.0 - min(abs(aspect - 4.0) / 4.0, 1.0)
        area_score = 1.0 - min(abs(area_ratio - 0.05) / 0.2, 1.0)
        score = (aspect_score * 0.5) + (area_score * 0.3) + (solidity * 0.2)
        if score > best_score:
            best_score = score
            best_candidate = (x, y, w, h)

    if best_candidate is not None:
        x, y, w, h = best_candidate
        # add padding
        pad_x = int(w * 0.06)
        pad_y = int(h * 0.15)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(w_img, x + w + pad_x)
        y2 = min(h_img, y + h + pad_y)
        plate_crop = image[y1:y2, x1:x2].copy()
        plate_bbox = (x1, y1, x2 - x1, y2 - y1)
        method = "contour_detection"

    # build threshold for OCR (on crop if available else full image)
    target = cv2.cvtColor(plate_crop, cv2.COLOR_BGR2GRAY) if plate_crop is not None else enhanced
    target = cv2.resize(target, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    target = cv2.GaussianBlur(target, (5, 5), 0)
    thresh = cv2.adaptiveThreshold(
        target, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    # also try Otsu as alternative (we'll keep one; OCR code can try both)
    _, otsu = cv2.threshold(target, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # choose the one with more mid-range content (heuristic)
    thresh = otsu if (otsu.mean() > 30 and otsu.mean() < 225) else thresh

    return PreprocessResult(
        original_bgr=image,
        gray=gray,
        denoised=enhanced,
        thresh=thresh,
        edges=edges,
        plate_crop=plate_crop,
        plate_bbox=plate_bbox,
        method=method,
    )


def encode_image_png(image: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Failed to encode image")
    return buf.tobytes()
