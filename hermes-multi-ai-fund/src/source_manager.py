from __future__ import annotations

from typing import Any, Callable

from cache_store import load_cache, save_cache


def with_fallback(key: str, fetchers: list[tuple[str, Callable[[], dict[str, Any]]]], max_cache_age_hours: int = 48) -> dict[str, Any]:
    errors: list[str] = []
    for source_name, fetcher in fetchers:
        try:
            payload = fetcher()
            payload["source"] = source_name
            payload["degraded"] = False
            save_cache(key, payload)
            return payload
        except Exception as e:
            errors.append(f"{source_name}: {e}")

    cached = load_cache(key, max_age_hours=max_cache_age_hours)
    if cached:
        payload = cached["payload"]
        payload["source"] = f"cache:{payload.get('source', 'unknown')}"
        payload["degraded"] = True
        payload["cache_used"] = True
        payload["cached_at"] = cached["cached_at"]
        payload["errors"] = errors
        return payload

    raise RuntimeError(" | ".join(errors) if errors else f"all sources failed for {key}")
