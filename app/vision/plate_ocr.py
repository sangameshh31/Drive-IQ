from __future__ import annotations

import re
import time
from typing import Any

import cv2
import numpy as np

from app.vision.preprocessing import PreprocessResult, encode_image_png, load_image_bytes, preprocess_plate


# Indian plate patterns (common formats, simplified but practical)
# Examples: MH12AB1234, DL1CAB1234, KA01M1234, 22BH1234AA (BH series)
PLATE_PATTERNS = [
    re.compile(r"^[A-Z]{2}[0-9]{1,2}[A-Z]{1,3}[0-9]{4}$"),
    re.compile(r"^[0-9]{2}BH[0-9]{4}[A-Z]{1,2}$"),  # BH series
    re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z]{1,2}[0-9]{4}$"),
]


def normalize_plate_text(text: str) -> str:
    # upper, remove non-alphanum
    t = text.upper()
    t = re.sub(r"[^A-Z0-9]", "", t)
    # common OCR confusions (context-free, conservative)
    # Only apply when it helps form a plausible plate; keep simple
    return t


def _apply_char_corrections(text: str) -> str:
    """Apply position-aware-ish corrections for common OCR confusions."""
    if not text:
        return text
    t = list(text.upper())
    # If we see patterns like MH12AB1234, letters at start should be letters, etc.
    # Simple heuristic: first two should be letters
    for i in range(min(2, len(t))):
        if t[i] == "0":
            t[i] = "O"
        if t[i] == "1":
            t[i] = "I"
        if t[i] == "8":
            t[i] = "B"
        if t[i] == "5":
            t[i] = "S"
    # chars at positions 2-3 (or 2) often digits in standard format
    # last 4 usually digits
    if len(t) >= 4:
        for i in range(len(t) - 4, len(t)):
            if 0 <= i < len(t):
                if t[i] == "O":
                    t[i] = "0"
                if t[i] == "I":
                    t[i] = "1"
                if t[i] == "B":
                    t[i] = "8"
                if t[i] == "S":
                    t[i] = "5"
                if t[i] == "Z":
                    t[i] = "2"
    # positions 2,3 in common format are digits
    for i in range(2, min(4, len(t))):
        if t[i] == "O":
            t[i] = "0"
        if t[i] == "I":
            t[i] = "1"
        if t[i] == "Z":
            t[i] = "2"
    return "".join(t)


def validate_indian_plate(text: str) -> dict[str, Any]:
    t = normalize_plate_text(text)
    if not t:
        return {"is_valid": False, "normalized": t, "format": None, "reason": "No alphanumeric text detected"}
    # try raw
    for pat in PLATE_PATTERNS:
        if pat.match(t):
            fmt = "BH-series" if "BH" in t and pat.pattern.startswith("^[0-9]{2}BH") else "standard"
            return {"is_valid": True, "normalized": t, "format": fmt, "reason": "Matches common Indian plate pattern"}
    # try corrected
    corrected = _apply_char_corrections(t)
    for pat in PLATE_PATTERNS:
        if pat.match(corrected):
            fmt = "BH-series" if "BH" in corrected else "standard"
            return {
                "is_valid": True,
                "normalized": corrected,
                "format": fmt,
                "reason": "Matches after OCR character correction",
            }
    # partial/lenient check
    if 8 <= len(t) <= 11 and t[:2].isalpha():
        return {
            "is_valid": False,
            "normalized": corrected or t,
            "format": None,
            "reason": "Looks plate-like but does not match common Indian formats; verify manually",
        }
    return {
        "is_valid": False,
        "normalized": corrected or t,
        "format": None,
        "reason": "Does not match common Indian vehicle registration formats",
    }


def _easyocr_available() -> bool:
    try:
        import easyocr  # noqa: F401
    except Exception:
        return False
    return True


def _gemini_plate_text(data: bytes) -> str:
    """Read a plate with Gemini vision.

    Used where EasyOCR/PyTorch is not installed (Render free tier,
    512 MB RAM). The Gemini key stays on the backend.
    """
    from app.config import get_settings

    settings = get_settings()
    if not settings.gemini_configured:
        raise RuntimeError("Gemini OCR needs GEMINI_API_KEY configured on the backend.")
    from google import genai
    from google.genai import types

    # Normalize uploads to a bounded JPEG. This gives Gemini the correct MIME
    # type (uploads may be PNG/BMP/WEBP) and avoids sending oversized images.
    image_data = data
    mime_type = "image/jpeg"
    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGB")
            image.thumbnail((1600, 1600))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=85, optimize=True)
            image_data = buffer.getvalue()
    except Exception:
        # The caller has already decoded the image with OpenCV. If Pillow
        # cannot normalize it, preserve the original bytes and best-effort
        # MIME type rather than failing OCR outright.
        if data.startswith(b"\x89PNG"):
            mime_type = "image/png"
        elif data.startswith(b"RIFF"):
            mime_type = "image/webp"
        elif data.startswith(b"BM"):
            mime_type = "image/bmp"

    client = genai.Client(
        api_key=settings.resolved_gemini_api_key,
        http_options=types.HttpOptions(timeout=60_000),
    )
    resp = client.models.generate_content(
        model=settings.gemini_model or "gemini-flash-latest",
        contents=[
            types.Part.from_bytes(data=image_data, mime_type=mime_type),
            "Read the vehicle number plate in this image. Reply with only "
            "the plate characters, uppercase, no spaces or punctuation. "
            "If no plate is visible, reply with exactly: NONE",
        ],
    )
    text = normalize_plate_text(getattr(resp, "text", "") or "")
    return "" if text == "NONE" else text


class PlateOCR:
    def __init__(self) -> None:
        self._reader = None

    def _get_reader(self):
        if self._reader is None:
            import easyocr  # lazy import

            # English is sufficient for Indian plates
            self._reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        return self._reader

    def _ocr_image(self, image: np.ndarray) -> list[dict[str, Any]]:
        reader = self._get_reader()
        # easyocr expects RGB or grayscale
        if len(image.shape) == 3:
            img_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        else:
            img_rgb = image
        results = reader.readtext(img_rgb, detail=1, paragraph=False, allowlist="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
        parsed = []
        for bbox, text, conf in results:
            parsed.append({"text": text, "confidence": float(conf), "bbox": bbox})
        return parsed

    def scan_bytes(self, data: bytes, image_name: str = "upload") -> dict[str, Any]:
        t0 = time.perf_counter()
        image = load_image_bytes(data)
        prep = preprocess_plate(image)

        candidates: list[dict[str, Any]] = []
        errors: list[str] = []

        # Try OCR on multiple variants
        variants: list[tuple[str, np.ndarray]] = []
        if prep.plate_crop is not None:
            variants.append(("plate_crop", prep.plate_crop))
            # also thresholded crop
            crop_gray = cv2.cvtColor(prep.plate_crop, cv2.COLOR_BGR2GRAY)
            crop_gray = cv2.resize(crop_gray, None, fx=1.8, fy=1.8, interpolation=cv2.INTER_CUBIC)
            crop_gray = cv2.bilateralFilter(crop_gray, 11, 17, 17)
            _, crop_otsu = cv2.threshold(crop_gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            variants.append(("plate_crop_otsu", crop_otsu))
        variants.append(("threshold_full", prep.thresh))
        variants.append(("original", prep.original_bgr))

        if not _easyocr_available():
            # Deployed backend: no EasyOCR/PyTorch, use Gemini vision.
            try:
                text = _gemini_plate_text(data)
                if len(text) >= 4:
                    candidates.append(
                        {
                            "text": text,
                            # Gemini does not return a calibrated OCR
                            # confidence; 0.0 means "not reported".
                            "confidence": 0.0,
                            "source": "gemini_vision",
                            "normalized": text,
                        }
                    )
            except Exception as e:
                errors.append(f"gemini_vision: {type(e).__name__}")
            variants = []

        seen = set()
        for name, img in variants:
            try:
                results = self._ocr_image(img)
                for r in results:
                    norm = normalize_plate_text(r["text"])
                    if len(norm) < 4:
                        continue
                    key = (norm, name)
                    if key in seen:
                        continue
                    seen.add(key)
                    candidates.append({**r, "source": name, "normalized": norm})
            except Exception as e:
                errors.append(f"{name}: {type(e).__name__}")

        # choose best candidate: prefer valid plate pattern, then confidence, then length
        best = None
        best_validation = None
        best_score = -1.0
        for c in candidates:
            validation = validate_indian_plate(c["normalized"])
            score = c["confidence"]
            if validation["is_valid"]:
                score += 2.0
            # prefer lengths typical for plates
            if 8 <= len(validation["normalized"]) <= 11:
                score += 0.3
            if score > best_score:
                best_score = score
                best = c
                best_validation = validation

        # If nothing good from candidates, combine all detected text
        combined_text = ""
        combined_conf = None
        if best is None and candidates:
            # join top few by confidence
            top = sorted(candidates, key=lambda x: x["confidence"], reverse=True)[:4]
            combined_text = "".join(c["normalized"] for c in top)
            combined_conf = sum(c["confidence"] for c in top) / len(top)
            best_validation = validate_indian_plate(combined_text)
            best = {"text": combined_text, "confidence": combined_conf, "source": "combined", "normalized": combined_text}

        if best is None:
            best_validation = {"is_valid": False, "normalized": "", "format": None, "reason": "No text detected"}
            best = {"text": "", "confidence": 0.0, "source": "none", "normalized": ""}

        processing_ms = int((time.perf_counter() - t0) * 1000)

        # prepare preview images (as png bytes) - caller can decide to persist/encode
        previews = {
            "original_png": encode_image_png(prep.original_bgr),
            "processed_png": encode_image_png(prep.thresh),
        }
        if prep.plate_crop is not None:
            previews["plate_crop_png"] = encode_image_png(prep.plate_crop)

        return {
            "image_name": image_name,
            "extracted_text": best.get("text", ""),
            "normalized_plate": best_validation["normalized"],
            "is_valid_plate": best_validation["is_valid"],
            "validation": best_validation,
            "confidence": round(float(best.get("confidence", 0.0)), 4),
            "detection_method": prep.method,
            "plate_bbox": prep.plate_bbox,
            "processing_ms": processing_ms,
            "candidates": [
                {
                    "text": c.get("text"),
                    "normalized": c.get("normalized"),
                    "confidence": round(float(c.get("confidence", 0.0)), 4),
                    "source": c.get("source"),
                }
                for c in sorted(candidates, key=lambda x: x["confidence"], reverse=True)[:10]
            ],
            "errors": errors,
            "previews": previews,
            "notes": "OCR results can be inaccurate. Verify the plate manually. No government/owner lookup is performed.",
        }
