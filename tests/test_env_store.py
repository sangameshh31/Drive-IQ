from __future__ import annotations

from frontend import env_store


def test_env_roundtrip_and_single_key(tmp_path, monkeypatch):
    target = tmp_path / ".env"
    target.write_text("# keep this comment\nDRIVEIQ_DEMO_MODE=true\n", encoding="utf-8")
    monkeypatch.setattr(env_store, "ENV_PATH", target)

    env_store.set_env_value("GEMINI_API_KEY", "first-key-value")
    assert env_store.read_env_value("GEMINI_API_KEY") == "first-key-value"

    env_store.set_env_value("GEMINI_API_KEY", "second-key-value")
    text = target.read_text(encoding="utf-8")
    assert text.count("GEMINI_API_KEY=") == 1
    assert "second-key-value" in text
    assert "first-key-value" not in text
    assert "# keep this comment" in text
    assert "DRIVEIQ_DEMO_MODE=true" in text


def test_mask_key_never_reveals_middle(tmp_path, monkeypatch):
    monkeypatch.setattr(env_store, "ENV_PATH", tmp_path / ".env")
    assert env_store.mask_key("abcdefghijklmnop") == "abcd********mnop"
    assert env_store.mask_key("short") == "*****"
    assert env_store.mask_key("") == ""
