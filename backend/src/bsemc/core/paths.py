"""Where the curated data lives (data/registry, data/private, data/eval).

Defaults to the repository's data/ folder; containers set BSEMC_DATA_DIR to the mounted copy.
"""

from pathlib import Path

from .config import get_settings

REPO_DATA = Path(__file__).resolve().parents[4] / "data"


def data_dir() -> Path:
    return get_settings().data_dir or REPO_DATA
