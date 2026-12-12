# Contributing to DriveIQ

Thanks for your interest in improving DriveIQ.

## Development Setup (Windows)

1. Create/activate a virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Copy env file:
   ```powershell
   Copy-Item .env.example .env
   ```
4. Run backend:
   ```powershell
   python -m uvicorn app.main:app --reload
   ```
5. Run frontend:
   ```powershell
   streamlit run frontend/app.py
   ```

## Code Style

- Keep modules small and focused.
- Prefer explicit names and type hints.
- Add docstrings for non-obvious logic.
- Handle errors with clear messages (no silent failures).
- Do not hardcode secrets.

## Tests

Run tests before submitting changes:

```powershell
python -m pytest -q
```

If you add a feature, add/adjust tests when practical (unit tests for logic, API tests for endpoints).

## Pull Request Guidelines

- Describe the problem and solution clearly.
- Note any new env vars or dependencies.
- Include screenshots for UI changes.
- Do not commit `.env`, local DBs, vector indexes, or uploaded manuals.

## Safety / Honesty Rules

- Do not claim real vehicle connectivity unless implemented.
- Do not claim OCR/AI accuracy without measured evidence.
- Keep safety-critical messaging clear (diagnostics are simulated/informational).
