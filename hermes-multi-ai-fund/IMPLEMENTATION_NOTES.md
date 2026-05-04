# V1 implementation notes

## Why the desktop HTML article was NOT reused directly
The desktop HTML is a saved article page, not a source repository.
It references conceptual files like:
- scripts/data_converter.py
- scripts/qlib_to_ssquant.py
- scripts/monitor_runner.py

But those files are not present locally.
So reusing the article literally would be building on phantom structure.

## Chosen pivot
Built a custom project skeleton focused on the real user goal:
- Alipay off-exchange US-related fund reminders
- 20-30 day horizon
- multiple AI analysts + one summarizer
- trading-day-only reminders
- four fixed daily reminder windows

## Immediate next milestone
1. choose actual tracked funds
2. choose data source
3. wire API configs
4. generate first real reminder draft
