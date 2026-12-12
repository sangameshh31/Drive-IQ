# DriveIQ

**Intelligent Assistance for Every Journey.**

DriveIQ is a local, AI-powered connected vehicle intelligence platform built as a portfolio project for an AI & Machine Learning Internship context (KOVA Connected Intelligence). It combines a vehicle assistant (Gemini), a Retrieval-Augmented Generation (RAG) knowledge engine over vehicle manuals, a number-plate OCR pipeline, simulated vehicle diagnostics, and an evaluation dashboard.

> **Important:** DriveIQ is a demo/portfolio system. It does **not** connect to real vehicles, does **not** access government/owner databases, and is **not** a certified diagnostic tool.

## What This Project Demonstrates

- LLM integration with Google Gemini (official `google-genai` SDK)
- RAG pipeline: PDF ingestion -> chunking -> embeddings -> FAISS vector search -> grounded answers with citations
- Computer vision OCR pipeline (OpenCV preprocessing + EasyOCR) for vehicle number plates
- Rule-based vehicle diagnostic analysis with optional AI explanation
- FastAPI backend with documented REST endpoints
- Streamlit frontend with a professional automotive-themed UI
- Evaluation/benchmarking suite with transparent, repeatable metrics
- Privacy-conscious local data handling

## Features

1. **Overview Dashboard** - a vehicle console with Exterior/Interior diagrams whose zones reflect the latest diagnostic status, plus real metrics from stored app events (documents indexed, questions asked, latency, OCR/diagnostic counts) and quick actions.
2. **AI Vehicle Assistant** - chat UI backed by Gemini; supports RAG-grounded answers with source citations.
3. **Knowledge Center** - upload PDF manuals, index into FAISS, inspect retrieval results.
4. **Plate Recognition** - upload vehicle image, preprocess, detect plate region, OCR, validate Indian plate formats.
5. **Vehicle Diagnostics** - simulated sensor analysis using configurable thresholds, an Exterior/Interior vehicle model, and optional AI explanation.
6. **AI Evaluation** - run a fixed test suite and view measured latency/retrieval/citation/fact-coverage metrics.
7. **Settings & Data Controls** - clear chat/docs/OCR data, configuration guidance, launch checklist.
8. **Privacy Policy and Terms and Conditions** - in-app policy pages.

The interface uses a dark graphite automotive theme with a restrained blue accent, a top command bar with global search, and no fabricated metrics or reviews. Vehicle visuals are technical SVG diagrams, not AI-generated photos.

## Tech Stack

- **Backend:** Python, FastAPI, Pydantic, Uvicorn, SQLite
- **AI:** Google Gemini (`google-genai`), Sentence Transformers (`all-MiniLM-L6-v2`), FAISS
- **RAG/Docs:** PyPDF, custom chunking + metadata
- **Vision/OCR:** OpenCV, EasyOCR, Pillow, NumPy
- **Frontend:** Streamlit, Plotly, Pandas
- **Testing:** Pytest, FastAPI TestClient

## Project Structure

```text
DriveIQ/
  app/
    main.py                 # FastAPI app
    config.py               # env/config
    api/routes/             # chat, documents, rag, ocr, diagnostics, evaluation
    ai/                     # gemini client, prompts, embeddings, retrieval, rag pipeline
    vision/                 # preprocessing + plate OCR
    diagnostics/            # rule-based vehicle health analysis
    evaluation/             # metrics + test runner + dataset
    database/               # SQLite schema/helpers
    services/               # persistence helpers
    utils/                  # small utilities
  frontend/
    app.py                  # Streamlit UI
    api_client.py           # backend client
    components/ui.py        # UI helpers
    styles/main.css         # custom styling
  data/                     # local runtime data (gitignored contents)
  vector_store/             # FAISS index + metadata (gitignored contents)
  tests/                    # pytest tests
  .env.example
  requirements.txt
  run.py
  README.md
  ARCHITECTURE.md
```

## Setup (Windows)

### 1. Prerequisites
- Python 3.11+ (tested with Python 3.12)
- Internet access for first-time model downloads (Sentence Transformers / EasyOCR) when you use those features

### 2. Create and activate a virtual environment

```powershell
cd DriveIQ
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

> Note: `easyocr` and `sentence-transformers` may pull large ML dependencies (including PyTorch). First install can take a while.

### 4. Configure environment

Copy `.env.example` to `.env` and set your Gemini key:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```env
GEMINI_API_KEY=your_real_key_here
GEMINI_MODEL=gemini-2.0-flash
DRIVEIQ_DEMO_MODE=true
```

If `GEMINI_API_KEY` is missing, the app still runs, but Gemini-backed responses will return a clear configuration message (not a fake AI answer).

## Run the Application

### Start backend (FastAPI)

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/health

### Start frontend (Streamlit)

Open a second terminal (same venv activated):

```powershell
streamlit run frontend/app.py
```

Frontend: http://localhost:8501

## How to Use (Demo Flow)

1. Open **Overview** to confirm backend is online.
2. Go to **Knowledge Center** and upload a vehicle manual PDF.
3. Ask a question in **AI Vehicle Assistant** with "Use knowledge base (RAG)" enabled.
4. Check the **Sources used** panel (document + page + similarity score).
5. Try **Plate Recognition** with a vehicle plate image.
6. Run **Vehicle Diagnostics** with sample readings.
7. Open **AI Evaluation** and run the evaluation suite.

## RAG Pipeline (Implemented)

1. **Upload PDF** (`POST /api/documents/upload`)
2. **Extract text** per page (PyPDF)
3. **Clean & chunk** text with overlap and page metadata
4. **Embed chunks** using Sentence Transformers
5. **Index vectors** in FAISS (normalized vectors; inner-product similarity)
6. **Retrieve top-k** chunks for a query (`POST /api/rag/query`)
7. **Generate answer** with Gemini using retrieved context
8. **Return citations** (document name, page, similarity score)

The UI labels similarity scores as semantic closeness, not factual certainty.

## OCR Pipeline (Implemented)

1. Upload image (`POST /api/ocr/scan`)
2. Decode + resize
3. Grayscale + denoise + contrast enhancement
4. Edge detection + contour-based plate candidate detection
5. Crop + threshold (Otsu/adaptive)
6. EasyOCR text extraction
7. Normalize/validate Indian plate formats (including basic OCR correction heuristics)
8. Return extracted text, confidence, validation, and processed previews

Notes:
- OCR may fail on blurry/angled/low-light images.
- Manual crop fallback is available in the UI.
- No owner/government lookup is performed.

## Diagnostics (Simulated)

The diagnostics module uses configurable rule-based thresholds for:
- Engine temperature
- Battery voltage
- Tire pressure
- Engine RPM
- Speed (sanity range)
- Coolant level
- Oil pressure status
- Brake warning

The LLM (optional) explains the rule-based result in plain language but does **not** override safety rules/statuses.

## API Endpoints (Main)

- `GET /health`
- `POST /api/chat`
- `GET /api/chat/history`
- `DELETE /api/chat/history`
- `POST /api/documents/upload`
- `GET /api/documents`
- `DELETE /api/documents/{document_id}`
- `POST /api/documents/clear`
- `POST /api/rag/query`
- `POST /api/ocr/scan`
- `GET /api/ocr/scans`
- `POST /api/ocr/clear`
- `POST /api/diagnostics/analyze`
- `GET /api/diagnostics/history`
- `GET /api/evaluation/summary`
- `POST /api/evaluation/run`
- `GET /api/evaluation/runs`
- `GET /api/metrics`

## Testing

Run tests:

```powershell
python -m pytest -q
```

The included tests cover:
- diagnostics rule logic
- OCR normalization/validation helpers
- RAG chunking/cleaning utilities
- core API endpoints (health, chat config behavior, docs, diagnostics, OCR validation)

External calls (Gemini) are not required for tests.

## Evaluation Notes (Honest)

- The evaluation suite is **repeatable** and stores measured results locally.
- "Fact coverage" uses keyword matching as a transparent proxy, **not** proof of factual correctness.
- Retrieval success means at least one chunk passed the similarity threshold.
- If no manuals are indexed or Gemini is not configured, evaluation results will reflect that (and that is expected).

## Privacy & Security

- No hardcoded API keys
- `.env` is gitignored
- Uploaded PDFs stored locally for indexing/management (can be deleted from UI)
- OCR images are not stored permanently by default (scan metadata may be stored)
- Basic upload validation (type/size/signature checks)
- Local SQLite storage only

## Known Limitations

- No real vehicle OBD/telemetry integration (simulated diagnostics only)
- OCR accuracy depends heavily on image quality and plate visibility
- PyPDF text extraction may fail on scanned/image-only PDFs (no OCR-for-PDF pipeline included)
- Gemini responses require a valid API key and network access
- Local single-user demo architecture (no auth/rate limiting)

## Future Improvements

- Add PDF OCR fallback for scanned manuals
- Add hybrid retrieval (BM25 + vector) and reranking
- Add better plate detector (YOLO) behind the existing modular interface
- Add auth/rate limiting and deployment configs
- Add observability dashboards and tracing
- Add real vehicle telemetry adapters (only with proper integration and consent)

## Deploy (public demo)

DriveIQ runs as two services: **FastAPI backend** + **Streamlit frontend**. Deploy the backend first, then point the frontend at it.

### Option A (recommended): Render (backend) + Streamlit Community Cloud (frontend)

1. **Push the `DriveIQ/` project to GitHub** (do not commit `.env`; it is gitignored).
2. **Deploy backend on Render**
   - New > Web Service > connect the repo.
   - Render can use `render.yaml` (included) or set manually: build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
   - Environment variables: `GEMINI_API_KEY` (secret), `GEMINI_MODEL=gemini-flash-latest`, `CORS_ORIGINS=https://<your-streamlit-app>.streamlit.app`.
   - Verify: `https://<your-render-service>.onrender.com/health` returns `"status":"ok"`.
3. **Deploy frontend on Streamlit Community Cloud**
   - New app > repo > main file: `frontend/app.py`.
   - Advanced settings > Python 3.12. Add secret: `DRIVEIQ_API_BASE = "https://<your-render-service>.onrender.com"`.
   - Deploy. The frontend reads `DRIVEIQ_API_BASE` from secrets/env.

Notes:
- Free hosting may sleep and uses ephemeral disk (uploaded manuals/index may reset on restart). Re-upload the manual if needed for a demo.
- Never put `GEMINI_API_KEY` in frontend secrets/code; it belongs only in backend env vars.
- A `Dockerfile` is included for Render/Railway/Fly.io container deploys.

### Gemini connection test (no FastAPI)
```bash
python scripts/test_gemini.py
```

