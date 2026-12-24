# Zena (ዜና)

Ethiopian news from many outlets inside Telegram: each story once, with every source behind it.
Built for DevFest Addis 2026, Challenge 01.

- `backend/` Python, FastAPI, Postgres + pgvector: ingest, grouping, checked summaries, API
- `miniapp/` Next.js Telegram Mini App
- `docs/ai-log.md` how we used AI, and what it got wrong

We store a headline, a short excerpt and a link, from public pages only. Adverts and notices about
private people are not stored.

## Run it

    docker compose up -d --wait                # Postgres + pgvector on port 5433

    cd backend
    cp ../.env.example .env                    # then fill in what you have
    uv sync && ./scripts/get_model.sh          # packages, then the embedding model (135 MB)
    uv run python -m app.pipeline.run          # fetch, group and summarise once
    uv run uvicorn app.api.main:app --port 8010

    cd miniapp                                 # in a second terminal
    npm install && cp .env.example .env.local
    npm run dev                                # http://localhost:3001

Summaries and the "same story?" judge need Claude API access:
`ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`.
Without it the app still works, with original headlines and ungrouped stories. After adding access,
run `uv run python -m app.pipeline.run --regroup`.

## Check it

    cd backend && docker compose exec db createdb -U zena zena_test   # once
    uv run ruff check . && uv run pytest -q
    cd miniapp && npm run typecheck && npm run build
