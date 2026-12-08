"""Stage 6: facts from metadata, rules and two unlike extractors that must agree."""
import re

LICENCES = (("apache", r"apache"), ("mit", r"\bmit\b"), ("agpl", r"agpl|affero"), ("lgpl", r"lgpl"), ("gpl", r"gpl"), ("bsd", r"bsd"),
            ("cc-by-nc", r"cc.?by.?nc"), ("cc-by", r"cc.?by"), ("openrail", r"openrail"), ("llama", r"llama"), ("gemma", r"gemma"))


def normal(value):
    text = str(value or "").lower()
    for name, pattern in LICENCES:
        if re.search(pattern, text):
            return name
    return re.sub(r"[^a-z0-9.]", "", text) or None


def agree(first, second, page):
    """The first extractor's value, only if the second says the same and the page contains it word for word."""
    if not first or not second or normal(first) != normal(second):
        return None
    return first if re.sub(r"\s+", " ", str(first)).lower() in re.sub(r"\s+", " ", page).lower() else None


def billions(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s*([KMB])\b", str(text or ""), re.I)
    return round(float(m.group(1)) * {"k": 1e-6, "m": 1e-3, "b": 1}[m.group(2).lower()], 6) if m else None


def footprint(params_billions):
    """GB of memory at 4-bit: about 0.6 bytes a parameter plus half a gigabyte of working memory. An estimate."""
    return None if params_billions is None else round(params_billions * 0.6 + 0.5, 2)


LOW_BIT = re.compile(r"1[- ]?bit|2[- ]?bit|1\.58|ternary|binary", re.I)


def estimate(entry, params):
    """A footprint only where nothing is recorded and the 4-bit formula applies: one size, ordinary weights."""
    said = f"{entry.get('name', '')} {entry.get('params', '')}"
    sizes = set(re.findall(r"(\d+(?:\.\d+)?)\s*([MB])\b", str(entry.get("params") or ""), re.I))
    if isinstance(entry.get("footprint_gb"), (int, float)) or LOW_BIT.search(said) or len(sizes) > 1:
        return None
    return footprint(billions(params))
