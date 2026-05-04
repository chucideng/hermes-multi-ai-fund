from __future__ import annotations

from typing import Any

from eastmoney_client import fetch_fund_estimate, fetch_fund_history_summary, search_funds
from fred_client import fetch_fred_series
from source_manager import with_fallback


def fetch_fund_bundle(fund_code: str) -> dict[str, Any]:
    def eastmoney_primary() -> dict[str, Any]:
        return {
            "estimate": fetch_fund_estimate(fund_code),
            "history": fetch_fund_history_summary(fund_code),
        }

    def eastmoney_secondary() -> dict[str, Any]:
        return {
            "estimate": fetch_fund_estimate(fund_code),
            "history": fetch_fund_history_summary(fund_code),
        }

    return with_fallback(
        key=f"fund_bundle_{fund_code}",
        fetchers=[
            ("eastmoney_primary", eastmoney_primary),
            ("eastmoney_secondary", eastmoney_secondary),
        ],
        max_cache_age_hours=72,
    )


def fetch_candidate_fund_bundle(keyword: str) -> dict[str, Any]:
    candidates = search_funds(keyword, limit=8)
    errors: list[str] = []
    for candidate in candidates:
        code = candidate["fund_code"]
        try:
            bundle = fetch_fund_bundle(code)
            bundle["candidate"] = candidate
            return bundle
        except Exception as exc:
            errors.append(f"{code}: {exc}")
    raise RuntimeError(f"no downloadable fund matched {keyword}; tried {len(candidates)} candidates; {errors[:3]}")


def fetch_macro_bundle() -> dict[str, Any]:
    def fred_primary() -> dict[str, Any]:
        return {
            "vix": fetch_fred_series("VIXCLS"),
            "sp500": fetch_fred_series("SP500"),
            "nasdaq": fetch_fred_series("NASDAQCOM"),
        }

    def fred_secondary() -> dict[str, Any]:
        return {
            "vix": fetch_fred_series("VIXCLS", timeout=40),
            "sp500": fetch_fred_series("SP500", timeout=40),
            "nasdaq": fetch_fred_series("NASDAQCOM", timeout=40),
        }

    return with_fallback(
        key="macro_bundle",
        fetchers=[
            ("fred_primary", fred_primary),
            ("fred_secondary", fred_secondary),
        ],
        max_cache_age_hours=48,
    )
