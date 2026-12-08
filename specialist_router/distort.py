"""Stage 10pre: a sentence may not be stronger than its source. Cue words, no model."""
import re

CUES = {
    "hedge": r"\b(may|might|could|possibly|probably|seems?|appears?|i think|likely|reportedly|claims?)\b",
    "negation": r"\b(not|no|never|cannot|can't|doesn't|don't|isn't|won't|without|fails? to)\b",
    "wish": r"\b(would be (great|nice|good)|wish|please add|feature request|should (add|support)|hope)\b",
    "condition": r"\b(only if|only when|unless|provided that|as long as)\b",
}
PRAISE = r"\b(praise[sd]?|love[sd]?|great|excellent|recommend(s|ed)?)\b"


def cues(text):
    return {name for name, pattern in CUES.items() if re.search(pattern, text, re.I)}


def compatible(sentence, quote):
    said, source = cues(sentence), cues(quote)
    if "wish" in source and "wish" not in said and re.search(PRAISE, sentence, re.I):
        return False
    return all(c in said for c in source & {"hedge", "negation", "condition"})
