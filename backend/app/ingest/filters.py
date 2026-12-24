"""Decide what never enters the database: adverts, tenders, job ads and private people.

Rules are plain and cheap on purpose. Adverts without any label still get through here;
the summary step marks those as not news.
"""

import re

ADVERT = re.compile(
    r"#?\b(advertisement|advertorial|sponsored|promotion)\b|ማስታወቂያ|#ad\b", re.IGNORECASE
)
TENDER = re.compile(
    r"\b(invitation to (bid|tender)|request for (proposals?|quotations?)|"
    r"expression of interest|vacancy announcement)\b|የጨረታ|ክፍት የሥራ|ሥራ አሁኑኑ ያግኙ",
    re.IGNORECASE,
)
# Notices about private individuals: the brief says to protect people.
PRIVATE_PERSON = re.compile(r"#?missing[ _]?person|የጠፋ ሰው|አፋልጉን", re.IGNORECASE)
PHONE_REMOVED = "[phone removed]"


def skip_reason(title: str, text: str) -> str | None:
    if PRIVATE_PERSON.search(text):
        return "private person"
    # Only look for the label at the start: news can be *about* advertising.
    if ADVERT.search(text[:40]):
        return "advert"
    if TENDER.search(title):
        return "tender or job ad"
    if PHONE_REMOVED in text:
        return "contact-number post"  # news posts do not ask readers to call; adverts do
    return None
