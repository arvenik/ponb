import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SLANG_PATH = os.path.join(HERE, "slang.json")
_cache = None


def load_slang():
    global _cache
    if _cache is None:
        try:
            with open(SLANG_PATH, encoding="utf-8") as f:
                _cache = json.load(f)
        except Exception:
            _cache = {}
    return _cache


def _word_re(w):
    return re.compile(r"(?<![а-яёa-z0-9])" + re.escape(w) + r"(?![а-яёa-z0-9])")


def find_slang(text):
    d = load_slang()
    low = text.lower().replace("ё", "е")
    found = []
    for w, desc in d.items():
        wl = w.lower().replace("ё", "е")
        if len(wl) < 2:
            continue
        try:
            if _word_re(wl).search(low):
                found.append((w, desc))
        except re.error:
            continue
    found.sort(key=lambda x: (-len(x[0]), x[0]))
    return found


def slang_note(text, limit=12):
    found = find_slang(text)
    if not found:
        return ""
    lines = ["Словарь молодёжного сленга (используй эти значения, если они встретились в сообщении):"]
    for w, desc in found[:limit]:
        lines.append("- %s — %s" % (w, desc))
    return "\n".join(lines)


def count():
    return len(load_slang())
