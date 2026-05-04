from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import requests
import yaml

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = Path(__import__('os').environ.get('HERMES_CONFIG_PATH', Path.home() / '.hermes' / 'config.yaml'))
APP_CONFIG_PATH = BASE_DIR / 'config' / 'targets.yaml'
REPORTS_DIR = BASE_DIR / 'reports'
NEWS_PATH = REPORTS_DIR / 'latest_news_analysis.json'
GLOBAL_NEWS_CACHE_PATH = REPORTS_DIR / 'global_news_daily_cache.json'
FRONTEND_MODEL_CONFIG_PATH = REPORTS_DIR / 'frontend_model_settings.json'
USER_MEMORY_PATH = REPORTS_DIR / 'user_memory_settings.json'
CHAT_DIR = REPORTS_DIR / 'fund_chats'
CHAT_DIR.mkdir(parents=True, exist_ok=True)


def _load_model_config() -> dict[str, str]:
    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding='utf-8')) or {}
    model_cfg = cfg.get('model') or {}
    providers = cfg.get('providers') or {}

    provider_name = str(model_cfg.get('provider') or 'custom').strip() or 'custom'
    provider_cfg = providers.get(provider_name) if isinstance(providers, dict) else None
    provider_cfg = provider_cfg if isinstance(provider_cfg, dict) else {}

    base_url = (
        provider_cfg.get('base_url')
        or model_cfg.get('base_url')
        or ''
    )
    api_key = provider_cfg.get('api_key') or model_cfg.get('api_key') or ''
    model = model_cfg.get('default') or provider_cfg.get('model') or ''

    return {
        'base_url': str(base_url).rstrip('/'),
        'api_key': str(api_key),
        'model': str(model),
    }



def load_user_memory_settings() -> dict[str, Any]:
    if USER_MEMORY_PATH.exists():
        try:
            return json.loads(USER_MEMORY_PATH.read_text(encoding='utf-8'))
        except Exception:
            return {}
    return {}


def save_user_memory_settings(payload: dict[str, Any]) -> dict[str, Any]:
    current = load_user_memory_settings()
    merged = {
        **current,
        **{k: v for k, v in payload.items() if k in {
            'notes', 'preferred_summary_style', 'preferred_risk_bias', 'watch_keywords',
            'global_ai_base_url', 'global_ai_model', 'remember_api', 'remember_chat',
            'remember_theme', 'remember_news_preferences', 'updated_at'
        }}
    }
    merged['updated_at'] = datetime.now().isoformat(timespec='seconds')
    USER_MEMORY_PATH.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding='utf-8')
    return merged


def load_frontend_model_settings() -> dict[str, Any]:
    defaults = {'base_url': '', 'api_key': '', 'model': '', 'ai_configs': []}
    if FRONTEND_MODEL_CONFIG_PATH.exists():
        try:
            loaded = json.loads(FRONTEND_MODEL_CONFIG_PATH.read_text(encoding='utf-8'))
            return {**defaults, **(loaded if isinstance(loaded, dict) else {})}
        except Exception:
            return defaults
    return defaults


def save_frontend_model_settings(base_url: str, api_key: str, model: str, ai_configs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    normalized_ai_configs: list[dict[str, str]] = []
    for item in ai_configs or []:
        if not isinstance(item, dict):
            continue
        normalized_ai_configs.append({
            'id': str(item.get('id', '')).strip(),
            'name': str(item.get('name', '')).strip(),
            'role': str(item.get('role', '')).strip() or 'analysis',
            'base_url': str(item.get('base_url', '')).strip(),
            'api_key': str(item.get('api_key', '')).strip(),
            'model': str(item.get('model', '')).strip(),
        })
    payload = {
        'base_url': (base_url or '').strip(),
        'api_key': (api_key or '').strip(),
        'model': (model or '').strip(),
        'ai_configs': normalized_ai_configs,
        'saved_at': datetime.now().isoformat(timespec='seconds'),
    }
    FRONTEND_MODEL_CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return {
        'base_url': payload['base_url'],
        'model': payload['model'],
        'saved_at': payload['saved_at'],
        'has_api_key': bool(payload['api_key']),
        'ai_configs': [
            {
                'id': item['id'],
                'name': item['name'],
                'role': item['role'],
                'base_url': item['base_url'],
                'model': item['model'],
                'has_api_key': bool(item['api_key']),
            }
            for item in normalized_ai_configs
        ],
    }


def _resolved_model_config() -> dict[str, str]:
    frontend = load_frontend_model_settings()
    fallback = _load_model_config()
    return {
        'base_url': (frontend.get('base_url') or fallback['base_url']).rstrip('/'),
        'api_key': frontend.get('api_key') or fallback['api_key'],
        'model': frontend.get('model') or fallback['model'],
    }


def call_llm(system_prompt: str, user_prompt: str) -> str:
    mc = _resolved_model_config()
    resp = requests.post(
        f"{mc['base_url']}/chat/completions",
        headers={'Authorization': f"Bearer {mc['api_key']}", 'Content-Type': 'application/json'},
        json={
            'model': mc['model'],
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
            'temperature': 0.4,
        },
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    return data['choices'][0]['message']['content']


def _chat_path(fund_id: str) -> Path:
    return CHAT_DIR / f"{fund_id}.json"


def load_fund_chat_history(fund_id: str) -> list[dict[str, Any]]:
    path = _chat_path(fund_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_fund_chat_message(fund_id: str, role: str, content: str) -> None:
    history = load_fund_chat_history(fund_id)
    history.append({
        'role': role,
        'content': content,
        'ts': datetime.now().isoformat(timespec='seconds'),
    })
    _chat_path(fund_id).write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding='utf-8')


def fund_chat_answer(question: str, fund: dict[str, Any], report: dict[str, Any], news: dict[str, Any] | None = None) -> str:
    payload = {
        'fund': fund,
        'report_generated_at': report.get('generated_at'),
        'macro': report.get('macro'),
        'news': news or {},
        'chat_history': load_fund_chat_history(fund['target']['id'])[-10:],
    }
    answer = call_llm(
        '你是一个基金看盘助手。只根据提供的数据回答，输出中文，直接给结论+理由+风险提示，不要空话，不要承诺收益。',
        f"用户问题：{question}\n\n当前基金与环境数据：\n{json.dumps(payload, ensure_ascii=False)}",
    )
    save_fund_chat_message(fund['target']['id'], 'user', question)
    save_fund_chat_message(fund['target']['id'], 'assistant', answer)
    return answer



def _rss_sources() -> list[dict[str, str]]:
    return [
        {'name': 'BBC Business', 'url': 'https://feeds.bbci.co.uk/news/business/rss.xml'},
        {'name': 'CNN Money', 'url': 'https://rss.cnn.com/rss/money_latest.rss'},
        {'name': 'Reuters Business', 'url': 'https://feeds.reuters.com/reuters/businessNews'},
        {'name': 'Reuters Wealth', 'url': 'https://feeds.reuters.com/news/wealth'},
        {'name': 'AP News Business', 'url': 'https://apnews.com/hub/business?output=rss'},
        {'name': 'New York Times Business', 'url': 'https://rss.nytimes.com/services/xml/rss/nyt/Business.xml'},
        {'name': 'The Guardian Business', 'url': 'https://www.theguardian.com/business/rss'},
        {'name': 'AFP/France24 Business', 'url': 'https://www.france24.com/en/business-tech/rss'},
        {'name': 'CNBC Markets', 'url': 'https://www.cnbc.com/id/100003114/device/rss/rss.html'},
        {'name': 'Jin10 Flash (candidate)', 'url': 'https://r.jina.ai/http://www.jin10.com/'},
    ]


def _strip_html(text: str) -> str:
    text = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', ' ', text, flags=re.I)
    text = re.sub(r'<[^>]+>', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def _extract_rss_items(xml: str, source_name: str, limit: int = 4) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    chunks = xml.split('<item>')[1:] or xml.split('<entry>')[1:]
    for chunk in chunks[:limit]:
        try:
            title = (chunk.split('<title>', 1)[1].split('</title>', 1)[0]
                     .replace('<![CDATA[', '').replace(']]>', '').strip())
            if '<link>' in chunk:
                link = chunk.split('<link>', 1)[1].split('</link>', 1)[0].strip()
            else:
                link = chunk.split('href="', 1)[1].split('"', 1)[0].strip()
            summary = ''
            for tag in ('description', 'summary', 'content:encoded'):
                if f'<{tag}>' in chunk:
                    summary = chunk.split(f'<{tag}>', 1)[1].split(f'</{tag}>', 1)[0]
                    break
            items.append({'source': source_name, 'title': _strip_html(title), 'link': link, 'summary': _strip_html(summary)[:500]})
        except Exception:
            continue
    return items


def _fetch_article_preview(url: str) -> str:
    try:
        html = requests.get(url, timeout=18, headers={'User-Agent': 'Mozilla/5.0'}).text
        text = _strip_html(html)
        # Keep enough context for the LLM without making generation slow.
        return text[:1800]
    except Exception:
        return ''


def build_global_news_cache(force: bool = False) -> dict[str, Any]:
    """Fetch global business/news items once per day, summarize with the Hermes model, and cache locally."""
    today = datetime.now().date().isoformat()
    if not force and GLOBAL_NEWS_CACHE_PATH.exists():
        try:
            cached = json.loads(GLOBAL_NEWS_CACHE_PATH.read_text(encoding='utf-8'))
            if cached.get('date') == today and cached.get('summary'):
                return cached
        except Exception:
            pass

    items: list[dict[str, str]] = []
    for src in _rss_sources():
        try:
            text = requests.get(src['url'], timeout=25, headers={'User-Agent': 'Mozilla/5.0'}).text
            if '<item>' in text or '<entry>' in text:
                items.extend(_extract_rss_items(text, src['name'], limit=4))
            elif src['name'].startswith('Jin10'):
                for line in [x.strip() for x in text.splitlines() if x.strip()][:8]:
                    if len(line) > 18:
                        items.append({'source': src['name'], 'title': line[:120], 'link': src['url'], 'summary': line[:240]})
        except Exception:
            continue
    # Deduplicate and cap for speed.
    dedup: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        key = (item.get('title') or '').lower()
        if key and key not in seen:
            seen.add(key)
            dedup.append(item)
    items = dedup[:24]
    for item in items[:10]:
        item['article_preview'] = _fetch_article_preview(item['link']) or item.get('summary', '')

    prompt = {
        'date': today,
        'task': '阅读这些全球新闻/财经新闻，提炼对中国基金、A股、港股、美股、黄金、科技、能源、医药、军工、消费等板块的影响。输出严格JSON。',
        'items': items,
    }
    text = call_llm(
        '你是全球新闻与基金板块映射分析助手。使用当前 Hermes 默认模型。输出严格 JSON：summary, key_events, sector_impacts, risk_flags, fund_keywords。不要 markdown。',
        json.dumps(prompt, ensure_ascii=False),
    )
    try:
        summary = json.loads(text[text.find('{'):text.rfind('}')+1])
    except Exception:
        summary = {'summary': text, 'key_events': [], 'sector_impacts': [], 'risk_flags': [], 'fund_keywords': []}
    result = {'date': today, 'generated_at': datetime.now().isoformat(timespec='seconds'), 'sources': _rss_sources(), 'items': items, 'summary': summary}
    GLOBAL_NEWS_CACHE_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def build_news_analysis(report: dict[str, Any]) -> dict[str, Any]:
    global_news = build_global_news_cache(force=False)
    items = [
        {'source': x.get('source', ''), 'title': x.get('title', ''), 'link': x.get('link', ''), 'summary': x.get('summary', '')}
        for x in global_news.get('items', [])[:18]
    ]
    prompt = {
        'funds': [
            {
                'name': x['target']['display_name'],
                'fund_id': x['target'].get('id'),
                'fund_code': x['target'].get('fund_code'),
                'market': x['target'].get('market'),
                'category': x['target'].get('category'),
                'position_pct_in_60d_range': x['analysis'].get('position_pct_in_60d_range'),
                'action': x['analysis'].get('action'),
                'ret20_pct': x['analysis'].get('ret20_pct'),
                'drawdown_from_60d_high_pct': x['analysis'].get('drawdown_from_60d_high_pct'),
            }
            for x in report.get('fund_reports', [])
        ],
        'global_news_cache': global_news.get('summary', {}),
        'headlines': items,
        'task': '结合每日全球新闻缓存和基金位置数据，给出已有基金买/卖/观察判断；除已有持仓外，再额外推荐可优选板块和基金。每个基金名称尽量匹配 funds.name，方便前端点击跳转；recommended_candidates 可为新基金。',
    }
    text = call_llm(
        '你是一个国际宏观+基金配置分析助手。根据每日全球新闻缓存、国际媒体标题和基金位置数据，输出严格 JSON，字段为 summary, suitable_to_buy, suitable_to_sell, watchlist, recommended_candidates。每个数组元素包含 name, reason；若能匹配已有基金，额外包含 fund_id；recommended_candidates 额外包含 risk_style(激进/适中/保守), horizon。禁止输出 markdown。',
        json.dumps(prompt, ensure_ascii=False),
    )
    try:
        parsed = json.loads(text[text.find('{'):text.rfind('}')+1])
    except Exception:
        parsed = {'summary': text, 'suitable_to_buy': [], 'suitable_to_sell': [], 'watchlist': [], 'recommended_candidates': []}
    parsed = enrich_recommended_candidates(report, parsed)
    result = {
        'generated_at': datetime.now().isoformat(timespec='seconds'),
        'global_news_cache_date': global_news.get('date'),
        'global_news_summary': global_news.get('summary', {}),
        'headlines': items,
        'analysis': parsed,
    }
    NEWS_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result



def enrich_recommended_candidates(report: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
    known_names = {x['target']['display_name']: x['target']['id'] for x in report.get('fund_reports', [])}
    app_cfg = yaml.safe_load(APP_CONFIG_PATH.read_text(encoding='utf-8')) if APP_CONFIG_PATH.exists() else {}
    known_cfg_names = {x.get('display_name'): x for x in app_cfg.get('funds', [])}
    for item in analysis.get('recommended_candidates', []) or []:
        name = item.get('name')
        if not name:
            continue
        if name in known_names:
            item['fund_id'] = known_names[name]
            item['status'] = 'tracked'
        else:
            cfg_item = known_cfg_names.get(name)
            if cfg_item:
                item['fund_id'] = cfg_item.get('id')
                item['status'] = 'config_only'
            else:
                item['status'] = 'candidate_only'
                item['needs_import'] = True
    return analysis

def load_news_analysis() -> dict[str, Any] | None:
    if NEWS_PATH.exists():
        return json.loads(NEWS_PATH.read_text(encoding='utf-8'))
    return None
