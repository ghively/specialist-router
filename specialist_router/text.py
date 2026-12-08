"""Cutting long pages without losing any of them."""


def pieces(paragraph, limit):
    """A paragraph longer than the limit, cut at spaces (hard if a word is longer still)."""
    while len(paragraph) > limit:
        cut = paragraph.rfind(" ", 1, limit + 1)
        cut = cut if cut > 0 else limit
        yield paragraph[:cut]
        paragraph = paragraph[cut:].lstrip()
    if paragraph:
        yield paragraph


def chunks(source, limit=1200):
    parts, current = [], ""
    for paragraph in source.split("\n\n"):
        for piece in pieces(paragraph, limit):
            if current and len(current) + len(piece) + 1 > limit:
                parts.append(current)
                current = ""
            current = f"{current}\n{piece}" if current else piece
    if current:
        parts.append(current)
    return parts or [source[:limit]]
