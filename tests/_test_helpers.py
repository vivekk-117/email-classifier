from __future__ import annotations

import os
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
for sub in ("pipeline_worker", "dashboard", "scripts"):
    path_str = str(ROOT / sub)
    if path_str not in sys.path:
        sys.path.insert(0, path_str)


def ensure_optional_stubs() -> None:
    """Install lightweight module stubs when optional C/runtime deps aren't installed locally."""
    if "psycopg2" not in sys.modules:
        psycopg2_mod = types.ModuleType("psycopg2")
        extras_mod = types.ModuleType("psycopg2.extras")
        extras_mod.register_uuid = MagicMock()
        psycopg2_mod.extras = extras_mod
        psycopg2_mod.connect = MagicMock()
        psycopg2_mod.extensions = types.SimpleNamespace(connection=object)
        sys.modules["psycopg2"] = psycopg2_mod
        sys.modules["psycopg2.extras"] = extras_mod

    if "pdfplumber" not in sys.modules:
        pdfplumber_mod = types.ModuleType("pdfplumber")
        pdfplumber_mod.open = MagicMock()
        sys.modules["pdfplumber"] = pdfplumber_mod


ensure_optional_stubs()
os.environ.setdefault("GROQ_API_KEY", "")
