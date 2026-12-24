"""Is AI text in the language it should be in? Plain code, because the AI checker lets this pass:
it once accepted an Amharic answer to an English question, and a Turkish word inside Amharic."""

import re
import unicodedata

from app.ingest.normalize import ETHIOPIC, detect_lang

LATIN_WORD = re.compile(r"[a-z]{4,}")  # small letters only: names and short forms (GDP) may stay


def language_of(question: str) -> str:
    """Amharic questions often hold an English name, so any Amharic letter decides."""
    return "am" if ETHIOPIC.search(question) else "en"


def language_problem(text: str, lang: str, material: str) -> str | None:
    """What is wrong, or None. Foreign words are fine when the reports themselves use them."""
    if not text:
        return None
    found = detect_lang(text, default=lang)
    if found != lang and not (lang == "am" and found == "mixed"):
        return f"written in {found}, not {lang}"
    known = material.casefold()
    for ch in text:
        if ch.isalpha() and ch not in material:
            script = unicodedata.name(ch, "?").split()[0]
            if script not in ("LATIN", "ETHIOPIC") or (lang == "en" and script == "ETHIOPIC"):
                return f"has a {script.lower()} letter"
    if lang == "am":
        for word in LATIN_WORD.findall(re.sub(r"\b[A-Z]\w*", " ", text, flags=re.ASCII)):
            if word not in known:
                return f"has the foreign word {word!r}"
    return None
