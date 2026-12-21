"""The Tribunal: four advocates argue, three judges rule alone, the user decides."""

from __future__ import annotations

import os
from pathlib import Path

# Repository root (src/tribunal/__init__.py -> repo). Can be overridden for tests/deploys.
PROJECT_ROOT = Path(os.environ.get("TRIBUNAL_ROOT", Path(__file__).resolve().parents[2]))
CASES_DIR = PROJECT_ROOT / "case"
CONFIG_PATH = PROJECT_ROOT / "config" / "models.yaml"


def runs_dir() -> Path:
    """Directory holding run folders. `TRIBUNAL_RUNS_DIR` overrides it (tests use a temp dir)."""
    return Path(os.environ.get("TRIBUNAL_RUNS_DIR", PROJECT_ROOT / "runs"))
