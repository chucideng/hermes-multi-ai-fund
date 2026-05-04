from __future__ import annotations

import argparse
import http.server
import json
import socketserver
import threading
import time
import webbrowser
from pathlib import Path

from ai_backend import _load_model_config, build_global_news_cache, build_news_analysis, fund_chat_answer, load_fund_chat_history, load_frontend_model_settings, load_news_analysis, load_user_memory_settings, save_frontend_model_settings, save_user_memory_settings
from data_hub import fetch_candidate_fund_bundle
from eastmoney_client import search_funds
from run_report import build_report, build_telegram_text, REPORTS_DIR

PORT = 8765
HOST = "127.0.0.1"
LATEST_REPORT: dict | None = None
LATEST_RAW_REPORT: dict | None = None
LAST_REFRESH_TS: float = 0.0


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


def load_refresh_seconds() -> int:
    try:
        import yaml
        cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "targets.yaml").read_text(encoding="utf-8"))
        return int(cfg.get("strategy", {}).get("refresh_seconds", 1800))
    except Exception:
        return 1800


def build_dashboard_report(raw_report: dict) -> dict:
    report = dict(raw_report)
    try:
        news = build_news_analysis(report)
    except Exception as exc:
        news = load_news_analysis() or {"generated_at": None, "headlines": [], "analysis": {"summary": f"news unavailable: {exc}", "suitable_to_buy": [], "suitable_to_sell": [], "watchlist": [], "recommended_candidates": []}}
    report["news_analysis"] = news
    return report


def generate_outputs(no_html: bool = False, fast: bool = False) -> dict[str, str | None]:
    global LATEST_REPORT, LATEST_RAW_REPORT, LAST_REFRESH_TS
    raw_report = LATEST_RAW_REPORT if (fast and LATEST_RAW_REPORT is not None) else build_report()
    LATEST_RAW_REPORT = raw_report
    report = build_dashboard_report(raw_report)
    LATEST_REPORT = report
    LAST_REFRESH_TS = time.time()
    json_path = REPORTS_DIR / "latest_report.json"
    txt_path = REPORTS_DIR / "latest_telegram.txt"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    txt_path.write_text(build_telegram_text(report), encoding="utf-8")
    dashboard_path = None
    if not no_html:
        from dashboard_builder import build_dashboard_html
        dashboard_path = REPORTS_DIR / "dashboard.html"
        dashboard_path.write_text(build_dashboard_html(report), encoding="utf-8")
    return {"json": str(json_path), "telegram": str(txt_path), "dashboard": str(dashboard_path) if dashboard_path else None}


class AppHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REPORTS_DIR), **kwargs)

    def send_head(self):
        return super().send_head()

    def do_HEAD(self):
        return super().do_HEAD()

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith('/api/global-news'):
            from urllib.parse import parse_qs, urlparse
            force = parse_qs(urlparse(self.path).query).get('force', ['0'])[0] in ('1', 'true', 'yes')
            try:
                return self._json(build_global_news_cache(force=force))
            except Exception as exc:
                return self._json({'error': str(exc)}, 500)
        if self.path.startswith('/api/news'):
            news = load_news_analysis() or (LATEST_REPORT or {}).get('news_analysis') or {}
            return self._json(news)
        if self.path.startswith('/api/chat-history'):
            from urllib.parse import parse_qs, urlparse
            fund_id = parse_qs(urlparse(self.path).query).get('fund_id', [''])[0]
            return self._json({'history': load_fund_chat_history(fund_id) if fund_id else []})
        if self.path.startswith('/api/model-settings'):
            cfg = load_frontend_model_settings()
            return self._json({
                'base_url': cfg.get('base_url', ''),
                'model': cfg.get('model', ''),
                'has_api_key': bool(cfg.get('api_key')),
                'fallback': {
                    'base_url': (_load_model_config().get('base_url') or ''),
                    'model': (_load_model_config().get('model') or ''),
                    'has_api_key': bool(_load_model_config().get('api_key')),
                },
                'ai_configs': [
                    {
                        'id': item.get('id', ''),
                        'name': item.get('name', ''),
                        'role': item.get('role', 'analysis'),
                        'base_url': item.get('base_url', ''),
                        'model': item.get('model', ''),
                        'has_api_key': bool(item.get('api_key')),
                    }
                    for item in (cfg.get('ai_configs') or [])
                    if isinstance(item, dict)
                ],
            })
        if self.path.startswith('/api/memory-settings'):
            return self._json(load_user_memory_settings())
        if self.path.startswith('/api/status'):
            return self._json({'last_refresh_ts': LAST_REFRESH_TS, 'refresh_seconds': load_refresh_seconds()})
        if self.path.startswith('/api/search-funds'):
            from urllib.parse import parse_qs, urlparse
            keyword = parse_qs(urlparse(self.path).query).get('q', [''])[0].strip()
            limit_raw = parse_qs(urlparse(self.path).query).get('limit', ['8'])[0].strip()
            try:
                limit = max(1, min(20, int(limit_raw or '8')))
            except ValueError:
                limit = 8
            if not keyword:
                return self._json({'results': [], 'query': keyword})
            try:
                return self._json({'results': search_funds(keyword, limit=limit), 'query': keyword})
            except Exception as exc:
                return self._json({'error': str(exc), 'results': [], 'query': keyword}, 502)
        if self.path.startswith('/api/candidate-fund'):
            from urllib.parse import parse_qs, urlparse
            name = parse_qs(urlparse(self.path).query).get('name', [''])[0].strip()
            if not name:
                return self._json({'error': 'missing name'}, 400)
            try:
                bundle = fetch_candidate_fund_bundle(name)
                history = bundle.get('history') or {}
                candidate = bundle.get('candidate') or {}
                target = {
                    'id': f"candidate-{candidate.get('fund_code', '')}",
                    'fund_code': candidate.get('fund_code'),
                    'display_name': candidate.get('display_name') or name,
                    'requested_name': name,
                    'aliases': [x for x in [name, candidate.get('display_name'), candidate.get('fund_code')] if x],
                    'market': 'cn',
                    'category': 'candidate',
                    'role': 'candidate',
                    'priority_rank': 999,
                }
                return self._json({
                    'target': target,
                    'market_open_today': (LATEST_REPORT or {}).get('calendar', {}).get('markets', {}).get('cn', {}).get('open_today', False),
                    'market_status_reason': (LATEST_REPORT or {}).get('calendar', {}).get('markets', {}).get('cn', {}).get('reason', '按规则判断'),
                    'estimate': bundle.get('estimate'),
                    'history_summary': {
                        'series_len': history.get('series_len'),
                        'return_1m': history.get('return_1m'),
                        'return_3m': history.get('return_3m'),
                        'return_6m': history.get('return_6m'),
                        'return_1y': history.get('return_1y'),
                        'full_series': history.get('series') or [],
                        'recent_nav_60': [row.get('nav') for row in (history.get('series') or [])[-60:]],
                    },
                    'sources': {
                        'bundle_source': bundle.get('source'),
                        'degraded': bundle.get('degraded', False),
                        'cached_at': bundle.get('cached_at'),
                        'errors': bundle.get('errors', []),
                        'matched_keyword': name,
                    },
                    'analysis': {'position_pct_in_60d_range': '--', 'relative_low_zone': 'unknown', 'action': 'watch', 'ret20_pct': None, 'drawdown_from_60d_high_pct': None},
                    'candidate': candidate,
                })
            except Exception as exc:
                return self._json({'error': str(exc)}, 502)
        return super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/model-settings'):
            length = int(self.headers.get('Content-Length', '0'))
            payload = json.loads(self.rfile.read(length) or b'{}')
            result = save_frontend_model_settings(
                payload.get('base_url', ''),
                payload.get('api_key', ''),
                payload.get('model', ''),
                payload.get('ai_configs', []),
            )
            return self._json(result)
        if self.path.startswith('/api/memory-settings'):
            length = int(self.headers.get('Content-Length', '0'))
            payload = json.loads(self.rfile.read(length) or b'{}')
            return self._json(save_user_memory_settings(payload))
        if self.path.startswith('/api/chat'):
            length = int(self.headers.get('Content-Length', '0'))
            payload = json.loads(self.rfile.read(length) or b'{}')
            fund_id = payload.get('fund_id')
            question = (payload.get('question') or '').strip()
            report = LATEST_REPORT or build_dashboard_report(build_report())
            news = load_news_analysis() or report.get('news_analysis') or {}
            fund = report.get('fund_lookup', {}).get(fund_id)
            if not fund or not question:
                return self._json({'error': 'missing fund_id or question'}, 400)
            try:
                answer = fund_chat_answer(question, fund, report, news)
                return self._json({'answer': answer, 'history': load_fund_chat_history(fund_id)})
            except Exception as exc:
                return self._json({'answer': f'AI 暂时不可用：{exc}'}, 200)
        return self._json({'error': 'not found'}, 404)


def serve(open_browser: bool = False, refresh_seconds: int = 1800) -> None:
    # 启动时优先用已有缓存/轻量快照同步写出 dashboard.html，避免双击后页面先 404；完整刷新放后台继续跑。
    try:
        cached_report = None
        json_path = REPORTS_DIR / "latest_report.json"
        if json_path.exists():
            cached_report = json.loads(json_path.read_text(encoding="utf-8"))
        if cached_report is None:
            cached_report = build_dashboard_report(build_report())
        from dashboard_builder import build_dashboard_html
        REPORTS_DIR.mkdir(exist_ok=True)
        (REPORTS_DIR / "dashboard.html").write_text(build_dashboard_html(cached_report), encoding="utf-8")
    except Exception as exc:
        print(json.dumps({"initial_dashboard_error": str(exc)}, ensure_ascii=False), flush=True)

    def refresh_loop() -> None:
        while True:
            try:
                generate_outputs(no_html=False, fast=False)
            except Exception as exc:
                print(json.dumps({"refresh_error": str(exc)}, ensure_ascii=False), flush=True)
            time.sleep(refresh_seconds)

    threading.Thread(target=refresh_loop, daemon=True).start()
    with ReusableTCPServer((HOST, PORT), AppHandler) as httpd:
        url = f"http://127.0.0.1:{PORT}/dashboard.html"
        print(json.dumps({"serving": url, "refresh_seconds": refresh_seconds}, ensure_ascii=False), flush=True)
        if open_browser:
            threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        httpd.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Hermes multi-AI fund reminder report")
    parser.add_argument("--no-html", action="store_true", help="skip dashboard generation")
    parser.add_argument("--serve", action="store_true", help="start local web server after generating files")
    parser.add_argument("--open", action="store_true", help="open browser after starting local server")
    parser.add_argument("--refresh-seconds", type=int, default=None, help="auto-refresh interval in seconds")
    args = parser.parse_args()

    result = generate_outputs(no_html=args.no_html, fast=True)
    print(json.dumps(result, ensure_ascii=False))
    if args.serve and not args.no_html:
        serve(open_browser=args.open, refresh_seconds=args.refresh_seconds or load_refresh_seconds())


if __name__ == "__main__":
    main()
