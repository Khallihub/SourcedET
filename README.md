# Zena Plus (ዜና)

Ethiopian news from many outlets inside Telegram: each story once, with every source behind it.
Built for DevFest Addis 2026, Challenge 01.

- `backend/` Python, FastAPI, Postgres + pgvector: ingest, grouping, checked summaries, API
- `miniapp/` Next.js Telegram Mini App
- `scripts/eval_amharic.py` checks that Amharic and English reports of one event can match
- `docs/ai-log.md` how we used AI, and what it got wrong

We store a headline, a short excerpt and a link, from public pages only. Adverts and notices about
private people are not stored.

## Run it

    docker compose up -d --wait                # Postgres + pgvector on port 5433

    cd backend
    cp ../.env.example .env                    # then fill in what you have
    uv sync && ./scripts/get_model.sh          # packages, then the embedding model (135 MB)
    uv run uvicorn app.api.main:app --port 8010
    uv run python -m app.worker                # in a second terminal: collects the news

    cd miniapp                                 # in a third terminal
    npm install && cp .env.example .env.local
    npm run dev                                # http://localhost:3001

Summaries, Ask the News and the "same story?" judge use Google Gemini. Create a key at
https://aistudio.google.com/apikey and set `GEMINI_API_KEY` in `backend/.env`. On the free tier Google
may use what we send, including readers' questions, to improve its products; on the paid tier it does not.
Without a key the app still works, with original headlines and ungrouped stories. After adding one,
run `uv run python -m app.pipeline.run --regroup`.

Or run everything in containers: `docker compose --profile app up --build`.

## The live server

`docker-compose.prod.yml` adds HTTPS (Caddy) and the bot. On the server: clone this repository, write
`DOMAIN=` and `BOT_LINK=https://t.me/<your bot>` to `.env` and the secrets to `backend/.env`, then run
`./deploy/deploy.sh`. The same command updates it later.

## Admin panel and news sources

Set `ADMIN_SECRET` in `backend/.env` (`openssl rand -hex 16`), restart the API and open `/admin`.
There you can add, test, pause and remove sources, fix or hide stories, and change AI, grouping
and feed settings. `sources.yaml` only fills an empty database the first time.

A source is a plug-in of one of three types: RSS feed, public Telegram channel, or web page. For a
new type, add one class to `backend/app/ingest/plugins.py`; the panel offers it by itself.

## Tone of the coverage

A story from two or more outlets shows the share of positive, neutral and negative reports, and any loaded
words an outlet uses itself. The AI reads the headline and excerpt only, twice, and must show the words.
**Settings** can switch it off.

## Pictures

A picture is a link to the outlet's own file, shown with the outlet's name. We never copy it, and
**Settings** can switch all pictures off.

## Readers, Premium and the daily digest

At sign-in we store the name, username and photo link that Telegram sends. City and work are optional.
Readers can delete all of it under **Profile and settings**. Premium gives more questions a day and a
daily digest from the bot. Without a payment key a reader asks for Premium, and an admin gives it
under **Users**. The worker sends the digest, once `TELEGRAM_BOT_TOKEN` is set.

## Paying for Premium

With `CHAPA_SECRET_KEY` and a price under **Settings**, readers pay on [Chapa](https://chapa.co)'s page
with Telebirr, a bank app or a card, and get 30 days. Nothing renews by itself. Chapa's messages
only make us look again: the amount and currency always come from Chapa's verify address, and
each payment counts once. We send Chapa no name, phone or email. Admins see payments under **Users**.

**We run it with a test key, so no real money moves.** Telegram's rules say digital services inside Mini
Apps are [sold for Telegram Stars](https://core.telegram.org/bots/payments-stars). A live key therefore does
nothing until `CHAPA_LIVE=true`. Before that, sell Premium outside Telegram or add Stars.

## Telegram sign-in

Reading is open to everyone. The profile and Ask the News need a user verified with
`TELEGRAM_BOT_TOKEN`. To try them in a normal browser, set `ALLOW_DEV_AUTH=true` on your own machine
only.

## Check it

    cd backend && docker compose exec db createdb -U zena zena_test   # once
    uv run ruff check . && uv run pytest -q
    uv run python ../scripts/eval_amharic.py
    cd ../miniapp && npm run typecheck && npm run build
