from __future__ import annotations

import ast
import json
import re
import urllib.parse
import urllib.request
from typing import Any


USER_AGENT = "Mozilla/5.0 HermesAgent/1.0"


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def _extract_var(text: str, name: str) -> str | None:
    pattern = rf"var\s+{re.escape(name)}\s*=\s*(.*?);"
    m = re.search(pattern, text, re.S)
    return m.group(1).strip() if m else None


def _parse_js_value(raw: str | None) -> Any:
    if raw is None:
        return None
    raw = raw.strip()
    if raw in {"null", "undefined"}:
        return None
    if raw in {"true", "false"}:
        return raw == "true"
    if raw.startswith('"') and raw.endswith('"'):
        return json.loads(raw)
    try:
        return ast.literal_eval(raw)
    except Exception:
        return raw


def fetch_fund_estimate(fund_code: str) -> dict[str, Any]:
    text = fetch_text(f"https://fundgz.1234567.com.cn/js/{fund_code}.js")
    m = re.search(r"jsonpgz\((\{.*\})\);?", text, re.S)
    if not m:
        raise ValueError(f"unable to parse estimate for {fund_code}")
    data = json.loads(m.group(1))
    return {
        "fund_code": data.get("fundcode"),
        "name": data.get("name"),
        "nav_date": data.get("jzrq"),
        "nav": float(data.get("dwjz")) if data.get("dwjz") else None,
        "estimate": float(data.get("gsz")) if data.get("gsz") else None,
        "estimate_change_pct": float(data.get("gszzl")) if data.get("gszzl") else None,
        "estimate_time": data.get("gztime"),
    }


def fetch_fund_history_summary(fund_code: str) -> dict[str, Any]:
    text = fetch_text(f"https://fund.eastmoney.com/pingzhongdata/{fund_code}.js?v=20260430")
    name = _parse_js_value(_extract_var(text, "fS_name"))
    code = _parse_js_value(_extract_var(text, "fS_code"))
    trend_raw = _extract_var(text, "Data_netWorthTrend")
    trend = _parse_js_value(trend_raw)
    if not isinstance(trend, list) or not trend:
        raise ValueError(f"unable to parse Data_netWorthTrend for {fund_code}")
    normalized = []
    for item in trend:
        if not isinstance(item, dict):
            continue
        y = item.get("y")
        x = item.get("x")
        if y is None or x is None:
            continue
        normalized.append({"ts": int(x), "nav": float(y)})
    return {
        "fund_code": code or fund_code,
        "name": name,
        "series": normalized,
        "series_len": len(normalized),
        "return_1m": _parse_js_value(_extract_var(text, "syl_1y")),
        "return_3m": _parse_js_value(_extract_var(text, "syl_3y")),
        "return_6m": _parse_js_value(_extract_var(text, "syl_6y")),
        "return_1y": _parse_js_value(_extract_var(text, "syl_1n")),
    }


def search_funds(keyword: str, limit: int = 8) -> list[dict[str, Any]]:
    url = "https://fundsuggest.eastmoney.com/FundSearch/api/FundSearchAPI.ashx?m=1&key=" + urllib.parse.quote(keyword) + "&_=0"
    text = fetch_text(url, timeout=12)
    data = json.loads(text)
    items = []
    for item in data.get("Datas", [])[:limit]:
        base = item.get("FundBaseInfo") or {}
        code = item.get("CODE") or item.get("_id") or base.get("FCODE")
        name = item.get("NAME") or base.get("SHORTNAME")
        if not code or not name:
            continue
        items.append(
            {
                "fund_code": str(code),
                "display_name": name,
                "fund_type": base.get("FTYPE") or base.get("FUNDTYPE"),
                "match_count": item.get("MatchCount"),
            }
        )
    return items
