"""Maya from the office: asks for the five facts, marks each answer in code, and puts right what the caller missed.

There's no model here. Her lines are fixed, so they're quick and always true. The marking has a known weak point: the task is
free wording matched by key words, so an unusual way of saying it can count as half or not at all. Read those by hand.
"""
import re
import time

from line.call import CLOSING, Line
from line.dave import asked_for, paced
from line.help import help_for
from line.job import DAYS, FACTS, PART, PHONE, SMALL, TASK_WORDS, _numbers_as_digits, digits, plain, says_task, short as _short, spoken

DONT_KNOW = re.compile(r"\b((don't|do not) (know|remember)|dunno|not sure|no (idea|clue)|(didn't|did not) (catch|hear|get|understand|say)|"
                       r"missed|forgot|forget|(can't|cannot) remember|(couldn't|could not) (hear|catch|understand))\b")
NOT_THIS = re.compile(r"\b(?:didn't say|did not say|not)\b(?! sure| forget| park)[^,.]*")           # "he didn't say Friday, he said Thursday"
CORRECTS = re.compile(r"\b(?:no|sorry|i mean|actually|wait)\b")
DIGIT = "|".join(w for w, n in SMALL.items() if n < 10) + "|oh"


def mark(fact, text, job):
    """"right", "half", "wrong", "missed" (they don't know), or None when it isn't an answer at all."""
    s = text.lower().replace("’", "'")
    if fact == "task":
        if re.match(r"\W*(no|nope|nothing|none)\W*$", s):
            return "missed"
        marks = [_mark_task(s, job)]
    else:
        s = re.sub(r"\bbut i (?:told|live|said|am at).*", "", s)                  # "... but I told him mine is 0400 123 999"
        s = re.sub(r"\b[a-z]+day(?:'s| is)? (?:no good|not good|doesn't suit|don't suit|bad|difficult)\b", "", s)     # a change wanted, not an answer
        marks = [_mark(fact, part, job) for part in CORRECTS.split(NOT_THIS.sub("", s))]
    # "Tuesday, no, Thursday": the last answer counts. "I'm not sure" only counts when there's no answer beside it.
    return next((m for m in reversed(marks) if m), "missed" if DONT_KNOW.search(s) else None)


def _mark_task(s, job):
    subject = re.search(rf"\b(?:{TASK_WORDS[job.task][0]})\b", s)
    clauses = re.split(r"[,.;!?]|\band i\b|\bbut\b", s)
    nots = [c for c in clauses if re.search(r"\b(don't|do not|not|never)\b(?! forget| park| sure| know| remember)", c)]
    if any(all(re.search(rf"\b(?:{w})\b", c) for w in TASK_WORDS[job.task][:2]) for c in nots):     # "don't turn the water off"
        return "wrong"
    if says_task(" ".join(c for c in clauses if c not in nots), job.task):
        return "right"
    # "the gate thing" on a sink job: another job's own word is a wrong answer (free Maya run, 13 Dec)
    other = any(re.search(rf"\b(?:{words[0]})\b", s) for t, words in TASK_WORDS.items() if t != job.task)
    return "half" if subject else "wrong" if other or any(says_task(s, t) for t in TASK_WORDS) else None


def _mark(fact, s, job):
    if fact == "day":
        days = {d for d in [*DAYS, "Sunday"] if d.lower() in s}
        return None if not days else "right" if days == {job.day} else "half" if job.day in days else "wrong"
    if fact == "time":
        # "Half past, two" and "two, thirty": Deepgram's comma inside a time isn't the caller's.
        s = re.sub(rf"\b(past|to|{'|'.join(SMALL)}|\d+),\s+(?=(?:{'|'.join(SMALL)}|thirty|forty|\d+)\b)", r"\1 ", s)
        s = re.sub(r"\b(?:oh|zero) (?=[a-z]+ (?:fifteen|thirty|forty))", "", re.sub(r"\band (?=fifteen|thirty|forty)", "", s))
        return _mark_time(s, _numbers(s), job)
    if fact == "price":
        numbers = _numbers(s)
        return None if not numbers else "right" if numbers == {job.price} else "half" if job.price in numbers else "wrong"
    said = [d for d in map(digits, PHONE.findall(s)) if len(d) >= 3]        # his mobile: every digit counts, one off is nearly
    if not said:
        return None
    full = [d for d in said if len(d) >= 8]
    said = full[-1:] or said                                    # "Dave first said 0491..., but the right one is 0412...": the last counts
    if job.mobile in said or job.mobile[1:] in said and not any(len(d) >= 10 for d in said):
        return "right"                                          # "four nine one…": the leading oh dropped, as people do
    return "half" if any(_one_off(d, job.mobile) or len(d) < 8 and d in job.mobile for d in said) else "wrong"


def _one_off(a, b):
    """One digit wrong, missing or extra."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + 1:] == b[i + 1:] or a[i + 1:] == b[i:] or a[i:] == b[i + 1:]


def _numbers(s):
    s = re.sub(r"(\d)[.](\d\d)\b", r"\1:\2", s)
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
        numbers -= {job.hour}                                   # "four. Four fifteen."
        return "right" if len(numbers) == 1 and parts <= {job.part} else "half"
    return None if not parts else "half" if parts == {job.part} else "wrong"


QUESTIONS = {"day": "What day did he tell you?", "time": "What time?", "price": "And the price?", "address": "And his mobile?",
             "task": "And what does he need from you?"}
AGAIN = {"day": "What day did Dave say he'd come?", "time": "And what time did he say?", "price": "What did he say it'd cost?",
         "address": "And his mobile number?", "task": "And what did he ask you to do?"}
LEADS = ("Sorry, I'm just writing it up.", "No rush.", "Just for the sheet, then.")
# Questions to her, never answers (first real call, 11 Dec: "Quarter past seven means?" was marked as a wrong price).
EVERYTHING = re.compile(r"\b(?:repeat|again|say|tell|read|go over)\b.*\b(?:all|everything|whole|the lot)\b|\b(?:all|everything)\b.*\bagain\b")
MEANS = re.compile(r"\bmeans\W*$|\bmeans what\b|\bmeaning\b|\bwhat (?:do|does|did) (?:you|that|it|this|he) mean\b|\b(?:don't|do not) understand\b(?! (?:him|dave|what he))"
                   r"|\bwrong answer\b|\byou(?:'re| are) (?:wrong|not answering)\b|\bnot what i (?:asked|said|meant)\b|\bconfus")
SHORT = 60                      # seconds left in the call: under this she asks the rest straight, and doesn't stay for questions
WHAT_WAS_IT = re.compile(r"\bwhat (?:was|is) (?:it|that)\b")


class Maya:
    voice, speed, noise = "391f4c0a-f1a8-4c21-9aa2-7a07f0a4b0dc", 1.05, 0.0         # Cartesia's Bronte, Australian
    ends_at = None                                      # when the line closes: the call fills it in

    def __init__(self, job):
        self.job, self.over, self._clock = job, False, time.monotonic
        self.marks, self.answers = {}, {}
        self._asked_twice = self._leaving = False
        self._before = self._last = self._unfinished = self._help = self._told = None
        self._again = 0

    @property
    def caught(self):
        return sum(m == "right" for m in self.marks.values())

    def _next(self):
        return next((f for f in FACTS if f not in self.marks), None)

    def _left(self):
        return float("inf") if self.ends_at is None else self.ends_at - self._clock()

    def _last_words(self, fact=None, text=""):
        """The line's about to close: this answer counts, the rest are missed, and she says goodbye now."""
        result = fact and mark(fact, text, self.job)
        if result:
            self.marks[fact], self.answers[fact] = result, text
        for f in FACTS:
            self.marks.setdefault(f, "missed")
        return self._goodbye()

    def opening(self):
        # They may still be saying bye to Dave. That mustn't stop her saying who she is.
        return [Line(f"Hi, Maya from the office. I'm just writing up the job. {QUESTIONS['day']}", keep_going=True)]

    def silence(self, times):
        if self._next() and self._left() < CLOSING:
            return [self._last_words()]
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
        async for line in self._answer(text):
            yield paced(line, self.job.mobile)                 # she reads his mobile out like a person, every time

    async def _answer(self, text):
        self._before = dict(self.marks), dict(self.answers), self._asked_twice
        self._help = help_for(text, self._help)
        if self._help:
            yield self._help
            return
        fact = self._next()
        if fact is None:
            yield self._goodbye()
            return
        if self._left() < CLOSING:
            yield self._last_words(fact, text)
            return
        if self._unfinished:                                    # "It's oh four nine one." ... "Five seven oh, one five six."
            whole = f"{self.answers[self._unfinished].rstrip('.!? ')} {text}"     # the digits run on
            if mark(self._unfinished, whole, self.job) == "right":
                self.marks[self._unfinished], self.answers[self._unfinished] = "right", whole
                self._unfinished = None
                yield Line(f"Got it. {QUESTIONS[fact]}")
                return
            self._unfinished = None
        question = EVERYTHING.search(text.lower()) or MEANS.search(text.lower())
        result = None if question else mark(fact, text, self.job)
        if question or result is None and WHAT_WAS_IT.search(text.lower()) and self._told:
            yield self._explain(text, fact)
            return
        if result is None and not self.marks and re.search(r"\b(bye|thanks?|thank you|see you|see ya|cheers)\b", text.lower()):
            return                                              # that was for Dave
        if (result is None or asked_for(text, set()) == "vague" and result != "missed") and not self._asked_twice \
                and self._left() >= SHORT:
            self._asked_twice = True
            yield self._ask_again(fact)
            return
        self.marks[fact], self.answers[fact], self._asked_twice, self._last = result or "missed", text, False, fact
        self._told = fact
        for later in FACTS[FACTS.index(fact) + 1:]:
            if result == "right" and later not in self.marks and mark(later, text, self.job) == "right":
                self.marks[later], self.answers[later] = "right", text
        yield Line(f"{self._react(fact)} {QUESTIONS[self._next()]}" if self._next() else self._react(fact))
        if not self._next():
            yield self._goodbye()

    def _ask_again(self, fact, lead=None):
        """Never the same words twice in a row, and "writing it up" once a call."""
        n, self._again = self._again, self._again + 1
        lead = lead or (LEADS[n] if n < len(LEADS) else "")
        return Line(f"{lead} {(QUESTIONS, AGAIN)[n % 2][fact]}".strip())

    def _explain(self, text, fact):
        """What a fact she's already been through means, in other words, or all of them; then the question again."""
        s, job = text.lower(), self.job
        if EVERYTHING.search(s):
            done = [_short(job, f) + (" dollars" if f == "price" else "") for f in FACTS if f in self.marks and f != "task"]
            return self._ask_again(fact, f"Sure. {', '.join(done)}." if done else "Sure.")
        about = next((f for f in self.marks if _short(job, f).lower() in s), self._told)
        clock = plain(job, "time", 2)
        meaning = {"day": f"He's coming on {job.day}, in the {job.part}.",
                   "time": f"{_short(job, 'time').capitalize()} means {clock[0].lower()}{clock[1:]}",
                   "price": f"It's {plain(job, 'price')[0].lower()}{plain(job, 'price')[1:]}",
                   "address": f"His mobile is {spoken(job.mobile)}.",
                   "task": f"He needs you to {job.task}."}.get(about, "I just need what Dave told you, for the job sheet.")
        return self._ask_again(fact, f"Sorry. {meaning}" if "wrong" in s or "not what" in s else meaning)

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

    def heard(self, text, cut, played=None):
        if cut and not text and self._before:                   # they were still answering: mark the whole answer, once
            self.marks, self.answers, self._asked_twice = self._before
        elif cut and self._last and self.marks[self._last] != "right" and _short(self.job, self._last) not in text:
            self._unfinished = self._last                       # cut off before she'd told them, so they may be finishing it
        self._last = None
        self.over = self._leaving and not cut
        self._before, self._leaving = None, False
