"""Comparing two texts of a chapter: what changed, and whether a number did."""

import difflib
import re
from collections import Counter

_NUMBER = re.compile(r"(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?%?(?![\w])|(?<![\w])\.\d+")
_LIST = re.compile(r"^\s*(?:#{1,6}\s+\d+(?:\.\d+)*[.)]?|\d+(?:\.\d+)*[.)])\s", re.M)  # headings and list items are renumbered freely  # noqa: E501
_CITED = re.compile(r"(\([^()]*[^\W\d_][^()]*?)\b(?:1[5-9]|20)\d\d[a-z]?\b|(\w\s*\()(?:1[5-9]|20)\d\d[a-z]?(?=[),;:])")


def numbers(text: str) -> list[str]:
    """The figures of a text in order. List numbers and the years of citations are left out: other checks cover them."""
    text = _LIST.sub(" ", text)
    while (new := _CITED.sub(lambda m: m.group(1) or m.group(2), text)) != text:
        text = new
    return [m.replace(",", "").replace("−", "-") for m in _NUMBER.findall(text)]


def number_changes(before: str, after: str, context: str = "") -> dict | None:
    """Figures that differ. ``context`` is text whose figures may be repeated, such as the rest of the chapter."""
    a, b = numbers(before), numbers(after)
    if a == b:
        return None
    known = set(numbers(context)) | set(a)
    added = [x for x in dict.fromkeys(b) if x not in known]
    removed = [x for x, n in (Counter(a) - Counter(b)).items() if n]
    moved = not added and not removed and Counter(a) == Counter(b)
    if not (added or removed or moved):
        return None
    return {"added": added[:50], "removed": removed[:50], "reordered": moved}


def _words(a: str, b: str) -> list[dict]:
    x, y = re.findall(r"\s+|\S+", a), re.findall(r"\s+|\S+", b)
    out = []
    for op, i, j, k, n in difflib.SequenceMatcher(None, x, y, autojunk=len(x) > 2000).get_opcodes():
        if op == "equal":
            out.append({"op": "same", "text": "".join(x[i:j])})
            continue
        if i < j:
            out.append({"op": "removed", "text": "".join(x[i:j])})
        if k < n:
            out.append({"op": "added", "text": "".join(y[k:n])})
    return out


def compare(before: str, after: str) -> dict:
    """Paragraph by paragraph, with the changed words inside a paragraph."""
    split = lambda t: [p.strip() for p in re.split(r"\n\s*\n", t) if p.strip()]  # noqa: E731
    a, b, blocks = split(before), split(after), []
    for op, i, j, k, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            blocks += [{"kind": "same", "parts": [{"op": "same", "text": p}]} for p in a[i:j]]
            continue
        pairs = min(j - i, n - k)
        for x, y in zip(a[i:i + pairs], b[k:k + pairs], strict=True):
            if difflib.SequenceMatcher(None, x.split(), y.split()).quick_ratio() >= 0.3:
                blocks.append({"kind": "changed", "parts": _words(x, y)})
            else:
                blocks += [{"kind": "removed", "parts": [{"op": "removed", "text": x}]}, {"kind": "added", "parts": [{"op": "added", "text": y}]}]  # noqa: E501
        blocks += [{"kind": "removed", "parts": [{"op": "removed", "text": p}]} for p in a[i + pairs:j]]
        blocks += [{"kind": "added", "parts": [{"op": "added", "text": p}]} for p in b[k + pairs:n]]
    count = lambda kind: sum(len(p["text"].split()) for x in blocks for p in x["parts"] if p["op"] == kind)  # noqa: E731
    return {"blocks": blocks, "words_added": count("added"), "words_removed": count("removed"),
            "numbers": number_changes(before, after)}
