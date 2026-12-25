# AI-use log

What we used AI for, what it got wrong, and how we caught it. Add entries as they happen.

## Thu 24 Dec 2026

**Used for:** Claude Code wrote the first versions of the ingest, grouping, API, tests and Mini App.

| Mistake the AI made | How it was caught | Fix |
|---|---|---|
| Listed news channel names that did not exist or had been silent for years | A script that fetches every source before we rely on it | Kept only the 11 feeds that answered with recent posts |
| Used post labels as headlines ("#Daily_Brief", "News:") and cut others at "AUCTION NO." | Reading all 168 stored headlines, not only the test output | New headline rules, with real post shapes as test cases |
| Would have shown a missing-person notice about a private individual | The same reading of real items | Such posts, and posts with phone numbers, are never stored |
| Read RSS dates in the server's time zone, three hours wrong in Addis Ababa | Code review | Fixed, with a test that runs in that time zone |
| Accepted forged Telegram sign-in data as "no user" instead of refusing it | Checking the running API against our requirements | Always a 401, with a test |
| The admin panel said "AI: On" while every AI call was failing | Using the panel without Claude access | It now reports the failed call |
| A browser test "passed" by finding an unrelated empty alert | The printed message was blank | Checked again against the real message |
| A design mock-up gave 24 December as ታኅሣሥ 14 | Comparing it with the Ethiopian calendar | The app works the date out itself: ታኅሣሥ 15 |
| The first news pictures included blank video stills from the outlets' own posts | Looking at the real feed after the tests had passed | Only photos are used now |
| Gemini joined "A message from the Prime Minister" (no content) with a different outlet's quote from him, 1 of its first 4 groups | Reading every group by hand | Split it; the judge must now see what happened in both reports (prompts v5) |
| Put Arabic, Korean or Chinese letters inside Amharic, or wrote the Amharic part in English: 7 of 97 published summaries. The AI fact checker had passed all of them | Reading live answers, where a Turkish word stood in an Amharic sentence | Plain code now checks the language of every summary and answer (`pipeline/language.py`), with one retry; the 7 were taken down |
| Answered an English question in Amharic | The same live reading | The question's language is named in the request and checked in the answer |
| Declined "What is the latest news?", because the question is close to no single report | Testing on the live server like a first-time reader | General questions are answered from the day's main stories (prompts v6) |
| Its phone filter knew only 09 numbers: 07 mobiles, landlines and emails would have been stored | Comparing the code with a production checklist | All forms are hidden, with prices, years and reference numbers as counter-examples in the tests |
| Called an outlet that criticised a reform "the opposition", and let one side speak three times | First real run of "Different views" on the constitutional amendment | Plain code marks outlets as commentary and keeps one view per group and position |
| Searching by closeness alone brought back reports that sounded like the state version | Reading the ranked results by hand | Every outlet gets its turn, and state media at most two places |
| Our code treated "the AI cannot be asked" as "not the same story" for good, after waiting 80 seconds each time | The free daily AI limit ran out on the live server | Such reports appear alone and are judged again later (`pipeline/cluster.py`) |
| Gave events two sides: under "seven people die of hunger in Tigray" a party asking for urgent help stood as "in favour". 9 of the 10 stories where Gemini wrote "Different views" were misleading, and the AI checker had passed them | Reading every live view by hand | Taken down. The AI must now name the decision in dispute, the checker reads each stance without seeing the first answer, and someone must be for it and someone against it (prompts v8) |
| Judged embedding models on 12 easy headline pairs, where both scored 24/24 | Trying the same models on real items | See below |

**Embedding choice, measured on 5,858 real cross-publisher pairs.** Two reports in the same language
looked alike only because of the language, which buried the real Amharic-English match (Pragma Capital's
licence, Shega and Tikvah Ethiopia) at place 266 for multilingual-e5-small. After subtracting each
language's average vector it moved to place 12, and was the closest match for both articles.
This rests on two confirmed pairs only. A larger hand-labelled set (`evals/export_pairs.py`) is still to do,
and the similarity thresholds are provisional until then.

**Prompts v4.** Summaries and answers now mark which report supports each sentence, and summaries
say where outlets differ. The checker also looks for wrong marks and invented differences. Tested with
stand-in AI replies only; not yet measured with the real model.

**The app's AI is now Google Gemini** (`gemini-3.8-flash`), switched from Claude. Only `llm.py` and its
settings changed. A test runs Google's real SDK against a fake server. First real run: 164 reports,
4 groups across outlets, 3 right and 1 wrong (see the table). The free tier's 15 requests
a minute were blocking "same story?" checks and counting them as "no"; calls are now paced and retried.

**Prompts v7.** One question now decides grouping: do both reports name the same specific thing? It joins an
outlet's repeated interviews on one issue. On 11 hand-picked real pairs (6 that belong together, 5 that do
not) `gemini-3.5-flash-lite` got all 11 right. That is a small set, chosen by us, so read groups by hand.

**A test without the API (24 Dec).** Claude, in our coding session, took the model's place on live reports. It
judged groups, wrote five story summaries and the first "Different views" section (the constitutional
amendment), and saved them on the live app through the same citation and language checks. The second AI
check was not run on these: the writer checked its own work, so they say nothing about Gemini's quality.
It also undid two wrong groups: a company's airport bid with an ambassadors' visit, and a feature
on Afar with the Prime Minister's remarks.

**Prompts v8.** Different views need a named decision and two readings that agree. We ran the new rule on the
same 11 stories with the real backup model (`gemini-3.5-flash-lite`), without publishing: 8 of the 9
misleading sections stayed hidden, 1 still got through (a troop build-up taken for a "decision"), and
the 2 good ones were lost. A better prompt was not enough, so now the AI only drafts: **an admin reads
every views section and approves it** before readers see it, and a new search never touches an
approved one. Only this section waits for a person. News, groups and summaries do not.

**Payment for Plus (24 Dec).** Claude read Chapa's and Telegram's documents before writing code, and that
changed the design. Telegram wants digital services in Mini Apps sold for Stars, so Chapa runs in test
mode and a live key alone does nothing. Chapa's own pages describe the webhook signature in two ways that
do not agree, so we trust no message: every payment is checked again with Chapa's verify address. Tested
with a stand-in for Chapa (wrong amount, currency, repeated and made-up messages).

**The stand-in was wrong too.** Claude built the payment for Chapa's old API, which its search found first.
With our real test key Chapa answered 401, and Claude first told us we had copied the wrong key. The key
was right: new accounts use another API (v2, `api.chapa.global`). Tests against a stand-in only prove
that the code agrees with our own idea of the service. A real test key then opened a real test checkout.
The first two real test payments showed one more gap: Chapa adds its 2.5% fee, so 199 birr arrived as
203.98 and our exact-amount check refused both. It now accepts the price or more, never less.

**Why some stories had no summary (24 Dec).** We read the checker's objections on 8 stories that showed only
a headline. Most were right: an invented 17-year-old, a wrong Ethiopian-to-Gregorian date, a campaign
"launched" that no report said was launched. So the check stays as strict. The writer now gets the
objections and one more try, which must pass every check again.

**A new name (25 Dec).** ZenaPulse is now **Zena Plus**. The paid plan was called Plus, so it is now
Premium. The bot's address (`@ZenaPulseBot`) and the code's own names (`plan='plus'`) stay as they were.

**What a first reader told us (25 Dec).** They liked the app but did not see why Ask refused a general
question. We kept the limit, because every answer needs a source, and changed the words: the box now asks
for questions about the news, and a refusal says why and points to questions that work.

**One statement, three stories (25 Dec).** Six outlets reported the Prime Minister's statement on Sudan, each
leading with another part: the warning to the RSF, the ban on attacks, the offer to host talks. A
replay on 161 real reports from three days, with a judge that is always right, still gave three stories. The
cause was our code, not the AI: a report was compared with its 3 closest stories only, while reports of
this statement stood as far as place 21 from each other, and two existing stories were never compared.
Now a report meets 5 stories, the judge sees up to 4 reports of each, and close stories are compared
with each other (`run_joining`). The same replay gives one story with all six. One of three automatic
joins was wrong (the next day's fighting, 0.72), so joining without the judge now needs 0.80.

**Prompts v9.** One statement is one thing, whichever part an outlet leads with; an answer to it or a later
event is its own story. Summaries of several outlets also get one line per outlet on what it leads with,
shown as "How each outlet tells it". The checker reads each line, and a wrong one is dropped alone.
In the first test with the real model it wrote lines for 2 of 6 outlets; now it must for each.

**The judge, with real Gemini.** Claude first tested pairs of its own choice, saw no wrong join and said so. A
full run on 26 Sudan reports then joined Egypt's accusation and a UN warning with the Prime Minister's
statement, and still split that statement in three. The main model was busy, and on 30 hand-labelled pairs
the last backup, `gemini-3.1-flash-lite`, made 6 wrong joins of 18; `gemini-3.5-flash-lite` made none. The
judge now names both events before it decides (2 of 18), and the weakest model never judges: with no
other model free, the question waits (`NOT_FOR` in `llm.py`). The same full run then put all six reports
in one story. Two related reports joined it too (a Saudi call and Sudan's reply), so read groups by hand.

**Prompts v10: tone of the coverage.** Share of positive, neutral and negative reports, and loaded words in
the outlet's own voice (`pipeline/tone.py`). We do not give outlets a bias score: we read only a headline and
an excerpt, so a score would claim more than we know. A label needs two AI readings that agree, and words
that plain code finds in the report. On 8 reports we wrote and labelled ourselves (Amharic and English), all
right in 3 of 3 runs; they were clear cases. The six real Sudan reports were neutral in every run.
No person approves this section, so read the first ones. **Settings** can switch it off.

**An old fault the real run showed.** Threads that made the first AI call together each built a Gemini client,
and the spare ones closed in the middle of a call. It looked like "AI unavailable". Now they share one.
