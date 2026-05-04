from __future__ import annotations

import csv
import io
import urllib.request
from typing import Any


USER_AGENT = "Mozilla/5.0 HermesAgent/1.0"


def fetch_fred_series(series_id: str, timeout: int = 20) -> list[dict[str, Any]]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    attempts = [timeout, timeout, max(timeout * 2, 40)]
    last_error: Exception | None = None
    for attempt_timeout in attempts:
        try:
            with urllib.request.urlopen(req, timeout=attempt_timeout) as resp:
                text = resp.read().decode("utf-8", "ignore")
            reader = csv.DictReader(io.StringIO(text))
            rows: list[dict[str, Any]] = []
            for row in reader:
                value = row.get(series_id)
                if not value or value == ".":
                    continue
                rows.append({"date": row["observation_date"], "value": float(value)})
            if rows:
                return rows
        except Exception as e:
            last_error = e
            continue
    if last_error:
        raise last_error
    return []
