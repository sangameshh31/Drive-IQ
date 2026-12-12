"""
Convenience launcher for DriveIQ (Windows-friendly).

Usage:
  python run.py api        # start FastAPI backend
  python run.py frontend   # start Streamlit frontend
  python run.py test       # run tests
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "api":
        return subprocess.call([sys.executable, "-m", "uvicorn", "app.main:app", "--reload", "--host", "127.0.0.1", "--port", "8000"], cwd=str(ROOT))
    if cmd == "frontend":
        return subprocess.call([sys.executable, "-m", "streamlit", "run", "frontend/app.py"], cwd=str(ROOT))
    if cmd == "test":
        return subprocess.call([sys.executable, "-m", "pytest", "-q"], cwd=str(ROOT))
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
