"""The one place that decides what a checker is shown for a claim."""
import re

from specialist_router import parse, text

CHARS = 2500  # measured on the 9B judge: 2500 loses 0.01 of ranking power against 4000, 1500 loses 0.03


def words(s):
    return set(re.findall(r"[a-z0-9]{3,}", s.lower()))


def select(sentence, page, limit=CHARS):
    """The passages of a page that share the most words with the sentence, rare words counting most, in page order."""
    body = parse.front_matter(page)[1]
    parts = text.chunks(body, 800)
    found = [words(p) for p in parts]
    wanted = words(sentence)
    weight = {w: 1 / (1 + sum(w in f for f in found)) for w in wanted}
    best, size = [], 0
    for i in sorted(range(len(parts)), key=lambda i: -sum(weight[w] for w in wanted & found[i])):
        if size + len(parts[i]) + 2 <= limit:
            best.append(i)
            size += len(parts[i]) + 2
    return "\n\n".join(parts[i] for i in sorted(best))
