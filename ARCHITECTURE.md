# eTaqdimot — modularization, phase 2.1

The production branch remains unchanged. This branch is a modular monolith: one Python process, one SQLite database, existing Telegram polling and web API.

| Module | Responsibility |
| --- | --- |
| `etaqdimot/text.py` | Unicode request parsing, language definitions, transliteration, AI response normalization |
| `etaqdimot/database.py` | SQLite schema and existing migrations; receives the active connection |
| `etaqdimot/miniapp.py` | HTTPS URL validation, Telegram initData HMAC validation, HTTP routes; receives dependencies from app |
| `etaqdimot/content.py` | Shared generation detail rules and minimum-depth validation; preserve depth after proofreading |
| `etaqdimot/images.py` | Conservative metadata-based photo relevance and candidate ranking |
| `etaqdimot/backup.py` | Consistent SQLite snapshots, schedule checks and backward-compatible ETQ1 encryption |
| `app.py` | Existing orchestration, state, handlers, generation, persistence and startup |

No new dependencies, environment variables, API routes, tables or deployment commands are required. Existing database migrations, backup and credit rules are retained. Do not expose the database in another process or run concurrent Telegram pollers against the same token.

Next: extract backups, delivery/feedback repositories, AI provider clients and presentation rendering, preserving regression tests at each step. Consider separate services and containers only after the interfaces and resource budget are established.

Phase 2.2: text-first slide quality. Newly generated content must pass depth checks; metadata-mismatched images are skipped, duplicate image bytes are omitted, and dense slides use wider text layouts. Image relevance uses descriptive metadata, not visual AI recognition.

Phase 2.3: preserve complete AI responses during bounded quality retries, choose the best complete response if no provider can improve it, and never deliver missing content pages. Progress messages are edited in place for generation, edit, ZIP and template import. Provider, rendering and delivery failures are logged by phase.
