"""Subject-aware stock and documentary photo matching; never substitute unrelated scenery."""
import re
import unicodedata

_STOP = set("a an the of and for in on with by to from at photo photos image images picture pictures illustration background stock design graphic concept visual abstract template presentation beautiful business professional people person office work workplace team teamwork laptop computer technology modern digital portrait photograph historical history file jpg jpeg png".split())
_ALIASES = {"temur":"timur","japanese":"japan","uzbekistani":"uzbekistan","automobile":"car","automobiles":"car",
            "qodiriy":"qodiri","qadiri":"qodiri","kadiri":"qodiri","qadiry":"qodiri",
            "abdullah":"abdulla","toshkent":"tashkent","samarqand":"samarkand","yaponiya":"japan"}

def _ordered_terms(text):
    text = re.sub(r"\b(?:amir\s+temur|amir\s+timur|tamerlane|timur\s+lenk|temur\s+lang|тимур|тамерлан)\b", "timur", str(text or ""), flags=re.I)
    text = re.sub(r"\b(?:gur[ -]i[ -](?:mir|amir)|gur[ -]e[ -]amir|guri[ -]amir|go[ʻ‘’\']?ri[ -]amir)\b", "guramir", text, flags=re.I)
    text = re.sub(r"\b(?:bibi[ -](?:khanym|khanum|khānum|xonim|khanim))\b", "bibikhanum", text, flags=re.I)
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    words = re.findall(r"[^\W\d_]+", text, re.UNICODE)
    words = [_ALIASES.get(w,w) for w in words]
    return list(dict.fromkeys(w[:-3] + "y" if w.endswith("ies") and len(w)>4 else
            w[:-1] if w.endswith("s") and len(w)>4 and not w.endswith("ss") else w
            for w in words if len(w)>=2 and w not in _STOP))

def _terms(text): return set(_ordered_terms(text))

def usable_query(query, entity=""):
    return isinstance(query,str) and 0<len(query)<=120 and (len(_terms(query))>=2 or bool(_terms(entity)))

def matches_entity(entity, description):
    terms=_terms(entity)
    return bool(terms) and terms <= _terms(description)

def relevance(query, description, entity=""):
    terms = _terms(query)
    desc = _terms(description)
    if entity:
        anchor = _terms(entity)
        if not anchor or not anchor <= desc: return 0
        contextual = terms-anchor
        # A portrait/name-only query can match an exact named entity; a contextual
        # scene (e.g. Tokyo earthquake) must also match that distinct context.
        if contextual and len(contextual & desc)/len(contextual)<.60: return 0
        if re.search(r"\bportrait\b",query,re.I) and re.search(r"\b(statue|monument|memorial|grave|stamp|book cover)\b",description,re.I) and not re.search(r"\b(statue|monument|memorial|grave|stamp|book cover)\b",query,re.I): return 0
        return 1 + len(terms & desc)/max(1,len(terms))
    if len(terms)<2: return 0
    matches=terms & desc
    if _ordered_terms(query)[0] not in matches or len(matches)<2 or len(matches)/len(terms)<.60: return 0
    return len(matches)/len(terms)

def best_candidates(query, candidates, entity=""):
    return [url for score,url in sorted(
        ((relevance(query,label,entity),url) for label,url in candidates if url),
        key=lambda pair:pair[0],reverse=True) if score>0]

def request_for(item, topic="", index=1):
    entity = str(item.get("image_entity") or "").strip()[:90]
    query = str(item.get("image_query") or "").strip()[:100]
    # A bare personal name or named place is a meaningful introductory visual.
    if index==1 and not entity and re.fullmatch(r"[^\W\d_][\w’'ʻ-]+(?:\s+[^\W\d_][\w’'ʻ-]+){1,3}",topic or ""):
        words=topic.split()
        if all(x[0].isupper() for x in words):
            entity=topic[:90]
            query=entity+" portrait"
    if entity and not _terms(entity) <= _terms(query):
        query=f"{entity} {query}".strip()[:120]
    if not query and entity: query=entity
    if not query and index > 0:
        query = str(item.get("title") or "").strip()[:120]
    return query,entity

def query_variants(query, entity=""):
    variants=[query]
    # Preserve the concrete identity, only alternate spelling for documentary searches.
    q=re.sub(r"\bQodiriy\b","Qadiri",query,flags=re.I)
    if q!=query: variants.append(q)
    if re.search(r"\b(?:amir\s+temur|amir\s+timur|tamerlane|temur|timur)\b", query, flags=re.I):
        alternate = re.sub(r"\b(?:amir\s+temur|amir\s+timur|tamerlane|temur|timur)\b", "Timur", query, flags=re.I)
        if alternate not in variants: variants.append(alternate)
    return variants


def spaced_tasks(candidates, last, limit):
    """At most one image per pair of content slides; keep coverage across the deck.

    Prefer a named subject over a generic query within its pair. Dense slides
    are filtered by the renderer before planning; title and conclusion stay clean.
    """
    if limit <= 0:
        return []
    eligible = {task[0]: task for task in candidates}
    chosen = []
    for i in range(1, last, 2):
        pair = [eligible[j] for j in (i, i+1) if j < last and j in eligible]
        if pair:
            chosen.append(max(pair, key=lambda t: bool(t[1])))
    if len(chosen) <= limit:
        return chosen
    if limit == 1:
        return [chosen[len(chosen)//2]]
    return [chosen[round(i*(len(chosen)-1)/(limit-1))] for i in range(limit)]


def next_unfilled_task(tasks, placed, attempted):
    """Fill the largest uncovered gap first, including the tail of long decks."""
    pending = [t for t in tasks if t[0] not in placed and t[0] not in attempted]
    if not pending:
        return None
    covered = set(placed) | set(attempted)
    if not covered:
        return pending[0]
    return max(pending, key=lambda t: (min(abs(t[0]-i) for i in covered), t[0]))
