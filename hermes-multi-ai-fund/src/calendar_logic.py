from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any

# Minimal rule-based exchange calendar. This avoids the old bug where a
# regular weekday was treated as open even during known statutory holidays.
# Dates are ISO yyyy-mm-dd, evaluated in Asia/Shanghai by default.
DEFAULT_CLOSED_DATES = {
    "cn": {
        # 2026 元旦、春节、清明、劳动节等已公布/可推导休市窗口；后续可在 config 覆盖/追加。
        "2026-01-01", "2026-01-02",
        "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19", "2026-02-20", "2026-02-23",
        "2026-04-06",
        "2026-05-01", "2026-05-04", "2026-05-05",
        "2026-06-19",
        "2026-09-25",
        "2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06", "2026-10-07",
    },
    "hk": {
        "2026-01-01", "2026-02-17", "2026-02-18", "2026-02-19", "2026-04-03", "2026-04-06",
        "2026-04-07", "2026-05-01", "2026-05-25", "2026-06-19", "2026-07-01", "2026-09-26",
        "2026-10-01", "2026-10-19", "2026-12-25", "2026-12-26",
    },
    "us": {
        "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19",
        "2026-07-03", "2026-09-07", "2026-11-26", "2026-12-25",
    },
}


def _market_open(market: str, weekday: int, date_text: str, open_days: list[int] | None, closed_dates: dict[str, set[str]]) -> tuple[bool, str]:
    if weekday not in set(open_days or []):
        return False, "周末/非交易日"
    if date_text in closed_dates.get(market, set()):
        return False, "节假日休市"
    if market == "glb":
        # 黄金/商品类场外基金按主要申赎市场日历粗略处理；周末和中国节假日不提示开市。
        if date_text in closed_dates.get("cn", set()):
            return False, "场外申赎节假日休市"
    return True, "规则交易日"


def build_calendar_state(config: dict[str, Any]) -> dict[str, Any]:
    calendar = config.get("calendar", {})
    tz_name = calendar.get("timezone", "Asia/Shanghai")
    now = datetime.now(ZoneInfo(tz_name))
    date_text = now.date().isoformat()
    weekday = now.isoweekday()
    weekday_open = calendar.get("weekday_open") or {
        "cn": [1, 2, 3, 4, 5],
        "hk": [1, 2, 3, 4, 5],
        "us": [1, 2, 3, 4, 5],
        "glb": [1, 2, 3, 4, 5],
    }
    configured_closed = calendar.get("closed_dates", {}) or {}
    closed_dates = {m: set(v) for m, v in DEFAULT_CLOSED_DATES.items()}
    for market, dates in configured_closed.items():
        closed_dates.setdefault(market, set()).update(str(x) for x in (dates or []))
    markets = {}
    for market, open_days in weekday_open.items():
        is_open, reason = _market_open(market, weekday, date_text, open_days, closed_dates)
        markets[market] = {
            "open_today": is_open,
            "weekday": weekday,
            "date": date_text,
            "reason": reason,
        }
    any_open = any(item["open_today"] for item in markets.values()) if markets else False
    return {
        "timezone": tz_name,
        "now": now.isoformat(timespec="seconds"),
        "date": date_text,
        "weekday": weekday,
        "markets": markets,
        "any_market_open_today": any_open,
    }
