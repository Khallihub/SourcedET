# Zena (ዜና)

Ethiopian news from many outlets inside Telegram: each story once, with every source behind it.
Built for DevFest Addis 2026, Challenge 01.

    cd backend && uv sync
    uv run python -m app.ingest.check      # test the public sources
    uv run python -m app.ingest.runner     # fetch real items
    RUN_WORKER=false uv run uvicorn app.api.main:app --port 8000   # then open /items
