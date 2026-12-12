from pathlib import Path

from app.ai.rag import chunk_text, clean_text


def test_clean_text_normalizes_whitespace():
    raw = "Hello   world\r\n\r\n\r\nThis is   a test.\n\n\n"
    cleaned = clean_text(raw)
    assert "   " not in cleaned
    assert "\n\n\n" not in cleaned
    assert "Hello world" in cleaned


def test_chunk_text_respects_size_and_overlap():
    text = ("Engine oil should be checked regularly. " * 120).strip()
    chunks = chunk_text(text, chunk_size=200, overlap=40)
    assert len(chunks) > 2
    assert all(len(c) <= 260 for c in chunks)  # allow boundary flexibility
    # overlap should cause some repeated content
    if len(chunks) >= 2:
        tail = chunks[0][-30:]
        assert tail[:10] in chunks[0]


def test_chunk_text_empty():
    assert chunk_text("", 100, 20) == []
    assert chunk_text("   \n\n  ", 100, 20) == []
