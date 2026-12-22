"""Cutting long pages without losing any of them, and checking that a sentence is on its page."""
import re


def words(text):
    """The words of a text in any alphabet, lower case, one space apart: case, markup and punctuation do not count."""
    return " ".join(re.findall(r"[^\W_]+", re.sub(r"<[^>]+>|\]\([^)]*\)", " ", text).lower()))


def on_page(sentence, page_words):
    """Whether the sentence's words are on the page, in order and as whole words. page_words comes from words().
    A sentence with no words is on no page."""
    wanted = words(sentence)
    return bool(wanted) and f" {wanted} " in f" {page_words} "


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
