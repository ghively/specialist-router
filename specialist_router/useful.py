"""Sentences that may well be true and still do not belong in a guide. Plain rules, taken from labelled development cases."""
import re

HEARSAY = re.compile(r"\b(commenters?|users|people) (report|say|complain|note|mention)", re.I)
META = re.compile(r"\b(sources?|documents?|passages?|text) (do|does) not (contain|provide|mention|state|specify)", re.I)
RESULT = re.compile(r"\b(achieves?|outperforms?)\b.*\b(state[- ]of[- ]the[- ]art|results?|performance|methods?)\b|\bcompares?\b.*\bmethods?\b", re.I)
POINTER = re.compile(r"^(the )?(readme|card|page|documentation) (advises|recommends|suggests|says)\b", re.I)


def unfit(field, name, sentence):
    """Why this sentence should not be published under this field, or None."""
    if HEARSAY.search(sentence):
        return "reports what others said, which the page cannot support"
    if META.search(sentence) or POINTER.search(sentence):
        return "talks about the page, not the project"
    if RESULT.search(sentence):
        return "a result or comparison, not guidance"
    short = re.sub(r"\s*\(.*?\)", "", name).strip()
    if re.match(rf"(the project )?{re.escape(short)}( \([^)]*\))? is an? ", sentence, re.I):
        if field != "how_it_works" or len(sentence.split()) < len(short.split()) + 5:
            return "only says what it is"
    return None
