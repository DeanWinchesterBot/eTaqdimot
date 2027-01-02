# eTaqdimot Own Search v39

Original implementation of public search-engine concepts: crawl, index, passage-ranking and result serving. Not a copy of Google's proprietary code, index or UI.

## New
- Local SQLite FTS5/BM25 with ordered tokens, query coverage, title phrase, bounded BM25, weak retrieval-date freshness signal and exact text deduplication. Does not invent facts or translate text.
- Persistent discovery frontier (up to 1,600 URLs), discovery via links and registered same-origin XML/XML.gz sitemaps. Robots rules, wildcard exclusions, source headers, restricted hosts, bounded downloads and per-host cooldowns.
- Registered sources: Wikimedia revisions, MDN, Our World in Data original explicitly licensed article prose, Europe PMC licensed full articles, DOAJ CC0 abstract metadata in Uzbek, Russian and English. An abstract is not a full article; notes identify the distinction.
- Exact, unambiguous same-language Wikidata aliases/sitelinks supplement ordinary discovery. No guessed substitutions.
- Reuse candidate image filenames from indexed captions; the existing documentary image license check still runs before downloading.

## Limits and configuration
- Reuses the v38 index database next to DB_PATH. At most 128 documents, 4 MB stored source corpus, 16 MiB SQLite page cap excluding temporary journal, 30-day expiry. Small bounded SQLite cache. No personal data or raw search history.
- No background crawler on the bot host; discovery is demand driven. No arbitrary website URLs. Uzbek source coverage is still uneven, and sufficient licensed, relevant evidence is not guaranteed. Existing optional AI fallback/refund remains.
- RESEARCH_ENGINE=1, RESEARCH_AI_FALLBACK=0, RESEARCH_AI_IMAGES=0 enable keyless text/image research. RESEARCH_LOCAL_INDEX=1 and RESEARCH_OPEN_SOURCES=1 are enabled by default.
- Offline regression: python tools/test_search_v39.py and python tools/test_own_search.py.
- Live probe without credentials: python tools/search_probe.py "JavaScript closures" --lang en --source mdn --count 3. The test-branch workflow records live public-source results without failing the app's offline regression suite. Actual availability depends on source/network connectivity.

## Public technical references
- https://developers.google.com/search/docs/fundamentals/how-search-works
- https://developers.google.com/search/docs/ranking/ranking-systems-guide
- https://developers.google.com/search/docs/crawling-indexing/sitemaps/overview
- https://developers.google.com/crawling/docs/crawl-budget
- https://doaj.org/terms/
