"""The same caller rings Dave seven times in a row: which of Dave's lines come back word for word? Text only, no model, no money.

    .venv/bin/python scripts/variety.py        writes results/variety.json ("before" is the same run on the code of 7450a9d, kept as it was)

Memory is on, so each call is the caller's next one (a day apart, so the daily limit doesn't stop them). A stand-in model gives the
facts the card nudges towards, as slots, and a line of chat, so only code's own words can repeat: the model's chat is left out of the count, and so
are the fixed safety words (the AI line). The caller's lines change from call to call, and each call reaches the temper steps,
"which bit", the sheet line, a "hang on", a check-in, a model failure, a cut-in, the wrap-up check and goodbye.
It says nothing about what the real model writes: only a run with it, or a real call, can show that.
"""
import asyncio
import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from line.app import make_cast
from line.dave import AI
from line.job import DAYS, facts_in, make_job
from line.memory import Memory

NUMBER = "+61400000009"
CHAT = "Flat out here, mate."
HELLO = ("G'day Dave.", "Hi, is that Dave?", "Hello, Dave the plumber?", "Hi Dave, how are you?", "Hello?", "Hey Dave.", "Good morning.")
LEAK = ("My kitchen tap is leaking.", "The bathroom tap won't stop dripping.", "My sink tap is leaking badly.", "There's a leak under my sink.",
        "My tap drips all night.", "The laundry tap is leaking.", "The shower tap is leaking.")
LOST = (("What?", "Sorry?", "Pardon?"), ("Sorry?", "What?", "Huh?"), ("Pardon?", "Sorry, what?", "What?"))
WHICH = ("The time.", "The day.", "Both, sorry.")
WAIT = ("Hang on, let me write that down.", "Wait, one second.", "Hold on, I'm writing.")
CHATTY = ("Do you like your job?", "Is it hot there today?", "How long have you been a plumber?", "Busy week?", "Is it noisy there?",
          "Are you working on a house?", "What are you building?")


SAYS = {"{DAY}": "Swing by {DAY}.", "{TIME}": "It's {TIME}.", "{PRICE}": "It's {PRICE}, all up.", "{MOBILE}": "Text me on {MOBILE}.",
        "{TASK}": "I need you to {TASK}."}


class Stand_in:
    """Gives the facts the card nudges towards, as slots, after a line of chat. `fail` makes the next request fail, as when credit ran out."""
    def __init__(self):
        self.fail = False

    async def write(self, messages):
        if self.fail:
            self.fail = False
            raise RuntimeError("down")
        card = next((m["content"] for m in reversed(messages) if m["role"] == "system"), "")
        nudge = re.search(r"(?:give them(?: the next bit:)?|with) ((?:\{[A-Z]+\}(?: and )?)+)\.", card)
        due = " ".join(SAYS[s] for s in re.findall(r"\{[A-Z]+\}", nudge[1])) if nudge else ""
        yield f"{CHAT} {due}".strip()


def caller_turns(k, job):
    wrong = next(d for d in DAYS[k % len(DAYS):] + DAYS if d != job.day)
    return [("model down",), HELLO[k % 7], LEAK[k % 7], *LOST[k % 3], WHICH[k % 3], f"So that's {wrong}?", f"So that's {wrong}?",
            ("cut in",), WAIT[k % 3], ("silence", 1), ("model down",), "Okay.", ("trouble",), CHATTY[k % 7], "Yep.", CHATTY[(k + 3) % 7],
            "Okay, bye!"]


def one_call(memory, k, mode):
    begun = memory.begin(NUMBER)
    job, model = make_job(begun.seed, begun.past), Stand_in()
    dave = make_cast(job, model, begun.level, begun.before, mode=mode, past=begun.past)[1]
    said = []

    def hear(lines, cut=False):
        said.extend(lines)
        dave.heard(" ".join(l.text for l in lines), cut)

    async def answer(text):
        return [line async for line in dave.answer(text)]

    hear(dave.opening())
    for step in caller_turns(k, job):
        if dave.over:
            break
        if step == ("cut in",):
            line = dave.cut_in(10)
            if line:
                hear([line])
        elif step == ("silence", 1):
            hear(dave.silence(1))
        elif step == ("trouble",):
            hear([dave.trouble()])
        else:
            model.fail = step == ("model down",)
            hear(asyncio.run(answer("Hmm." if model.fail else step)))
    marks = dict.fromkeys(("day", "time", "price", "address", "task"), "right") | ({"price": "wrong"} if k % 2 else {})
    memory.finish(begun, "done", marks, {}, picks=dave.picks)
    return job, [l.text for l in said]


def code_made(text, job):
    return CHAT not in text and AI not in text and not facts_in(text, job)


def seven_calls(mode=None, n=7):
    with tempfile.TemporaryDirectory() as at:
        day = [0]
        memory = Memory(Path(at) / "calls.db", "secret", clock=lambda: day[0] * 86400)
        calls = []
        for k in range(n):
            day[0] = k
            calls.append(one_call(memory, k, mode))
    return calls


def repeats(calls):
    """Code-made lines heard in more than one call, and those heard in two calls running."""
    where = defaultdict(set)
    for k, (job, lines) in enumerate(calls):
        for text in lines:
            if code_made(text, job):
                where[text].add(k)
    across = {t: sorted(ks) for t, ks in where.items() if len(ks) > 1}
    running = {t: ks for t, ks in across.items() if any(k + 1 in ks for k in ks)}
    return across, running


def main():
    out = {}
    for mode in ("free", "scripted"):
        calls = seven_calls(mode)
        across, running = repeats(calls)
        lines = sum(code_made(t, job) for job, ls in calls for t in ls)
        out[mode] = {"calls": len(calls), "code_made_lines": lines, "distinct": len({t for job, ls in calls for t in ls if code_made(t, job)}),
                     "recur_across_calls": len(across), "recur_in_calls_running": len(running),
                     "most_calls_one_line_is_in": max(map(len, across.values()), default=1), "lines": across}
        print(mode, {k: v for k, v in out[mode].items() if k != "lines"})
    where = ROOT / "results" / "variety.json"
    before = json.loads(where.read_text()).get("before") if where.exists() else None
    where.write_text(json.dumps({"before": before, "after": out} if before else out, indent=1) + "\n")


if __name__ == "__main__":
    main()
