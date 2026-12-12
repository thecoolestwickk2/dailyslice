"""SQLite persistence: locked rounds, real-player crowd, streaks and share cards."""
import datetime as dt
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import badges

DB_PATH = os.environ.get("DAILY_SLICE_DB", str(Path(__file__).with_name("daily_slice.db")))
FIRST_DAY = dt.date(2026, 12, 10)     # Daily Slice #1
TABLE = "plays_v3"                    # v3: new shapes and rules (old saved cuts no longer fit)


def _query(sql, args=()):
    with closing(sqlite3.connect(DB_PATH)) as db, db:
        db.execute(
            f"CREATE TABLE IF NOT EXISTS {TABLE} ("
            " day TEXT, player TEXT, round INTEGER, cuts TEXT, fingerprint TEXT,"
            " score INTEGER, badges TEXT, PRIMARY KEY (day, player, round))"
        )
        return db.execute(sql, args).fetchall()


def save_round(day, player, round_no, cuts, fp, score, awarded):
    """First lock-in wins, so reloading the page can't re-roll a score."""
    _query(f"INSERT OR IGNORE INTO {TABLE} VALUES (?,?,?,?,?,?,?)",
           (day, player, round_no, json.dumps(cuts), json.dumps(fp), score, json.dumps(awarded)))


def player_rounds(day, player) -> list:
    rows = _query(f"SELECT cuts, score, badges FROM {TABLE} WHERE day=? AND player=? ORDER BY round",
                  (day, player))
    return [{"cuts": json.loads(c), "score": s, "badges": json.loads(b)} for c, s, b in rows]


def others(day, round_no, player) -> list:
    """(cuts, fingerprint) for every other real player on this round."""
    # Newest 400 only: scoring cost grows with the crowd, and this keeps it bounded.
    rows = _query(f"SELECT cuts, fingerprint FROM {TABLE} WHERE day=? AND round=? AND player<>? "
                  "ORDER BY rowid DESC LIMIT 400", (day, round_no, player))
    return [(json.loads(c), json.loads(f)) for c, f in rows]


def streak(player, today: str) -> int:
    """Consecutive finished days ending today (or yesterday, if today is unplayed)."""
    rows = _query(f"SELECT day FROM {TABLE} WHERE player=? GROUP BY day HAVING COUNT(*)=3", (player,))
    done = {dt.date.fromisoformat(r[0]) for r in rows}
    day = dt.date.fromisoformat(today)
    if day not in done:
        day -= dt.timedelta(days=1)
    count = 0
    while day in done:
        count, day = count + 1, day - dt.timedelta(days=1)
    return count


def puzzle_number(day: str) -> int:
    return (dt.date.fromisoformat(day) - FIRST_DAY).days + 1


def earned(rounds) -> set:
    return {name for r in rounds for name, _ in r["badges"]}


def totals(rounds) -> tuple:
    """(uniqueness, achievement points, final total). Each badge counts once a day."""
    unique = sum(r["score"] for r in rounds)
    bonus = max(-50, min(200, sum(badges.BY_NAME[n].points for n in earned(rounds))))
    return unique, bonus, max(0, unique + bonus)


def site_url() -> str:
    """Where friends can play. Render sets RENDER_EXTERNAL_URL; SITE_URL overrides it."""
    url = os.environ.get("SITE_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "https://daily-slice.onrender.com/"
    return url.rstrip("/") + "/"


def share_card(day, rounds) -> str:
    _, _, total = totals(rounds)
    stamps = "".join(b.icon for b in badges.ALL_BADGES if b.points > 0 and b.name in earned(rounds))
    squares = "".join("🟩" if r["score"] >= 70 else "🟨" if r["score"] >= 40 else "⬜" for r in rounds)
    return (f"🔪 Daily Slice #{puzzle_number(day)}: {total}/500\n"
            f"Try it yourself: {site_url()}\n"
            f"{squares} {stamps}").rstrip()
