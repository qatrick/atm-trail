#!/usr/bin/env python3
"""Run all HK master seed importers in recommended order."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [
    "init_hk_db.py",
    "import_hk_gsheet_alltime.py",  # strongest ids first
    "import_hk_gsheet_sub3.py",
    "import_hk_hkrun_public.py",
]


def main() -> None:
    for name in SCRIPTS:
        path = ROOT / "scripts" / name
        print(f"\n=== {name} ===", flush=True)
        subprocess.run([sys.executable, str(path)], check=True)

    # final summary
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "scripts"))
    from app.hk_db import connect
    from hk_identity import summarize

    with connect() as conn:
        summary = summarize(conn)
    out = ROOT / "data" / "hk_runners_summary.json"
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
