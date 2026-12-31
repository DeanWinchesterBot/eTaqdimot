"""Conservative stock-photo selection using provider-supplied descriptive metadata."""
import re

_STOP = set("a an the of and for in on with by to from at photo photos image images picture pictures illustration background stock design graphic concept visual abstract template presentation beautiful business professional people person office work workplace team teamwork laptop computer technology modern digital".split())

def _ordered_terms(text):
    words = re.findall(r"[a-z]+(?:-[a-z]+)?", (text or "").casefold())
    words = [{"japanese":"japan","uzbekistani":"uzbekistan","automobile":"car","automobiles":"car"}.get(w,w) for w in words]
    return list(dict.fromkeys(w[:-3] + "y" if w.endswith("ies") and len(w) > 4 else
            w[:-1] if w.endswith("s") and len(w) > 4 and not w.endswith("ss") else w
            for w in words if len(w) >= 3 and w not in _STOP))

def _terms(text):
    return set(_ordered_terms(text))

def usable_query(query):
    return isinstance(query, str) and 0 < len(query) <= 100 and len(_terms(query)) >= 2

def relevance(query, description):
    """Require two distinct meaningful matches and 60% query coverage including the first domain/entity anchor."""
    terms = _terms(query)
    if len(terms) < 2:
        return 0
    matches = terms & _terms(description)
    if _ordered_terms(query)[0] not in matches or len(matches) < 2 or len(matches) / len(terms) < .60:
        return 0
    return len(matches) / len(terms)

def best_candidates(query, candidates):
    """Rank (metadata, URL) pairs; never accept an unlabelled or weak result."""
    return [url for score, url in sorted(
        ((relevance(query, label), url) for label, url in candidates if url),
        key=lambda pair: pair[0], reverse=True) if score > 0]
