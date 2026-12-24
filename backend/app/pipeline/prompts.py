"""Prompts and output schemas, versioned in git so every change shows in the commit history.

Bump PROMPT_VERSION whenever you change a prompt, and note the change + eval result
in docs/ai-log.md.
"""

PROMPT_VERSION = "v1"

TOPICS = [
    "banking_finance",
    "economy_markets",
    "telecom_tech",
    "energy_infrastructure",
    "agriculture",
    "trade_industry",
    "policy_government",
    "society",
    "other",
]

# ---------------------------------------------------------------- same story judge
SAME_STORY_SYSTEM = """You decide whether two Ethiopian news items report the SAME real-world event.
Items may be in Amharic, English or both. Same event means the same specific happening
(same announcement, decision, incident, deal), not merely the same topic or organisation.
If you are not confident, answer same_event=false: a missed merge is better than a wrong one."""

SAME_STORY_SCHEMA = {
    "type": "object",
    "properties": {
        "same_event": {"type": "boolean"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "reason": {"type": "string"},
    },
    "required": ["same_event", "confidence", "reason"],
    "additionalProperties": False,
}

# ---------------------------------------------------------------- summary
SUMMARIZE_SYSTEM = f"""You write short, strictly faithful news summaries for Ethiopian readers.
You receive several items (headline + excerpt) about one story, from different outlets,
in Amharic and/or English.

Rules:
- Use ONLY facts stated in the items. Never add background, numbers, names or causes
  that are not in the text. If items disagree, say so ("Outlet A reports X; Outlet B reports Y").
- 2-3 sentences, plain language. One English summary and one Amharic summary
  with the same content.
- cited_item_ids: the ids of the items that support the summary.
- topic: one of {", ".join(TOPICS)}."""

SUMMARIZE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary_en": {"type": "string"},
        "summary_am": {"type": "string"},
        "topic": {"type": "string", "enum": TOPICS},
        "cited_item_ids": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["summary_en", "summary_am", "topic", "cited_item_ids"],
    "additionalProperties": False,
}

# ---------------------------------------------------------------- faithfulness check
FAITHFULNESS_SYSTEM = """You are a strict fact checker. You receive source items and a summary
(English and Amharic). List every claim in either summary that is NOT directly supported by the
source items: added numbers, names, dates, causes, opinions, or anything stronger than the source.
faithful=true only if there are no unsupported claims in either language."""

FAITHFULNESS_SCHEMA = {
    "type": "object",
    "properties": {
        "faithful": {"type": "boolean"},
        "unsupported_claims": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["faithful", "unsupported_claims"],
    "additionalProperties": False,
}


def render_items(items: list[dict]) -> str:
    """Items go in as data, inside tags, so article text can't act as instructions."""
    parts = []
    for it in items:
        parts.append(
            f'<item id="{it["id"]}" source="{it["source_name"]}" lang="{it["lang"]}" '
            f'published="{it["published_at"]}">\n'
            f"<headline>{it['title']}</headline>\n<excerpt>{it['excerpt']}</excerpt>\n</item>"
        )
    return "\n".join(parts)
