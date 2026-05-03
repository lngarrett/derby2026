"""Live commentary store + lookup, file-backed.

Worker on Legionary POSTs commentary every snapshot cycle. We persist each
race's latest commentary to a file under data/live_commentary/. Lookups read
from disk and ignore entries older than LIVE_TTL_S so the static fallback
in commentary.py keeps the site coherent during quiet windows.

File-backed (not in-memory) so multiple gunicorn workers see the same data.
"""
from __future__ import annotations
import json
import os
import time
from pathlib import Path

LIVE_TTL_S = 600  # 10 minutes — covers the longest scraper gap

APP_DIR = Path(__file__).resolve().parent.parent
STORE_DIR = APP_DIR / "data" / "live_commentary"
STORE_DIR.mkdir(parents=True, exist_ok=True)


def _path(date: str, race: int) -> Path:
    return STORE_DIR / f"{date}_{race:02d}.json"


def put(date: str, race: int, commentary: dict[str, str], mtp: int | None) -> None:
    p = _path(date, race)
    payload = {
        "commentary": dict(commentary),
        "ts": time.time(),
        "mtp": mtp,
    }
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload))
    os.replace(tmp, p)


def get(date: str, race: int) -> dict[str, str] | None:
    if not date or race is None:
        return None
    p = _path(date, race)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
    except Exception:
        return None
    if time.time() - data.get("ts", 0) > LIVE_TTL_S:
        try:
            p.unlink()
        except Exception:
            pass
        return None
    c = data.get("commentary")
    return dict(c) if isinstance(c, dict) else None


def stats() -> dict:
    now = time.time()
    fresh = 0
    total = 0
    for p in STORE_DIR.glob("*.json"):
        total += 1
        try:
            data = json.loads(p.read_text())
        except Exception:
            continue
        if now - data.get("ts", 0) <= LIVE_TTL_S:
            fresh += 1
    return {"live_entries": fresh, "total_entries": total}
