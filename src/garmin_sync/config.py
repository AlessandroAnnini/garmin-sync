"""
Environment and configuration management.

Loads configuration from:
1. Project .env file (if present)
2. Hermes global .env (if present, as fallback)
3. OS environment variables (always highest priority via python-dotenv override=False)

All config is exposed as module-level constants.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load project .env first (next to pyproject.toml or CWD)
_project_env = Path(__file__).resolve().parent.parent.parent / ".env"
if _project_env.exists():
    load_dotenv(_project_env, override=False)

# Load Hermes global .env as fallback
_hermes_home = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
_hermes_env = _hermes_home / ".env"
if _hermes_env.exists():
    load_dotenv(_hermes_env, override=False)

# ── Garmin credentials ──────────────────────────────────────────────
GARMIN_EMAIL: str = os.environ.get("GARMIN_EMAIL", "")
GARMIN_PASSWORD: str = os.environ.get("GARMIN_PASSWORD", "")

# ── Paths ───────────────────────────────────────────────────────────
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"

TOKEN_DIR: Path = Path(
    os.environ.get("GARMIN_TOKEN_DIR", str(_hermes_home / "garmin_tokens"))
)
DB_PATH: Path = Path(
    os.environ.get("GARMIN_DB_PATH", str(DEFAULT_DATA_DIR / "garmin.db"))
)

# ── Domain constants ────────────────────────────────────────────────
# Activity type keys that trigger a second get_activity() detail fetch.
SUP_TYPES = {"stand_up_paddleboarding", "stand_up_paddleboarding_v2"}
WALK_TYPES = {"walking"}
