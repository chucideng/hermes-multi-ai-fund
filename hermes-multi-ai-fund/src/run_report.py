from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from analyzers import analyze_fund_position, analyze_vix
from calendar_logic import build_calendar_state
from data_hub import fetch_fund_bundle, fetch_macro_bundle

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = BASE_DIR / "config" / "targets.yaml"
REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


def load_config() -> dict[str, Any]:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def build_report() -> dict[str, Any]:
    config = load_config()
    calendar_state = build_calendar_state(config)
    targets = config.get("fund_targets") or config.get("funds") or []
    fund_reports = []

    for target in targets:
        try:
            bundle = fetch_fund_bundle(target["fund_code"])
            estimate = bundle["estimate"]
            history = bundle["history"]
            snapshot = {"target": target, "estimate": estimate, "history": history}
            analysis = analyze_fund_position(snapshot)
            market_state = calendar_state["markets"].get(target.get("market", "cn"), {})
            market_open_today = market_state.get("open_today", False)
            fund_reports.append(
                {
                    "target": target,
                    "market_open_today": market_open_today,
                    "market_status_reason": market_state.get("reason", "按规则判断"),
                    "estimate": estimate,
                    "history_summary": {
                        "series_len": history["series_len"],
                        "return_1m": history["return_1m"],
                        "return_3m": history["return_3m"],
                        "return_6m": history["return_6m"],
                        "return_1y": history["return_1y"],
                        "full_series": history["series"],
                        "recent_nav_60": [row["nav"] for row in history["series"][-60:]],
                    },
                    "sources": {
                        "bundle_source": bundle.get("source"),
                        "degraded": bundle.get("degraded", False),
                        "cached_at": bundle.get("cached_at"),
                        "errors": bundle.get("errors", []),
                    },
                    "analysis": analysis,
                }
            )
        except Exception as e:
            market_state = calendar_state["markets"].get(target.get("market", "cn"), {})
            fund_reports.append(
                {
                    "target": target,
                    "market_open_today": market_state.get("open_today", False),
                    "market_status_reason": market_state.get("reason", "按规则判断"),
                    "estimate": {"nav": 0, "nav_date": "--", "estimate_nav": None},
                    "history_summary": {"series_len": 0, "return_1m": None, "return_3m": None, "return_6m": None, "return_1y": None, "full_series": [{"ts": 0, "nav": 1.0}, {"ts": 1, "nav": 1.0}], "recent_nav_60": [1.0, 1.0]},
                    "sources": {"bundle_source": "unavailable", "degraded": True, "cached_at": None, "errors": [str(e)]},
                    "analysis": {"position_pct_in_60d_range": "--", "relative_low_zone": "unknown", "action": "watch", "ret20_pct": None, "drawdown_from_60d_high_pct": None},
                }
            )

    macro: dict[str, Any]
    try:
        macro_bundle = fetch_macro_bundle()
        macro = {
            "vix": analyze_vix(macro_bundle["vix"]),
            "sp500_last": macro_bundle["sp500"][-1],
            "nasdaq_last": macro_bundle["nasdaq"][-1],
            "source": macro_bundle.get("source"),
            "degraded": macro_bundle.get("degraded", False),
            "cached_at": macro_bundle.get("cached_at"),
            "errors": macro_bundle.get("errors", []),
        }
    except Exception as e:
        macro = {"warning": f"macro fetch unavailable: {e}"}

    active_reports = [x for x in fund_reports if x.get("market_open_today", True)]
    ranking_pool = active_reports or fund_reports
    priority = {"green": 0, "light_green": 1, "yellow": 2, "red": 3, "unknown": 4}
    fund_reports = sorted(
        fund_reports,
        key=lambda x: (
            x["target"].get("priority_rank", 999),
            priority.get(x["analysis"]["relative_low_zone"], 99),
            x["analysis"].get("position_pct_in_60d_range") or 999,
        ),
    )
    ranking_pool = sorted(
        ranking_pool,
        key=lambda x: (
            x["target"].get("priority_rank", 999),
            priority.get(x["analysis"]["relative_low_zone"], 99),
            x["analysis"].get("position_pct_in_60d_range") or 999,
        ),
    )

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "status": "ok",
        "calendar": calendar_state,
        "macro": macro,
        "fund_reports": fund_reports,
        "fund_lookup": {x["target"]["id"]: x for x in fund_reports},
        "summary": {
            "top_candidate_now": ranking_pool[0]["target"]["display_name"] if ranking_pool else None,
            "top_candidate_action": ranking_pool[0]["analysis"]["action"] if ranking_pool else None,
            "trading_day_only": config.get("strategy", {}).get("trading_day_only", True),
            "should_send_reminder": calendar_state["any_market_open_today"],
            "note": "This is a research/reminder output, not investment advice.",
        },
    }


def build_telegram_text(report: dict[str, Any]) -> str:
    lines = []
    lines.append("基金短周期提醒 V2")
    lines.append(f"生成时间: {report['generated_at']}")
    lines.append(f"今日有无相关市场开盘: {'有' if report['summary']['should_send_reminder'] else '无'}")
    macro_text = report['macro'].get('warning') if isinstance(report['macro'], dict) else None
    if not macro_text and isinstance(report['macro'], dict) and report['macro'].get('vix'):
        src = report['macro'].get('source', 'unknown')
        degraded = ' degraded' if report['macro'].get('degraded') else ''
        lines.append(f"VIX: {report['macro']['vix']['last']} ({report['macro']['vix']['regime']}) | source {src}{degraded}")
    elif macro_text:
        lines.append(f"宏观风控: {macro_text}")
    lines.append("")
    for item in report["fund_reports"]:
        a = item["analysis"]
        src = item.get('sources', {}).get('bundle_source', 'unknown')
        degraded = ' degraded' if item.get('sources', {}).get('degraded') else ''
        closed = '休市' if not item.get('market_open_today', True) else '开市'
        lines.append(
            f"- {item['target']['display_name']} | {closed} | 区间位置 {a['position_pct_in_60d_range']}% | 区域 {a['relative_low_zone']} | 动作 {a['action']} | source {src}{degraded}"
        )
    lines.append("")
    lines.append(f"当前优先观察: {report['summary']['top_candidate_now']}")
    return "\n".join(lines)


if __name__ == "__main__":
    report = build_report()
    json_path = REPORTS_DIR / "latest_report.json"
    txt_path = REPORTS_DIR / "latest_telegram.txt"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_path.write_text(build_telegram_text(report), encoding="utf-8")
    print(json.dumps({"json": str(json_path), "telegram": str(txt_path)}, ensure_ascii=False))
