"""What we keep about a caller: a scrambled version of their number, how each call went, and their answers to Maya. No audio.

It lives in one SQLite file, or in Postgres when given its address: Heroku wipes the disk every day.
"""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from collections import namedtuple
from contextlib import closing, contextmanager
from pathlib import Path

import psycopg

A_DAY = 5                   # calls each, a day
EVERYONE_A_DAY = 40         # calls in total, a day: the most a busy day can cost. A day is a UTC day.
WITHHELD = "withheld"       # everyone who hides their number is one caller, so hiding it is no way round the limit
BROWSERS_A_DAY = 20         # calls from the web page in total, a day: a browser has no number, so anyone can be a new one
BROWSER = re.compile(r"client:[A-Za-z0-9]{24}")    # how Twilio names a caller on our web page: the random id their browser keeps

# Six digits or more in a row, written or spoken: somebody giving a phone number. A price or an address is shorter.
# "o" is Deepgram's "oh": "o4 12 345 678" (call 38).
PHONE_NUMBER = re.compile(r"(?:\b(?:double |triple )?(?:zero|oh|o|one|two|three|four|five|six|seven|eight|nine)\b(?!['’])[\s,.-]*|\bo(?=\d)|\+?\d[\s,.()-]*){6,}", re.I)

# `before` is Maya's marks from their last call, or None. `past` is what Dave picked on each of their calls (story, mood, site), oldest first.
Begun = namedtuple("Begun", "id who level before seed past")
PAST = 50                   # calls back that Dave's picks are remembered: more than enough to have heard every story


def next_level(level, caught):
    return max(1, min(3, level + (caught >= 4) - (caught <= 1)))


class Memory:
    def __init__(self, where, secret, clock=time.time, level=None, browsers=BROWSERS_A_DAY):
        """`level` holds every call at one level, for a study. None lets it follow how each caller did."""
        self._browsers = browsers
        if not secret:
            raise ValueError("CALLER_HASH_SECRET is empty, so phone numbers couldn't be scrambled")
        self._postgres = str(where).startswith(("postgres://", "postgresql://"))
        self._where, self._secret, self._clock, self._level = str(where), secret.encode(), clock, level
        if not self._postgres:
            Path(where).parent.mkdir(parents=True, exist_ok=True)
        with self._alone() as run:
            run(f"CREATE TABLE IF NOT EXISTS calls (id {'SERIAL' if self._postgres else 'INTEGER'} PRIMARY KEY, who TEXT, day INTEGER, level INTEGER, "
                "seed BIGINT, outcome TEXT, caught INTEGER, marks TEXT, answers TEXT)")
            for column in ("words", "picks"):                   # added 11 and 13 Dec: older databases don't have them
                if self._postgres:
                    run(f"ALTER TABLE calls ADD COLUMN IF NOT EXISTS {column} TEXT")
                elif column not in {r[1] for r in run("PRAGMA table_info(calls)").fetchall()}:
                    run(f"ALTER TABLE calls ADD COLUMN {column} TEXT")
            run("CREATE TABLE IF NOT EXISTS spent (id INTEGER PRIMARY KEY, usd DOUBLE PRECISION)")

    @contextmanager
    def _alone(self):
        """One transaction with nobody else in it, so calls arriving together are counted one after another."""
        if self._postgres:
            with psycopg.connect(self._where, connect_timeout=5, options="-c statement_timeout=5000") as db:
                db.execute("SELECT pg_advisory_xact_lock(1)")
                yield lambda sql, values=(): db.execute(sql.replace("?", "%s"), values)
            return
        with closing(sqlite3.connect(self._where, timeout=5, isolation_level=None)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db.execute
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")

    def _scramble(self, number):
        # +266696687 spells ANONYMOUS: it's what some phone companies send for a hidden number.
        browser = BROWSER.fullmatch(number or "")
        if not browser and (not re.fullmatch(r"\+?\d{7,15}", number or "") or number.endswith("266696687")):
            return WITHHELD
        return ("web:" if browser else "") + hmac.new(self._secret, number.encode(), hashlib.sha256).hexdigest()[:24]

    def _full(self, run, who, day):
        mine, = run("SELECT count(*) FROM calls WHERE who = ? AND day = ?", (who, day)).fetchone()
        everyone, = run("SELECT count(*) FROM calls WHERE day = ?", (day,)).fetchone()
        browsers, = run("SELECT count(*) FROM calls WHERE who LIKE ? AND day = ?", ("web:%", day)).fetchone()
        return mine >= A_DAY or everyone >= EVERYONE_A_DAY or (who.startswith("web:") and browsers >= self._browsers)

    def can_begin(self, number):
        """Whether begin() would let this caller through now, without counting a call."""
        with self._alone() as run:
            return not self._full(run, self._scramble(number), int(self._clock() // 86400))

    def begin(self, number):
        """Counts this call, or returns None if this caller, the browsers or the whole line have had enough for today."""
        who, day = self._scramble(number), int(self._clock() // 86400)
        with self._alone() as run:
            if self._full(run, who, day):
                return None
            last = who != WITHHELD and run(
                "SELECT level, caught, marks FROM calls WHERE who = ? AND caught IS NOT NULL ORDER BY id DESC LIMIT 1", (who,)).fetchone()
            level, before = (next_level(*last[:2]), json.loads(last[2])) if last else (2, None)
            level = self._level or level
            past = [] if who == WITHHELD else [json.loads(p) for p, in reversed(run(
                "SELECT picks FROM calls WHERE who = ? AND picks IS NOT NULL ORDER BY id DESC LIMIT ?", (who, PAST)).fetchall())]
            seed = secrets.randbits(32)
            new, = run("INSERT INTO calls (who, day, level, seed) VALUES (?, ?, ?, ?) RETURNING id", (who, day, level, seed)).fetchone()
        return Begun(new, who, level, before, seed, past)

    def finish(self, call, outcome, marks, answers, words=(), picks=None):
        """`marks` is Maya's, and only a full set of five is a result. `words` is (seconds, who, what was said): text only, never sound.
        A "voice starts" has no words: its time is for scripts/real_latency.py.
        `picks` is what Dave picked this call (line/dave.py), so their next call picks something else."""
        answers = {fact: PHONE_NUMBER.sub("[number] ", said) for fact, said in answers.items()}
        words = [[at, who, PHONE_NUMBER.sub("[number] ", said)] for at, who, said in words]
        caught = sum(m == "right" for m in marks.values()) if len(marks) == 5 else None
        with self._alone() as run:
            run("UPDATE calls SET outcome = ?, caught = ?, marks = ?, answers = ?, words = ?, picks = ? WHERE id = ?",
                (outcome, caught, json.dumps(marks), json.dumps(answers), json.dumps(words), picks and json.dumps(picks), call.id))

    def words(self, call_id):
        """What was said on one call, for reading back what went wrong."""
        with self._alone() as run:
            row = run("SELECT words FROM calls WHERE id = ?", (call_id,)).fetchone()
        return json.loads(row[0]) if row and row[0] else []

    def save_spent(self, usd):
        """The meter's total, kept where a restart can't wipe it."""
        with self._alone() as run:
            run("INSERT INTO spent (id, usd) VALUES (1, ?) ON CONFLICT (id) DO UPDATE SET usd = excluded.usd", (usd,))

    def spent(self):
        with self._alone() as run:
            return (run("SELECT usd FROM spent").fetchone() or (0,))[0]
