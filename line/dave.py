"""Dave: a busy tradie who is hard to hear on purpose.

Code decides what he does with each thing the caller says:
  "What?"                     the same line again, louder
  "Sorry, what time?"         that one fact, slower and plain
  anything else               the model writes a line that carries the next facts, and code checks each sentence before it's spoken
"""
import logging
import re
import time
from collections import namedtuple

from openai import AsyncOpenAI

from line.call import Line
from line.job import DAYS, FACTS, NUMBERS, PRICES, ROAD, _numbers_as_digits, facts_in, plain, wrong_claims
from line.spend import model_cost

log = logging.getLogger(__name__)
Level = namedtuple("Level", "speed noise cuts_in_after")        # the last is seconds of the caller talking, or None for never
LEVELS = {1: Level(1.0, 0.4, None), 2: Level(1.15, 0.7, 8), 3: Level(1.3, 1.0, 5)}      # 3 is the sample Dhruv approved
PLAIN_SPEED = 0.85
LOUDER = (1.0, 1.5, 2.0)
TIME_ON_THE_PHONE = 130         # seconds; Maya needs the rest of the four minutes
NEXT = (("day", "time"), ("price",), ("address",), ("task",))

PERSONA = """You are Dave, an Australian plumber answering his mobile on a loud building site. You're friendly, flat out and \
distracted. The caller has a job for you, usually a leaking tap, and you're fitting them in.
Write only the words Dave says next: start with a sentence of two to four words, then one or \
two short spoken sentences, 28 words at most in all. No stage directions.
Talk like a tradie: arvo, mate, yeah nah, no worries, reckon. Now and then shout a few words to a workmate in the middle.
You never slow down, teach, spell things out or help with English.
You know only what is under FACTS. Never say any other day, time, price, number, street or place, never say today or tomorrow, \
and never ask them to do or get ready anything that isn't there. Write numbers as words.
If they ask about anything else, how to pay included, you don't know: Maya in the office will. If they ask whether you're real, say you're an AI \
character for practising phone calls, then carry on. If someone is in danger, tell them to hang up and ring emergency services."""

VAGUE = set("what sorry pardon huh eh again repeat say said saying that this can could would you please i i'm didn't did not don't "
            "couldn't can't catch hear heard get understand excuse me one more time hello hey mate dave it slow slower slowly down "
            "speak talk louder up a bit little the was come is hang on wait missed miss too fast loud noisy uh um ah oh no yeah okay "
            "ok for to just do your were bad line very so much quick quickly last part".split())
VAGUE_SIGN = re.compile(r"\b(what|sorry|pardon|huh|eh|again|repeat|catch|hear|understand|slow\w*|louder|missed|fast|excuse|more time)\b")
ASKS = {
    "day": r"\b(what|which) day\b|\bday (was|is|did|again)\b|\bwhen\b.*\b(you|it|come|coming|be|arrive|get here|visit)\b",
    "time": r"\b(what|which) time\b|\btime (was|is|did|again|on|in)\b|\bmorning or\b|\bafternoon or\b|\bwhat hour\b"
            r"|\bquarter (past|to) what\b|\bwhen\b.*\b(you|it|come|coming|be|arrive|get here|visit)\b",
    "price": r"\bhow much\b|\bprice\b|\bcosts?\b|\bwhat('s| is| was) the (charge|total|fee)\b",
    "address": r"\baddress\b|\b(what|which) (street|number|house|road|court|lane|drive|grove)\b|\bstreet (name|was|again|did)\b",
    "task": r"\bwhat (do|should|must|did|would|can|else).*\b(need|want|do|prepare|ready)\b.*|\bunder the what\b|\b(clear|move|leave|turn|put) (the )?what\b"
            r"|\banything\b.*\b(do|ready|prepare|need)\b|\bbefore you (come|get|arrive)\b.*\?",
}
CHECKING = re.compile(r"\?|\b(did you say|you said|is it|was it|or|right|correct|sorry)\b")
GOODBYE = re.compile(r"\b(bye|goodbye|see you|see ya|talk later)\b")
QUESTION = re.compile(r"\?|^(do|does|can|could|will|would|are|is|what|why|how|who|where|when|which)\b")


def asked_for(text, said):
    """"vague", the facts they asked about, or None. Checking a fact only counts as asking once he has said it."""
    s = text.lower().replace("’", "'")
    exact = {f for f, ask in ASKS.items() if re.search(ask, s)}
    if not exact and CHECKING.search(s):
        exact = _mentioned(s) & said
    if exact:
        return [f for f in FACTS if f in exact]
    words = re.findall(r"[a-z0-9']+", s)
    if words and set(words) <= VAGUE and VAGUE_SIGN.search(s):
        return "vague"
    return None


def _mentioned(s):
    """Which kinds of fact the caller's own words touch, right or wrong."""
    digits, found = _numbers_as_digits(s), set()
    if any(d.lower() in s for d in DAYS) or "sunday" in s:
        found.add("day")
    if re.search(r"\b(quarter|half past|o'clock|morning|afternoon|arvo)\b", s):
        found.add("time")
    if re.search(rf"\b({ROAD})\b", s):
        found.add("address")
    for n in map(int, re.findall(r"\d+", digits)):
        if n in NUMBERS:
            found.add("address")
        elif "hundred" in s or re.search(r"\$|\b(dollars|bucks|too much|expensive|cheaper)\b", s):
            found.add("price")
        elif n % 100 in (0, 15, 30, 45) and n // 100 in range(1, 13) and n not in PRICES:
            found.add("time")
        elif 100 <= n < 300:
            found.add("price")
    return found


class Dave:
    voice = "e98bd614-9b9d-4031-b930-ed72482af858"              # Cartesia's Jasper, Australian, as in the approved sample

    def __init__(self, job, model, level, before=None, clock=time.monotonic):
        """`before` is how many facts this caller caught last time, or None if they're new."""
        self.job, self.model, self.level, self.before, self._clock = job, model, LEVELS[level], before, clock
        self.speed, self.noise = self.level.speed, self.level.noise
        self.over, self.said, self.history, self.caught = False, set(), [], []
        self._lines, self._last = [], []                        # what he's saying now, and what "what?" would repeat
        self._louder = self._plain = self._cut_ins = 0
        self._lost_place = self._leaving = False
        self._asked, self._started = None, clock()

    # Lines with no model in them

    def opening(self):
        self._started = self._clock()
        self._lines = [Line({
            None: "Yeah g'day, Dave here! Sorry mate, I'm on a job, bit loud. What's going on?",
            True: "Dave here! Oh, it's you again! Maya reckons you got the lot last time. What's busted now?",
            False: "Dave here! Oh, it's you again! We got our wires crossed last time, hey. What's busted now?",
        }[None if self.before is None else self.before >= 4])]
        return self._lines

    def silence(self, times):
        self._leaving = times >= 3
        return [Line(("Hello? You there, mate?", "Can't hear ya! Say something!", "Nah, I've lost ya. I'm hanging up, ring us back!")
                     [min(times, 3) - 1])]

    def trouble(self):
        return Line("Sorry mate, you dropped out on me. Say that again?")

    def deaf(self):
        return Line("Mate, you've gone completely dead on me. Ring us back, yeah?")

    def cut_in(self, seconds):
        if self.level.cuts_in_after is None or seconds < self.level.cuts_in_after or self._cut_ins == 2:
            return None
        self._cut_ins += 1
        return Line(("Yep, yep, righto, hang on.", "Yeah yeah, I'm with ya, go on.")[self._cut_ins - 1], keep_going=True)

    def _goodbye(self):
        self._leaving = True
        return Line("Righto, gotta run! Maya from the office is jumping on to write it up. See ya!")

    def _plainly(self, fact, speed):
        self._plain += 1
        return Line(plain(self.job, fact, self._plain - 1), speed)

    # What he does with what they said

    async def answer(self, text):
        self._asked, self._lines, self._leaving = text, [], False
        async for line in self._decide(text):
            self._lines.append(line)
            yield line

    async def _decide(self, text):
        asked, unsaid = asked_for(text, self.said), [f for f in FACTS if f not in self.said]
        if asked == "vague" and self._last:
            self._louder += 1
            for line in self._last:
                yield Line(line.text, line.speed, LOUDER[min(self._louder, 2)])
            return
        self._louder = 0
        if asked and asked != "vague":
            for fact in asked:
                yield self._plainly(fact, PLAIN_SPEED)
        elif GOODBYE.search(text.lower()) or self._clock() - self._started > TIME_ON_THE_PHONE:
            for fact in unsaid:
                yield self._plainly(fact, None)
            yield self._goodbye()
        elif not unsaid and not QUESTION.search(text.lower()):
            yield self._goodbye()
        else:
            goal = next(([f for f in group if f in unsaid] for group in NEXT if set(group) & set(unsaid)), [])
            async for line in self._improvise(text, goal):
                yield line

    async def _improvise(self, text, goal):
        """The model's sentences, each checked first. Whatever it leaves out or gets wrong twice, code says instead."""
        spoken = ""
        try:
            async for sentence in sentences(self.model.write(self._prompt(text, goal))):
                sentence = await self._checked(sentence)
                if sentence:
                    spoken = f"{spoken} {sentence}".strip()
                    yield Line(sentence)
        except Exception as e:
            log.warning("model failed: %s", type(e).__name__)
        missing = [f for f in goal if f not in facts_in(spoken, self.job)]
        for fact in missing:
            yield self._plainly(fact, None)
        if not spoken and not missing:
            yield Line("Hang on. Nah, the other one! Sorry mate, what was that?")

    async def _checked(self, sentence):
        bad = wrong_claims(sentence, self.job)
        if not bad:
            return sentence
        facts = " ".join(plain(self.job, f) for f in FACTS if f in facts_in(sentence, self.job) | self.said)
        again = [{"role": "system", "content": PERSONA}, {"role": "user", "content":
                 f"Rewrite this line of Dave's. It wrongly says: {', '.join(bad)}. Leave that out, or make it match FACTS. "
                 f"Keep it as short, one sentence.\nFACTS: {facts or 'none yet'}\nLINE: {sentence}"}]
        try:
            fixed = clean("".join([piece async for piece in self.model.write(again)]))
        except Exception as e:
            log.warning("rewrite failed: %s", type(e).__name__)
            fixed = ""
        good = fixed and not wrong_claims(fixed, self.job)
        self.caught.append((sentence, bad, "rewritten" if good else "replaced"))
        return fixed if good else ""

    def _prompt(self, text, goal):
        new, old = (" ".join(plain(self.job, f) for f in FACTS if f in some) or "none" for some in (goal, self.said - set(goal)))
        now = f"FACTS to work into what you say now, quickly and in passing: {new}\n" if goal else \
            "They've heard every fact. Answer in a few words.\n"
        if self._lost_place:
            now += "They talked over you and you lost your place, so start by finding it.\n"
        now += f"FACTS you have ALREADY SAID, so don't say them again unless they ask: {old}"
        return [{"role": "system", "content": PERSONA}, *self.history[-12:], {"role": "user", "content": text},
                {"role": "system", "content": now}]

    def heard(self, text, cut):
        """What had gone out of the last thing he said. The rest never happened."""
        if text:
            if self._asked:
                self.history.append({"role": "user", "content": self._asked})
            self.history.append({"role": "assistant", "content": text})
            self.said |= facts_in(text, self.job)
            self._last = self._lines or self._last
        if text or not cut:
            self._lost_place = cut
        self.over = self._leaving and not cut
        self._asked, self._lines, self._leaving = None, [], False


def clean(text):
    """Only what should be read out: no stage directions, quote marks or markdown, and no capitals for the voice to spell."""
    text = re.sub(r"\*[^*]*\*|\([^)]*\)|\[[^\]]*\]|[\"“”*_#]", " ", text)
    text = re.sub(r"\b(?!AI\b)[A-Z]{2,}\b", lambda m: m[0].lower(), re.sub(r"\s+", " ", text).strip())
    return re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), text)


async def sentences(pieces):
    """The model's words as whole sentences, so the first can be spoken while the rest is being written."""
    waiting, shortest = "", 6                                   # a quick "Yeah, no worries." buys time for the rest
    async for piece in pieces:
        waiting += piece
        while m := re.match(rf"(.{{{shortest},}}?[.!?]+[\"”')]*)\s+", waiting, re.S):
            if clean(m[1]):
                yield clean(m[1])
                shortest = 20
            waiting = waiting[m.end():]
    if clean(waiting):
        yield clean(waiting)


class Model:
    NAME, LONGEST = "gpt-5.6-luna", 120

    def __init__(self, key, meter, http_client=None):
        # No retries inside the library: each try has to pass the meter, and a late answer is no use on a phone call.
        self._client, self.meter = AsyncOpenAI(api_key=key, max_retries=0, timeout=5, http_client=http_client), meter

    async def write(self, messages):
        most = model_cost(sum(len(m["content"]) for m in messages) / 2 + 100, self.LONGEST)
        self.meter.charge("model", most)
        stream = await self._client.chat.completions.create(
            model=self.NAME, messages=messages, reasoning_effort="none", max_completion_tokens=self.LONGEST,
            stream=True, stream_options={"include_usage": True})
        async with stream:
            async for chunk in stream:
                if chunk.usage:
                    self.meter.refund("model", most - model_cost(chunk.usage.prompt_tokens, chunk.usage.completion_tokens))
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
