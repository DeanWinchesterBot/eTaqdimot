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

## V40: independently growing corpus
- V39's 16 MiB hot index remains intact. A new compressed, persistent document database (maximum 20,000 documents **or** 160 MiB of SQLite pages, whichever fills first) accumulates licensed source content across requests. The 1 MiB SQLite page cache is not total process RAM. A temporary rollback journal can use additional disk. Query results combine normalized full-text BM25 ranking, passage coverage, canonical/duplicate filtering, and a bounded local incoming-link signal.
- No background crawl runs automatically on Fadehost. Admin-only /searchindex reports actual counts; /crawl uz 10 builds the corpus in small batches (maximum 20 attempted pages, 60-second budget, 5-minute cooldown), yielding to new slide jobs. Disable the larger corpus with RESEARCH_CORPUS=0. A separate, trusted path can be set via RESEARCH_CORPUS_PATH.
- Standalone crawler enumerates arbitrary articles in the supported open Wikimedia projects, follows verified article links, and saves unfinished batches and continuation tokens. It also supports MDN/OWID sitemap discovery. No user-supplied URLs, general web scraping, Google API, login bypass, or new AI keys.
- Zenodo CC0 scholarly descriptions were added as a separate discovery source; no full file download and no email persistence. HTTP 403 from DOAJ/Zenodo triggers one-hour cooldown; 429 is respected. Abstracts are labeled as such, not entire papers. https://about.zenodo.org/policies/
- Build independently: `python tools/build_search_corpus.py --db /path/to/etaqdimot_web_corpus_v40.sqlite3 crawl --languages uz,ru,en --pages 30`. Repeat to continue, with a separate worker or during maintenance. `site developer.mozilla.org --pages 20` crawls the sitemap independently. `search "topic" --lang uz --count 3` proves whether an offline deck can be built; without count it lists sources. `stats` reports real coverage. Manual GitHub Actions workflow builds an artifact without access to bot/user data. It does not automatically publish the artifact to live.
- For enhanced breadth, increase crawler scale on a dedicated indexing server and add explicitly reusable sources. This is not Google-scale coverage or an exact implementation. It does not index every website, guarantee a result for every topic, or translate a missing same-language source.

- DataCite's independent, unauthenticated DOI metadata API is also used for CC0 publication abstracts, not files. https://support.datacite.org/docs/harvesting-datacite-doi-metadata

- Long-tail Uzbek queries with at least four significant terms now try scholarly metadata early, before broad encyclopaedia retrieval. Remaining time stays available to ordinary discovery.

## V41: private-engine bridge and bot-side improvements
- A separately installable private engine can be selected with RESEARCH_PRIVATE_ENGINE=1, after the private package is installed in the bot runtime. The local V41 engine remains the default and does not need a private GitHub token or additional host. The private project contains the standalone search and passage-evidence API; the public bot does not include its new ranking implementation.
- Previously verified Commons originals (not user files, prompts, provider output or unverified photos) can be reused across restarts for seven days. Separate SQLite database at etaqdimot_verified_photos.sqlite3, max 96 entries/24 MiB image payload/32 MiB SQLite pages, whichever binds first; temporary journals additional. RESEARCH_PHOTO_CACHE=0 disables the store. No promise of new images when providers fail.
- Scoped works queries can reuse explicitly linked, exact-title work pages in the local corpus, even when source connectivity is unavailable. Stronger wrong-language exclusion and Zenodo-first scholarly discovery for Uzbek/Russian. No changes to billing, credits, live/test mode, or provider budgets.
