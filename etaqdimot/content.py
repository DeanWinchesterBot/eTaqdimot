"""Presentation content quality rules shared by all generation providers."""
import re
import unicodedata

DETAIL_RULES = """Each content slide focuses on ONE specific subtopic of the overall topic.
Use 3 distinct explanatory paragraphs in points (occasionally 4 only when necessary), each formatted "Specific heading: 1–2 complete explanatory sentences".
Aim for 65–95 words of substantive text per content slide, around 20–30 words per paragraph. For Chinese, Japanese and other scripts without spaces, use an equivalent natural amount of explanation.
Explain what the concept means, how or why it works, and its practical example, implication or limitation. Use concrete subject-specific details, not generic statements or repeated definitions.
Do not pad with filler, invent numbers, quotations or sources, or repeat the same content across slides. The final slide synthesizes the key findings and practical implications in similarly explanatory paragraphs.
Use a short takeaway only if it adds value. Plan a different, real documentary or subject-specific photo for as many content slides as possible. For a biography, use the actual person portrait on the introductory slide, then specific named places, works, buildings or artifacts actually discussed. For geography/history, name the real place, monument, person or historical artifact, not generic scenery. image_entity must be the exact proper name of the actual subject to depict (or empty for an unnamed concrete object). image_query is 2–7 specific search words, including that name and the concrete visual context if needed; preserve proper names and internationally known spellings. Never use a generic person, workplace or landscape as a substitute for a named entity. For an abstract slide choose an actual concrete example discussed, otherwise leave empty. Do not invent photos, places or names."""
EDIT_DETAIL_RULES = """For any new or changed content slide, prefer 3 detailed explanatory paragraphs with concrete examples or mechanisms, not isolated short phrases. Retain the depth and factual meaning of unchanged slides. Refresh image_entity and image_query when the subject changes. Preserve exact proper names for documentary photos, and never substitute generic stock for named entities."""

def _depth(text):
    """Script-aware measure: space-less scripts should not be judged by word count."""
    letters = [c for c in text if c.isalpha()]
    dense = sum(any(k in unicodedata.name(c, '') for k in
                    ('CJK', 'HIRAGANA', 'KATAKANA', 'THAI', 'LAO', 'KHMER', 'MYANMAR'))
                for c in letters)
    if letters and dense >= len(letters) * 0.45:
        return dense / 2.5
    return len(re.findall(r"[^\W\d_]+(?:['’ʻ-][^\W\d_]+)*", text, flags=re.UNICODE))

def explanation(point):
    head, sep, body = point.partition(':')
    return body.strip() if sep and 0 < len(head) <= 65 else point.strip()

def content_issues(slides):
    """Reject clearly thin, empty or repetitive new content, not short title slides."""
    issues = []
    seen = set()
    for i, slide in enumerate(slides[1:], 2):
        bodies = [explanation(p) for p in slide.get("points", [])]
        normalized = [" ".join(b.casefold().split()) for b in bodies if b.strip()]
        depths = [_depth(b) for b in bodies]
        if len(normalized) < 3 or len(set(normalized)) < 3 or sum(depths) < 48 or sum(d >= 12 for d in depths) < 3:
            issues.append(i)
        signature = tuple(sorted(normalized))
        if signature in seen and i not in issues:
            issues.append(i)
        seen.add(signature)
    return issues

def require_detailed(slides, count):
    if len(slides) != count:
        raise ValueError("AI requested slide count mismatch")
    issues = content_issues(slides)
    if issues:
        raise ValueError("AI content too short or repetitive on slides: " + ", ".join(map(str, issues)))
    return slides

def preserve_depth(original, proofread):
    """Do not let spelling correction shorten previously accepted explanations."""
    if len(original) != len(proofread):
        return original
    result = [proofread[0]] if original else []
    for old, new in zip(original[1:], proofread[1:]):
        before = sum(_depth(explanation(p)) for p in old["points"])
        after = sum(_depth(explanation(p)) for p in new["points"])
        result.append(new if after >= before * .9 and not content_issues([{}, new]) else old)
    return result if not content_issues(result) else original


def require_complete(slides, count):
    """Never deliver missing pages, missing headings or empty substantive pages."""
    if len(slides) != count:
        raise ValueError("AI requested slide count mismatch")
    if any(not s.get("title", "").strip() for s in slides):
        raise ValueError("AI slide title missing")
    if any(not any(explanation(p).strip() for p in s.get("points", [])) for s in slides[1:]):
        raise ValueError("AI slide content missing")
    return slides


def quality_score(slides):
    """Prefer more pages meeting the detail rule, then substantive depth."""
    return (-(len(content_issues(slides))),
            sum(min(100, sum(_depth(explanation(p)) for p in s.get("points", []))) for s in slides[1:]))


def revision_hint(slides):
    issues = content_issues(slides)
    if not issues:
        return ""
    return "\nQUALITY RETRY: Expand the explanations on slides " + ", ".join(map(str, issues)) + ". Return all requested slides, not just those pages. Keep all headings specific and explain the concepts with complete sentences."
