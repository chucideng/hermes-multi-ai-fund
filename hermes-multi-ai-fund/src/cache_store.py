from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


CACHE_DIR = Path(__file__).resolve().parents[1] / "cache"
CACHE_DIR.mkdir(exist_ok=True)


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.json"


def save_cache(key: str, payload: dict[str, Any]) -> None:
    wrapped = {
        "cached_at": datetime.now().isoformat(timespec="seconds"),
        "payload": payload,
    }
    _cache_path(key).write_text(json.dumps(wrapped, ensure_ascii=False, indent=2), encoding="utf-8")


def load_cache(key: str, max_age_hours: int | None = None) -> dict[str, Any] | None:
    path = _cache_path(key)
    if not path.exists():
        return None
    wrapped = json.loads(path.read_text(encoding="utf-8"))
    cached_at = datetime.fromisoformat(wrapped["cached_at"])
    if max_age_hours is not None:
        if datetime.now() - cached_at > timedelta(hours=max_age_hours):
            return None
    return wrapped
