# ZenaPulse (ዜና)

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

Summaries and the "same story?" judge need Claude API access:
`ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
Without it the app still works, with original headlines and ungrouped stories. After adding access,
run `uv run python -m app.pipeline.run --regroup`.

Or run everything in containers: `docker compose --profile app up --build`.

## Admin panel and news sources

Set `ADMIN_SECRET` in `backend/.env` (`openssl rand -hex 16`), restart the API and open `/admin`.
There you can add, test, pause and remove sources, fix or hide stories, and change AI, grouping
and feed settings. `sources.yaml` only fills an empty database the first time.

A source is a plug-in of one of three types: RSS feed, public Telegram channel, or web page. For a
new type, add one class to `backend/app/ingest/plugins.py`; the panel offers it by itself.

## Telegram sign-in

Reading is open to everyone. Preferences and Ask the News need a user verified with
`TELEGRAM_BOT_TOKEN`. To try them in a normal browser, set `ALLOW_DEV_AUTH=true` on your own machine
only.

## Check it

    cd backend && docker compose exec db createdb -U zena zena_test   # once
    uv run ruff check . && uv run pytest -q
    uv run python ../scripts/eval_amharic.py
    cd ../miniapp && npm run typecheck && npm run build
