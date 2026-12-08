#!/usr/bin/env python3
"""Create / migrate the HK master runner SQLite schema."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.hk_db import DB_PATH, init_db  # noqa: E402


def main() -> None:
    path = init_db()
    print(f"initialized schema -> {path}")
    if path != DB_PATH:
        print(f"(default path is {DB_PATH})")


if __name__ == "__main__":
    main()
