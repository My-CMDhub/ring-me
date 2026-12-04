"""Maya from the office: asks for the five facts, marks each answer in code, and puts right what the caller missed.

There's no model here. Her lines are fixed, so they're quick and always true. The marking has known weak points:
the task is matched by key words, so "don't clear under the sink" counts as right, and an unusual wording can count as half.
"""
import re
from difflib import SequenceMatcher

from line.call import Line
from line.dave import asked_for
from line.job import DAYS, FACTS, NUMBERS, PART, SMALL, STREETS, TASK_WORDS, WORDS, _numbers_as_digits, plain, says_task

DONT_KNOW = re.compile(r"\b(don't know|dunno|not sure|no idea|didn't (catch|hear|get|understand|say)|missed|forgot|forget|"
                       r"(can't|don't) remember|couldn't (hear|catch|understand))\b")
CORRECTS = re.compile(r"\b(?:no|sorry|i mean|actually|wait)\b")
DIGIT = "|".join(w for w, n in SMALL.items() if n < 10) + "|oh"


def mark(fact, text, job):
    """"right", "half", "wrong", "missed" (they don't know), or None when it isn't an answer at all."""
    s = text.lower().replace("’", "'")
    if DONT_KNOW.search(s) or fact == "task" and re.match(r"\W*(no|nope|nothing|none)\W*$", s):
        return "missed"
    marks = [_mark(fact, part, job) for part in CORRECTS.split(s)]
    return next((m for m in reversed(marks) if m), None)        # "Tuesday, no, Thursday": the last answer counts


def _mark(fact, s, job):
    if fact == "day":
        days = {d for d in [*DAYS, "Sunday"] if d.lower() in s}
        return None if not days else "right" if days == {job.day} else "half" if job.day in days else "wrong"
    if fact == "task":
        if says_task(s, job.task):
            return "right"
        if any(re.search(rf"\b(?:{words})\b", s) for words in TASK_WORDS[job.task][:1]):
            return "half"
        return "wrong" if len(re.findall(r"\w+", s)) >= 3 else None
    numbers = _numbers(s)
    if fact == "time":
        return _mark_time(s, numbers, job)
    if fact == "price":
        return None if not numbers else "right" if numbers == {job.price} else "half" if job.price in numbers else "wrong"
    streets = {street for street in STREETS for w in re.findall(r"[a-z]+", s)
               if SequenceMatcher(None, w, street.split()[0].lower()).ratio() >= 0.75}
    numbers &= set(NUMBERS) | {n for n in numbers if n < 1000}
    right = (numbers == {job.number}) + (streets == {job.street})
    if not numbers and not streets:
        return None
    return "right" if right == 2 else "half" if right or job.number in numbers or job.street in streets else "wrong"


def _numbers(s):
    s = re.sub(r"(\d)[.](\d\d)\b", r"\1:\2", s)
    s = re.sub(r"(?<!a )(?<!one )(?<!two )(?<!\w )\bhundred\b", "one hundred", s)
    s = re.sub(rf"\b(?:{DIGIT})(?:[ -](?:{DIGIT}))+\b",         # "one eight zero"
               lambda m: "".join(str(SMALL.get(w, 0)) for w in re.split("[ -]", m[0])), s)
    return {int(n) for n in re.findall(r"\b\d+\b", _numbers_as_digits(s))}


def _mark_time(s, numbers, job):
    hour24 = (job.hour + 12) * 100 + job.minute if job.part == "afternoon" else job.clock
    parts = {PART[p] for p in PART if re.search(rf"\b{p}\b", s)}
    parts |= {"morning"} if re.search(r"\b(am|a\.m)\b", s) else set()
    if numbers:
        if not numbers & {job.clock, hour24}:
            return "half" if job.hour in numbers else "wrong"
        return "right" if len(numbers) == 1 and parts <= {job.part} else "half"
    return None if not parts else "half" if parts == {job.part} else "wrong"


QUESTIONS = {"day": "What day did he tell you?", "time": "What time?", "price": "And the price?", "address": "What address?",
             "task": "And what does he need from you?"}


def _short(job, fact):
    """The fact on its own, as she'd read it off the sheet."""
    return {"day": job.day, "time": plain(job, "time").split(", ")[1].rstrip("."), "price": plain(job, "price").split(" dollars")[0].lower(),
            "address": f"{WORDS[job.number]} {job.street}", "task": job.task}[fact]


class Maya:
    voice, speed, noise = "391f4c0a-f1a8-4c21-9aa2-7a07f0a4b0dc", 1.05, 0.0         # Cartesia's Bronte, Australian

    def __init__(self, job):
        self.job, self.over = job, False
        self.marks, self.answers = {}, {}
        self._asked_twice = self._leaving = False
        self._before = None

    @property
    def caught(self):
        return sum(m == "right" for m in self.marks.values())

    def _next(self):
        return next((f for f in FACTS if f not in self.marks), None)

    def opening(self):
        return [Line(f"Hi, Maya from the office. I'm just writing up the job. {QUESTIONS['day']}")]

    def silence(self, times):
        if times >= 2 or not self._next():
            self._leaving = True
            return [Line("I think you've dropped out. Ring us back any time. Bye!")]
        return [Line(f"Sorry, are you there? {QUESTIONS[self._next()]}")]

    def cut_in(self, seconds):
        return None

    def trouble(self):
        return Line(f"Sorry, you dropped out. {QUESTIONS.get(self._next(), '')}".strip())

    def deaf(self):
        return Line("Sorry, I can't hear you any more. Ring us back, won't you?")

    async def answer(self, text):
        self._before = dict(self.marks), dict(self.answers), self._asked_twice
        fact = self._next()
        if fact is None:
            yield self._goodbye()
            return
        result = mark(fact, text, self.job)
        if (result is None or asked_for(text, set()) == "vague" and result != "missed") and not self._asked_twice:
            self._asked_twice = True
            yield Line(f"Sorry, I'm just writing it up. {QUESTIONS[fact]}")
            return
        self.marks[fact], self.answers[fact], self._asked_twice = result or "missed", text, False
        for later in FACTS[FACTS.index(fact) + 1:]:
            if later not in self.marks and mark(later, text, self.job) == "right":
                self.marks[later], self.answers[later] = "right", text
        yield Line(f"{self._react(fact)} {QUESTIONS[self._next()]}" if self._next() else self._react(fact))
        if not self._next():
            yield self._goodbye()

    def _react(self, fact):
        truth, result = _short(self.job, fact), self.marks[fact]
        if result == "right":
            return ("Lovely.", "Yep.", "Got it.", "Great.", "Perfect.")[FACTS.index(fact)]
        start = {"half": "Nearly.", "wrong": "Hmm, no.", "missed": "That's all right."}[result]
        return f"{start} He needs you to {truth}." if fact == "task" else f"{start} It's {truth}."

    def _goodbye(self):
        self._leaving = True
        hint = "" if self.caught == 5 else " If you can't hear Dave, ask him for the exact bit you missed."
        return Line(f"All booked in.{hint} Bye!")

    def heard(self, text, cut):
        if cut and not text and self._before:                   # they were still answering: mark the whole answer, once
            self.marks, self.answers, self._asked_twice = self._before
        self.over = self._leaving and not cut
        self._before, self._leaving = None, False
