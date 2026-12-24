"""Readers: the profile Telegram sends, the reader's own choices, and the plan.

Telegram gives us name, username and photo at sign-in. City and occupation are optional and typed
by the reader. We never ask for a phone number.
"""

from app.db import session
from app.ingest.normalize import image_link

# A Premium plan that ran out counts as free everywhere, without a clean-up job.
PLAN = """CASE WHEN plan='plus' AND (plan_until IS NULL OR plan_until > now())
    THEN 'plus' ELSE 'free' END"""
PROFILE = f"""telegram_user_id AS id, first_name, last_name, username, photo_url, language, topics,
    city, occupation, {PLAN} AS plan, CASE WHEN {PLAN}='plus' THEN plan_until END AS plan_until,
    plus_requested_at, digest AND {PLAN}='plus' AS digest, digest_hour, blocked"""


def profile(user_id: int) -> dict | None:
    with session() as conn:
        return conn.execute(
            f"SELECT {PROFILE} FROM users WHERE telegram_user_id=%s", (user_id,)
        ).fetchone()


def sign_in(user: dict) -> dict:
    """Store what Telegram says about a verified user, and return the whole profile."""

    def text(key: str) -> str:
        return str(user.get(key) or "").replace("\0", "")[:128]

    with session() as conn:
        return conn.execute(
            f"""INSERT INTO users (telegram_user_id, first_name, last_name, username, photo_url,
                                   last_seen_at)
                VALUES (%s, %s, %s, %s, %s, now())
                ON CONFLICT (telegram_user_id) DO UPDATE
                SET first_name=excluded.first_name, last_name=excluded.last_name,
                    username=excluded.username, photo_url=excluded.photo_url, last_seen_at=now()
                RETURNING {PROFILE}""",
            (
                user["id"],
                text("first_name"),
                text("last_name"),
                text("username"),
                image_link(str(user.get("photo_url") or "")),
            ),
        ).fetchone()


def delete(user_id: int) -> None:
    """Forget a reader. A blocked one leaves only the number, or deleting would lift the block.
    Today's question count goes by itself after two days (app/digest.py)."""
    with session() as conn:
        gone = conn.execute(
            "DELETE FROM users WHERE telegram_user_id=%s RETURNING blocked", (user_id,)
        ).fetchone()
        if gone and gone["blocked"]:
            conn.execute(
                "INSERT INTO users (telegram_user_id, blocked) VALUES (%s, true)", (user_id,)
            )


def set_plan(user_id: int, plan: str, days: int | None) -> None:
    with session() as conn:
        conn.execute(
            """UPDATE users SET plan=%s, plus_requested_at=NULL,
                      plan_until=CASE WHEN %s='plus' THEN now() + make_interval(days => %s) END
               WHERE telegram_user_id=%s""",
            (plan, plan, days, user_id),
        )


def set_blocked(user_id: int, blocked: bool) -> None:
    with session() as conn:
        conn.execute(
            "UPDATE users SET blocked=%s WHERE telegram_user_id=%s", (blocked, user_id)
        )


def search(q: str, show: str) -> list[dict]:
    where = {
        "all": "true",
        "plus": f"{PLAN}='plus'",
        "requests": "plus_requested_at IS NOT NULL",
        "blocked": "blocked",
    }[show]
    with session() as conn:
        return conn.execute(
            f"""SELECT {PROFILE}, created_at, last_seen_at,
                       (SELECT count(*) FROM ask_log a WHERE a.telegram_user_id =
                        users.telegram_user_id AND a.created_at > now() - interval '1 day')
                           AS questions_24h
                FROM users
                WHERE {where} AND (%(q)s = '' OR telegram_user_id::text = %(q)s OR strpos(
                      lower(concat_ws(' ', first_name, last_name, username)), lower(%(q)s)) > 0)
                ORDER BY plus_requested_at NULLS LAST, last_seen_at DESC NULLS LAST LIMIT 100""",
            {"q": q},
        ).fetchall()
