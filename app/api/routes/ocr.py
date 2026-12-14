from __future__ import annotations

import base64
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.database.db import log_event
from app.services.store import add_ocr_scan, clear_ocr_scans, list_ocr_scans
from app.utils.files import new_id
from app.vision.plate_ocr import PlateOCR

router = APIRouter(prefix="/api/ocr", tags=["ocr"])

_ocr: PlateOCR | None = None


def get_ocr() -> PlateOCR:
    global _ocr
    if _ocr is None:
        _ocr = PlateOCR()
    return _ocr


@router.post("/scan")
async def scan_plate(file: UploadFile = File(...)) -> dict[str, Any]:
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")
    name = file.filename
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    if ext not in {"jpg", "jpeg", "png", "bmp", "webp"}:
        raise HTTPException(status_code=400, detail="Unsupported image type. Use JPG, PNG, BMP, or WEBP.")

    data = await file.read()
    max_bytes = settings.ocr_max_image_mb * 1024 * 1024
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="Uploaded image is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail=f"Image too large. Max size is {settings.ocr_max_image_mb} MB.")

    try:
        # OCR preprocessing and the Gemini vision call are synchronous and can
        # take tens of seconds. Keep them off the event loop so Render health
        # checks continue to succeed while a scan is running.
        result = await run_in_threadpool(get_ocr().scan_bytes, data, name)
    except Exception as e:
        log_event("ocr_scan", "error", f"{type(e).__name__}: {e}")
        raise HTTPException(status_code=422, detail=f"OCR failed: {e}")

    scan_id = new_id("ocr")
    record = {
        "id": scan_id,
        "image_name": name,
        "extracted_text": result.get("extracted_text"),
        "normalized_plate": result.get("normalized_plate"),
        "is_valid_plate": 1 if result.get("is_valid_plate") else 0,
        "confidence": result.get("confidence"),
        "processing_ms": result.get("processing_ms"),
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    add_ocr_scan(record)
    log_event("ocr_scan", "success", f"Scanned {name}", latency_ms=result.get("processing_ms"), meta={"valid": result.get("is_valid_plate")})

    # encode previews as data URLs for frontend
    previews = {}
    for k, v in (result.get("previews") or {}).items():
        previews[k.replace("_png", "")] = "data:image/png;base64," + base64.b64encode(v).decode("ascii")

    return {
        "ok": True,
        "scan_id": scan_id,
        "image_name": name,
        "extracted_text": result.get("extracted_text"),
        "normalized_plate": result.get("normalized_plate"),
        "is_valid_plate": result.get("is_valid_plate"),
        "validation": result.get("validation"),
        "confidence": result.get("confidence"),
        "detection_method": result.get("detection_method"),
        "plate_bbox": result.get("plate_bbox"),
        "processing_ms": result.get("processing_ms"),
        "candidates": result.get("candidates", []),
        "errors": result.get("errors", []),
        "previews": previews,
        "notes": result.get("notes"),
    }


@router.get("/scans")
def scans(limit: int = 20):
    return {"scans": list_ocr_scans(limit=limit)}


@router.post("/clear")
def clear():
    count = clear_ocr_scans()
    log_event("ocr_clear", "success", f"Cleared {count} scans")
    return {"ok": True, "deleted": count}
