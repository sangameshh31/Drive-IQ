from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is importable
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use temp-friendly test settings
os.environ.setdefault("DRIVEIQ_DEMO_MODE", "true")
os.environ.setdefault("GEMINI_API_KEY", "")  # ensure no live calls in tests
