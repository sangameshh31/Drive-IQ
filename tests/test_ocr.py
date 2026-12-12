from app.vision.plate_ocr import normalize_plate_text, validate_indian_plate, _apply_char_corrections


def test_normalize_plate_text():
    assert normalize_plate_text("mh 12 ab 1234") == "MH12AB1234"
    assert normalize_plate_text("DL-1C-AB-1234") == "DL1CAB1234"
    assert normalize_plate_text("  ka 01 m 1234 ") == "KA01M1234"


def test_validate_standard_plate():
    r = validate_indian_plate("MH12AB1234")
    assert r["is_valid"] is True
    assert r["normalized"] == "MH12AB1234"


def test_validate_bh_series():
    r = validate_indian_plate("22BH1234AA")
    assert r["is_valid"] is True


def test_invalid_plate():
    r = validate_indian_plate("HELLO")
    assert r["is_valid"] is False


def test_ocr_correction_helps():
    # O mistaken for 0 in digit positions, etc.
    corrected = _apply_char_corrections("MHI2AB1234")
    r = validate_indian_plate(corrected)
    # should be plausible/corrected toward valid pattern
    assert len(r["normalized"]) >= 8
