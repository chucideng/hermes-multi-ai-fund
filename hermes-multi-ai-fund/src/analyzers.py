from __future__ import annotations

from typing import Any


def _pct(a: float, b: float) -> float | None:
    if b == 0:
        return None
    return (a / b - 1.0) * 100.0


def _window_value(series: list[dict[str, Any]], days_ago: int) -> float | None:
    if len(series) <= days_ago:
        return None
    return float(series[-(days_ago + 1)]["nav"])


def analyze_fund_position(snapshot: dict[str, Any]) -> dict[str, Any]:
    series = snapshot["history"]["series"]
    current = snapshot["estimate"]["estimate"] or snapshot["estimate"]["nav"]
    if current is None:
        raise ValueError(f"missing current value for {snapshot['target']['id']}")

    lookback = series[-60:] if len(series) >= 60 else series
    lows = [x["nav"] for x in lookback]
    low_60 = min(lows)
    high_60 = max(lows)
    range_span = high_60 - low_60
    position_pct = None if range_span == 0 else ((current - low_60) / range_span) * 100.0

    ma20_values = [x["nav"] for x in series[-20:]] if len(series) >= 20 else [x["nav"] for x in series]
    ma30_values = [x["nav"] for x in series[-30:]] if len(series) >= 30 else [x["nav"] for x in series]
    ma20 = sum(ma20_values) / len(ma20_values)
    ma30 = sum(ma30_values) / len(ma30_values)

    d20 = _window_value(series, 20)
    d30 = _window_value(series, 30)
    ret20 = _pct(current, d20) if d20 else None
    ret30 = _pct(current, d30) if d30 else None
    drawdown_from_60_high = _pct(current, high_60)

    if position_pct is None:
        zone = "unknown"
    elif position_pct <= 20:
        zone = "green"
    elif position_pct <= 35:
        zone = "light_green"
    elif position_pct <= 60:
        zone = "yellow"
    else:
        zone = "red"

    if zone in {"green", "light_green"} and current >= ma20:
        action = "buy_small"
    elif zone in {"green", "light_green", "yellow"}:
        action = "watch"
    else:
        action = "avoid"

    return {
        "current": round(current, 4),
        "low_60": round(low_60, 4),
        "high_60": round(high_60, 4),
        "position_pct_in_60d_range": None if position_pct is None else round(position_pct, 2),
        "ma20": round(ma20, 4),
        "ma30": round(ma30, 4),
        "ret20_pct": None if ret20 is None else round(ret20, 2),
        "ret30_pct": None if ret30 is None else round(ret30, 2),
        "drawdown_from_60d_high_pct": None if drawdown_from_60_high is None else round(drawdown_from_60_high, 2),
        "relative_low_zone": zone,
        "action": action,
    }


def analyze_vix(vix_rows: list[dict[str, Any]]) -> dict[str, Any]:
    last = vix_rows[-1]["value"]
    recent = [x["value"] for x in vix_rows[-20:]]
    avg20 = sum(recent) / len(recent)
    regime = "calm" if last < 18 else "elevated" if last < 25 else "risk_off"
    return {
        "last": round(last, 2),
        "avg20": round(avg20, 2),
        "regime": regime,
    }
