"""How fast Dave and Maya answered on real calls: from the caller's turn ending (Deepgram's end of turn) to their voice starting.

    .venv/bin/python scripts/real_latency.py              reads the database at DATABASE_URL
    .venv/bin/python scripts/real_latency.py calls.db     or a SQLite file

Server-side only: the phone network's own delay isn't in it. Calls saved before 14 Dec have no "voice starts" and are skipped.
It reads; it never writes. It prints numbers only, never a word said or a phone number.
"""
import json
import os
import sqlite3
import sys
from contextlib import closing
from statistics import median


def gaps(words):
    """Seconds from each caller turn to the next voice starting, if it started before their next turn."""
    out, waiting = [], None
    for at, what, _ in words:
        if what == "caller":
            waiting = at
        elif what == "voice starts" and waiting is not None:
            out.append(at - waiting)
            waiting = None
    return out


def rows(where):
    if where.startswith(("postgres://", "postgresql://")):
        import psycopg
        with psycopg.connect(where, connect_timeout=5) as db:
            return db.execute("SELECT id, words FROM calls WHERE words IS NOT NULL ORDER BY id").fetchall()
    with closing(sqlite3.connect(f"file:{where}?mode=ro", uri=True)) as db:
        return db.execute("SELECT id, words FROM calls WHERE words IS NOT NULL ORDER BY id").fetchall()


def main(where):
    every, calls = [], 0
    for call_id, words in rows(where):
        g = gaps(json.loads(words))
        if g:
            calls, every = calls + 1, every + g
            print(f"call {call_id}: {len(g)} turns, median {median(g):.2f} s, slowest {max(g):.2f} s")
    print(f"all: {len(every)} turns in {calls} calls, median {median(every):.2f} s" if every else "no calls with timing yet")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.environ["DATABASE_URL"])
