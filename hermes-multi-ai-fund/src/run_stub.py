from __future__ import annotations

import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = BASE_DIR / "reports"
REPORTS_DIR.mkdir(exist_ok=True)


def fake_market_snapshot() -> dict[str, Any]:
    """V1 placeholder.
    Later replace with real market data fetchers.
    """
    return {
        "timestamp": "TBD",
        "targets": {
            "nasdaq100": {"trend": "unknown", "drawdown_zone": "unknown"},
            "sp500": {"trend": "unknown", "drawdown_zone": "unknown"},
            "hang_seng_tech": {"trend": "unknown", "drawdown_zone": "unknown"},
            "csi_ai": {"trend": "unknown", "drawdown_zone": "unknown"},
            "sci_chip_growth": {"trend": "unknown", "drawdown_zone": "unknown"},
        },
    }


def build_stub_report() -> dict[str, Any]:
    snapshot = fake_market_snapshot()
    return {
        "status": "stub",
        "message": "V1 scaffold created. Real data/model execution not wired yet.",
        "snapshot": snapshot,
        "next_step": "Connect market data + multiple model APIs + scheduler",
    }


if __name__ == "__main__":
    report = build_stub_report()
    out = REPORTS_DIR / "latest_stub_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(str(out))
