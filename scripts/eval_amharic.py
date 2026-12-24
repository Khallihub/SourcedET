"""Can our models tell that an Amharic and an English headline report the same event?

    cd backend
    uv run python ../scripts/eval_amharic.py          # embedding model only, free
    uv run python ../scripts/eval_amharic.py --llm    # also the LLM judge and summariser (paid)

SAME pairs are one event in two languages. DIFFERENT pairs are near misses on purpose: the same
subject or organisation, but another event. The Amharic was written with AI help and still needs a
native reader's check, and 24 pairs are a smoke test, not proof: evals/ holds the tools for
labelling real items.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import runtime  # noqa: E402
from app.db import close_db, init_db, session  # noqa: E402
from app.pipeline.cluster import judge_same_story  # noqa: E402
from app.pipeline.embed import get_embedder  # noqa: E402
from app.pipeline.llm import ai_off_reason  # noqa: E402
from app.pipeline.summarize import summarize_story  # noqa: E402

SAME = [
    ("Ethiopia finalizes $1B eurobond exchange agreement",
     "ኢትዮጵያ የ1 ቢሊዮን ዶላር የዩሮ ቦንድ ልውውጥ ስምምነትን አጠናቀቀች"),
    ("Kenyan court orders resumption of asylum registration for Ethiopians",
     "የኬንያ ፍርድ ቤት የኢትዮጵያውያን የጥገኝነት ምዝገባ እንዲቀጥል አዘዘ"),
    ("Exceptional El Niño to prolong Ethiopia's drought, WMO warns",
     "ከባድ ኤልኒኖ የኢትዮጵያን ድርቅ እንደሚያራዝም የዓለም ሜትዎሮሎጂ ድርጅት አስጠነቀቀ"),
    ("Capital Market Authority licenses Pragma Capital as an investment bank",
     "ፕራግማ ካፒታል ከካፒታል ገበያ ባለሥልጣን የኢንቨስትመንት ባንክ ፈቃድ አገኘ"),
    ("Sudanese army closes border stretch with Ethiopia",
     "የሱዳን ጦር ከኢትዮጵያ ጋር ያለውን ድንበር ዘጋ"),
    ("Carrefour opens its fourth store in Addis Ababa",
     "ካርፉር ኢትዮጵያ በአዲስ አበባ አራተኛውን መደብር ስራ አስጀመረ"),
    ("Global oil prices plunge", "የዓለም ነዳጅ ዋጋ አሽቆለቆለ"),
    ("Four circus artists die in boat accident travelling from Turkey to Greece",
     "ከቱርክ ወደ ግሪክ ሲጓዙ በደረሰ የጀልባ መስመጥ አደጋ አራት የሰርከስ አርቲስቶች ሞቱ"),
    ("Tigist Assefa ranked African athlete of the year 2026",
     "ትዕግስት አሰፋ የ2026 የአፍሪካ የዓመቱ ምርጥ አትሌት ሆነች"),
    ("Fire breaks out in South Wollo zone, cause unknown",
     "በደቡብ ወሎ ዞን እሳት ተነሳ፣ ምክንያቱ አልታወቀም"),
    ("Ethiopia secures IMF sixth review deal",
     "ኢትዮጵያ ከአይኤምኤፍ ጋር የስድስተኛ ዙር ግምገማ ስምምነት ላይ ደረሰች"),
    ("Ethiopia bans social media for children under 16",
     "ኢትዮጵያ ከ16 ዓመት በታች ለሆኑ ልጆች ማኅበራዊ ሚዲያን ከለከለች"),
]
DIFFERENT = [
    ("Ethiopia finalizes $1B eurobond exchange agreement",
     "ኢትዮጵያ ከአይኤምኤፍ ጋር የስድስተኛ ዙር ግምገማ ስምምነት ላይ ደረሰች"),
    ("Kenyan court orders resumption of asylum registration for Ethiopians",
     "የፌዴራል ፍርድ ቤት አዲሱን የወንጀል ሥነ ሥርዓት ሕግ ተግባራዊ አደረገ"),
    ("Exceptional El Niño to prolong Ethiopia's drought, WMO warns",
     "በሲዳማ ክልል አርሶ አደሮች አዳዲስ ቴክኖሎጂዎችን እየተጠቀሙ ነው"),
    ("Capital Market Authority licenses Pragma Capital as an investment bank",
     "የኢትዮጵያ ንግድ ባንክ ለቡና አምራቾች ብድር አዘጋጀ"),
    ("Sudanese army closes border stretch with Ethiopia",
     "የሱዳን ጦር መሪ ለሩሲያ ፕሬዚዳንት መልእክት ላከ"),
    ("Carrefour opens its fourth store in Addis Ababa",
     "በአዲስ አበባ አዲስ ሆቴል ግንባታ ተጀመረ"),
    ("Global oil prices plunge", "የዓለም የወርቅ ዋጋ ጨመረ"),
    ("Four circus artists die in boat accident travelling from Turkey to Greece",
     "በባሕር ዳር በጣና ሐይቅ የጀልባ ውድድር ተካሄደ"),
    ("Tigist Assefa ranked African athlete of the year 2026",
     "የኢትዮጵያ ብሔራዊ የእግር ኳስ ቡድን አዲስ አሰልጣኝ ሾመ"),
    ("Fire breaks out in South Wollo zone, cause unknown",
     "በደቡብ ወሎ ዞን አዲስ ሆስፒታል ተመረቀ"),
    ("Ethiopia secures IMF sixth review deal",
     "የዓለም ባንክ ለኢትዮጵያ የመንገድ ፕሮጀክት ብድር አጸደቀ"),
    ("Ethiopia bans social media for children under 16",
     "ኢትዮ ቴሌኮም አዲስ የኢንተርኔት ጥቅል ይፋ አደረገ"),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--llm", action="store_true", help="also run the LLM steps (costs money)")
    use_llm = ap.parse_args().llm
    init_db()
    s, emb = runtime.load(), get_embedder()
    if use_llm and (reason := ai_off_reason()):
        raise SystemExit(f"AI is off: {reason}")

    pairs = [(en, am, True) for en, am in SAME] + [(en, am, False) for en, am in DIFFERENT]
    en = emb.embed([p[0] for p in pairs], ["en"] * len(pairs))
    am = emb.embed([p[1] for p in pairs], ["am"] * len(pairs))
    sims = (en * am).sum(axis=1)

    with session() as conn:
        stored = conn.execute(
            "SELECT DISTINCT vector_dims(embedding) AS d FROM items WHERE embedding_model=%s",
            (emb.name,),
        ).fetchall()
    dims = {r["d"] for r in stored}
    print(f"model {emb.name}, {en.shape[1]} dimensions; stored in the database: {dims or 'none'}")
    if dims - {en.shape[1]}:
        raise SystemExit("Stored vectors do not match this model: change its name to re-embed")

    print(f"join at {s.sim_auto_merge}, ask the judge from {s.sim_ask_llm}\n")
    right = 0
    for (title_en, title_am, same), sim in zip(pairs, sims, strict=True):
        step = "join" if sim >= s.sim_auto_merge else "judge" if sim >= s.sim_ask_llm else "apart"
        verdict = step == "join"
        if use_llm and step == "judge":
            a = {"title": title_en, "excerpt": "", "lang": "en", "published_at": "2026-12-24"}
            b = {"title": title_am, "excerpt": "", "lang": "am", "published_at": "2026-12-24"}
            verdict = judge_same_story(a, b)
            step = f"judge: {'same' if verdict else 'apart'}"
        right += verdict == same
        print(f"{'SAME' if same else 'DIFF'}  {sim:5.2f}  {step:12}  {title_en[:60]}")

    n = len(SAME)
    reach = sum(x >= s.sim_ask_llm for x in sims[:n])
    print(f"\nsame-event pairs that reach the judge or join: {reach}/{n}")
    print(f"near misses joined with no judge (must be 0): {sum(sims[n:] >= s.sim_auto_merge)}")
    print(f"near misses sent to the judge: {sum(sims[n:] >= s.sim_ask_llm)}/{len(DIFFERENT)}")
    if use_llm:
        print(f"final decisions right: {right}/{len(pairs)}")
        items = [
            {"id": 1, "title": SAME[3][0], "excerpt": "", "lang": "en", "source_name": "A",
             "published_at": "2026-12-24"},
            {"id": 2, "title": SAME[3][1], "excerpt": "", "lang": "am", "source_name": "B",
             "published_at": "2026-12-24"},
        ]
        print("\nsummary after the check:", summarize_story(items) or "rejected")
    close_db()


if __name__ == "__main__":
    main()
