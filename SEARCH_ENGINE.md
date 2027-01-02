# eTaqdimot Own Search v38
The keyless research mode uses a bounded, demand-driven document crawler and an independent SQLite FTS5/BM25 search index. It is not a general index of the entire web.

- Reads licensed Wikimedia revisions, crawls public MDN documentation links (respecting robots.txt), and discovers explicitly CC BY/CC BY-SA/CC0 scientific articles via Europe PMC.
- Keeps a separate database next to DB_PATH: 96 documents maximum, 2.5 MB maximum serialized source corpus, database page cap 8 MiB excluding temporary rollback journal, 30-day expiry. No user identifiers or raw search history.
- Wikimedia and Openverse documentary image discovery continues; linked image metadata is retained, image licensing is rechecked before download.
- English and Russian have additional MDN discovery; Europe PMC is English only. Uzbek mainly relies on the indexed and Wikimedia sources. No arbitrary website crawling, machine translation, background full-web crawl, or blanket guarantee of evidence for every query.
- Research requires sufficient relevant, same-language evidence before building an editable PPTX. If insufficient, the existing refund and optional AI fallback behavior remains.
- RESEARCH_ENGINE=1 enables the engine. RESEARCH_AI_FALLBACK=0 disables text-model fallback. RESEARCH_AI_IMAGES=0 disables AI image fallback. RESEARCH_LOCAL_INDEX=1 and RESEARCH_OPEN_SOURCES=1 are enabled by default.
- Run offline regression: python tools/test_own_search.py
- Run an opt-in network check: python tools/search_probe.py "urban trees and air pollution" --lang en --count 3
- Network tests may fail due to provider bans, source rates, no internet connection or insufficient licensed evidence. They are intentionally not a mandatory CI network dependency.
