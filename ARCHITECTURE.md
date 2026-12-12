# DriveIQ Architecture

## Overview

DriveIQ is a local two-process application:

- **FastAPI backend** (`app/`) - business logic, AI/RAG/OCR/diagnostics/evaluation, SQLite persistence, REST API.
- **Streamlit frontend** (`frontend/`) - UI that calls backend APIs over HTTP.

This separation keeps AI/data logic testable and reusable independently of the UI.

## Component Diagram (Logical)

```text
+---------------------+        HTTP/JSON        +---------------------------+
|   Streamlit UI      | <---------------------> |      FastAPI Backend      |
|  frontend/app.py    |                         |       app/main.py         |
+---------------------+                         +-------------+-------------+
                                                              |
                 +-------------------+-------------------+----+----+-------------------+
                 |                   |                   |         |                   |
           +-----v-----+       +-----v-----+       +-----v---+ +---v----+        +-----v------+
           |  AI / RAG  |       |  Vision   |       |Diagnost.| |  Eval  |        |  Storage   |
           | app/ai/*   |       | app/vision|       |app/diag | |app/eval|        | SQLite/FS  |
           +-----+------+       +-----------+       +---------+ +--------+        +-----+------+
                 |                                                                  |
      +----------+----------+                                                       |
      |          |          |                                                       |
 +----v---+ +----v----+ +---v----+                                           +------v------+
 | Gemini | |Sentence | | FAISS  |                                           | data/       |
 | API    | |Transform| | Index  |                                           | vector_store|
 +--------+ +---------+ +--------+                                           +-------------+
```

## Backend Modules

### `app/main.py`
- Creates FastAPI app, CORS, lifespan init.
- Initializes SQLite schema on startup.
- Registers routers: chat, documents, rag, ocr, diagnostics, evaluation.

### `app/config.py`
- `pydantic-settings` based config loaded from `.env`.
- Centralizes model names, paths, RAG/OCR settings.
- Exposes computed paths (`data_dir`, `manuals_dir`, `vector_dir`, `db_path`).

### `app/database/db.py`
- SQLite schema and simple helpers (`get_conn`, `fetch_one`, `fetch_all`, `log_event`).
- Tables:
  - `conversations` (chat history)
  - `documents` (uploaded manual metadata)
  - `ocr_scans` (OCR result metadata)
  - `diagnostics` (diagnostic runs)
  - `events` (latency/errors/ops for metrics)
  - `evaluation_runs` (stored evaluation summaries)

### `app/services/store.py`
- Higher-level persistence operations used by routes/AI modules.
- Keeps SQL out of route handlers.

## AI / RAG Architecture

### RAG Flow

1. **Upload PDF** (`POST /api/documents/upload`)
   - Validate extension/signature/size.
   - Save file to `data/manuals/`.
2. **Extract**
   - `app/ai/rag.py:extract_pdf_pages()` uses PyPDF to extract text per page.
3. **Clean/Chunk**
   - `clean_text()` normalizes whitespace and fixes simple line-break artifacts.
   - `chunk_text()` splits with configurable size/overlap and prefers paragraph/sentence boundaries.
   - Each chunk stores metadata: `doc_id`, `document_name`, `page_number`, `chunk_index`, `text`.
4. **Embed**
   - `app/ai/embeddings.py` loads `sentence-transformers/all-MiniLM-L6-v2` (lazy, cached).
   - Produces normalized float32 vectors.
5. **Index**
   - `app/ai/retrieval.py` stores vectors in FAISS `IndexFlatIP` (cosine similarity via normalized vectors).
   - Metadata sidecar saved as JSON (`vector_store/metadata.json`).
   - Supports add, search, delete-by-doc (rebuild), clear, persist/load.
6. **Retrieve**
   - Query is embedded and searched top-k.
   - Results include similarity score and threshold flag.
7. **Generate**
   - `app/ai/gemini.py` calls Gemini via `google-genai` SDK.
   - `app/ai/prompts.py` enforces grounded, safety-aware behavior.
   - If no relevant context: answer states knowledge base insufficiency.
8. **Respond with citations**
   - API returns answer + sources (doc/page/score/excerpt) + latency breakdown.

### Gemini Integration

- Official SDK: `from google import genai`
- Model configurable via `GEMINI_MODEL` (default `gemini-2.0-flash`).
- No hardcoded key; reads `GEMINI_API_KEY` from env.
- When key is missing/unavailable, returns a clear configuration error message (never a fake "successful Gemini" response).

## OCR / Computer Vision Pipeline

Module: `app/vision/`

1. **Input validation** (type/size) in route.
2. **Decode image** (`cv2.imdecode`).
3. **Preprocess** (`preprocessing.py`)
   - resize
   - grayscale
   - bilateral denoise
   - CLAHE contrast enhancement
   - Canny edges
   - contour detection + heuristic plate candidate scoring (aspect ratio/area)
   - crop plate region (or fallback to full image)
   - thresholded OCR input (Otsu/adaptive)
4. **OCR** (`plate_ocr.py`)
   - EasyOCR reader (English) lazily initialized.
   - Runs on multiple variants (crop, thresholded crop, full threshold, original).
5. **Post-process**
   - normalize alphanumerics
   - basic OCR confusion correction heuristics
   - validate against common Indian plate regex patterns
6. **Return**
   - normalized plate, validity, confidence, candidates, processing time, preview images (base64)

## Diagnostics Architecture

Module: `app/diagnostics/vehicle_health.py`

- Rule-based checks for each parameter against configurable thresholds.
- Outputs per-parameter: value, threshold, status, possible cause, recommendation.
- Overall status computed by max severity.
- `POST /api/diagnostics/analyze` can optionally call Gemini to explain the rule-based result.
- Safety rule: LLM does not override thresholds/statuses.

## Evaluation Architecture

Module: `app/evaluation/`

- Fixed dataset (`test_dataset.py`) with 20 vehicle-manual-style questions and expected fact keywords.
- `evaluator.py` runs retrieval + answer generation per case.
- Metrics:
  - latency (avg/median/retrieval/generation)
  - retrieval success rate
  - citation coverage
  - unsupported-answer rate
  - keyword fact-coverage proxy
- Stores run results in SQLite for dashboard display.
- Transparent limitation: keyword coverage is not factual correctness proof.

## API Design

- REST endpoints under `/api/*` plus `/health`.
- Pydantic request validation.
- FastAPI automatic OpenAPI docs (`/docs`).
- Errors returned as HTTP exceptions with detail messages.

## Privacy / Security

- Secrets via `.env` only.
- Local-only storage (SQLite + filesystem).
- OCR images not persisted by default.
- File type/size/signature validation for uploads.
- Document deletion removes DB record + local file + vectors for that doc.

## Extensibility

- Plate detector can be swapped (e.g., YOLO) behind `vision/` interface.
- Vector store can be swapped (FAISS -> other DB) behind `retrieval.py`.
- LLM provider can be abstracted behind `ai/gemini.py` interface.
- Diagnostics thresholds can be moved to config/DB for per-vehicle profiles.
