"""Probe every source in sources.yaml (enabled or not) without writing to the DB.

Usage: python -m app.ingest.check
"""

import httpx

from app.ingest.runner import fetch_source, load_sources


def main() -> None:
    with httpx.Client(timeout=20) as client:
        for src in load_sources(include_disabled=True):
            flag = "on " if src.get("enabled", True) else "off"
            try:
                items = fetch_source(src, client)
                newest = max((i.published_at for i in items), default="-")
                langs = sorted({i.lang for i in items})
                print(f"OK   [{flag}] {src['id']:20} {len(items):3} items  newest={newest} {langs}")
                if items:
                    print(f"           e.g. {items[0].title[:90]}")
            except Exception as exc:  # noqa: BLE001
                print(f"FAIL [{flag}] {src['id']:20} {type(exc).__name__}: {str(exc)[:120]}")


if __name__ == "__main__":
    main()
