"""Facts only as slots (Dhruv's design, 19 Dec; plan/REDESIGN.md). The model writes the whole reply and puts each fact in as a slot:
{DAY}, {TIME}, {PRICE}, {MOBILE}, {MOBILE_PART:last3}, {TASK}. Code fills each with the exact words, so a value can't be wrong.
A value written without its slot, a slot that doesn't exist, or a slot bent into something else ("{PRICE} extra") is caught here,
and the character's own checks (free_dave.py, free_maya.py) do the rest.
"""
import asyncio
import re
import time
from contextlib import aclosing

from line.dave import sentences
from line.job import WORDS, facts_in, says_task, short, spoken
from line.world import true_to_world

SLOT = re.compile(r"\{\s*([A-Za-z_]+)\s*(?::\s*([a-z]+)\s*(\d+)\s*)?\}")
FACT = {"DAY": "day", "TIME": "time", "CLOCK": "time", "PRICE": "price", "MOBILE": "address", "TASK": "task"}
SLOT_OF = {fact: f"{{{name}}}" for name, fact in FACT.items() if name != "CLOCK"}
NAME = {"day": "the day", "time": "the time", "price": "the price", "address": "the mobile", "task": "the task"}
GROUPS = ((0, 4), (4, 7), (7, 10))                              # how a mobile is said: oh-four-nine-one, five-seven-oh, three-one-three
DOWN_AFTER = 2                  # model requests failed in a row before a character stops trying it first (it still tries, to see it's back)
HOLD_AFTER = 1.2                # seconds: a model's first sentence later than this gets a short holding line from code first

RULES = """FACTS ONLY AS SLOTS. You don't know the booking's values and never write them. Write a slot and code puts the exact words in:
{DAY} the day. {TIME} the time, with morning or afternoon. {CLOCK} the same time the way a digital clock says it ("seven \
forty-five"), for "what does that mean?" or "in digits". {PRICE} the price, all up, in dollars. {MOBILE} Dave's whole mobile.
{MOBILE_PART:first4}, {MOBILE_PART:last3}, {MOBILE_PART:group2}: part of his mobile, the first or last 1 to 9 digits, or group 1, \
2 or 3 (it's said in three groups: four digits, three, three). {TASK} what the caller has to do, worded to follow "you to" \
("I need you to {TASK}", "he needs you to {TASK}").
Never write a day, a clock time, an amount, digits or the task yourself, not even one the caller said: a line with one is thrown \
away. A slot is only ever the value itself: never "about {TIME}", "{PRICE} extra", "not {DAY}" or "{DAY} or another day"."""

# A slot bent into something else: a guess, an extra, a "not", another choice beside it.
MISUSE = re.compile(r"\b(?:about|around|roughly|approx\w*|maybe|probably|not|plus|minus|after|until|till|under|over|"
                    r"more than|less than|than)\s+\{|"
                    r"\}\s*(?:-?ish\b|extra\b|more\b|less\b|plus\b|per\b|each\b|off\b|instead\b|later\b|earlier\b|on top\b|"
                    r"or\s+(?:so|later|earlier|more|less|thereabouts|another|any|a different|\{|[a-z]+day\b|\d))", re.I)


PART_OF_DAY = re.compile(r"\b(?:morning|afternoon|arvo)\b", re.I)


def values(job, who="dave"):
    """Each slot's words. Dave's task is "before I get there", Maya's "before he gets there"; her time is said as she says it."""
    task = job.task.replace("he gets", "I get") if who == "dave" else job.task
    part = "arvo" if job.part == "afternoon" else job.part
    return {"DAY": job.day, "TIME": f"{short(job, 'time')}{',' * (who != 'dave')} in the {part}", "PRICE": f"{short(job, 'price')} dollars",
            "MOBILE": spoken(job.mobile), "TASK": task, "CLOCK": f"{WORDS[job.hour]} {WORDS.get(job.minute, 'forty-five')}"}


def mobile_part(mobile, kind, n):
    n = int(n)
    if kind == "first" and 0 < n < len(mobile):
        return mobile[:n]
    if kind == "last" and 0 < n < len(mobile):
        return mobile[-n:]
    if kind == "group" and 1 <= n <= len(GROUPS):
        return mobile[slice(*GROUPS[n - 1])]
    return None


def digit_words(run):
    return ", ".join("oh" if d == "0" else WORDS[int(d)] for d in run)


def fill(text, job, who="dave", mobile=None, parts=True, asked=None):
    """(the sentence with each slot's words in, the facts its slots give, the mobile parts in it as words, what's wrong with its slots).
    `mobile` is the words for {MOBILE} when it isn't the usual (one digit at a time); `parts` False leaves mobile parts out."""
    words, facts, said, bad = values(job, who), set(), [], []
    asked = asked or {}
    if mobile:
        words["MOBILE"] = mobile
    if PART_OF_DAY.search(SLOT.sub(" ", text)):                 # "{DAY} arvo, {TIME}": the part of day once
        words["TIME"] = short(job, "time")

    def put(m):
        name = m[1].upper()
        if name == "MOBILE_PART" and m[2] and (run := mobile_part(job.mobile, m[2], m[3])):
            said.append(digit_words(run))
            return said[-1] if parts else ""
        if name in asked and not m[2]:
            return asked[name]
        if name in words and not m[2]:
            facts.add(FACT[name])
            return words[name]
        bad.append(f"no such slot: {m[0]}")
        return ""
    filled = SLOT.sub(put, text)
    if re.search(r"[{}]", filled):
        bad.append("a broken slot")
    return re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), filled), facts, said, bad


def slots_in(text):
    return {FACT.get(m[1].upper(), "address") for m in SLOT.finditer(text)}


# Passing their request on: "I'll pass Saturday on to Maya" names the day they asked for, and books nothing (bench redesign4).
PASS_ON = re.compile(r"\b(?:note|noted|pass|passing|tell|ask|request|ring you|call you|office|maya|diary|prefer|suit)\b", re.I)
COMMIT = re.compile(r"\b(?:i'll (?:come|be there|swing|see you|get there|do (?:it|that))|swing by|see you|book\w*|it's on|i can do|can do|"
                    r"works?)\b|(?:\bis|'s|\bare) (?:fine|good|ok|okay|sweet|sorted|all good|no worries|no problem)\b", re.I)
ASKED_FOR = re.compile(r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?\b|\bcheaper\b|\bdiscount\b", re.I)


# What they asked for instead (rebooking, held-out run 20 Dec): {ASKED_DAY} and {ASKED_TIME}, said only to pass it on, never as a booking.
_NUMBER = r"(?:\d{1,2}(?::\d\d)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
DAY_ASKED = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|\b(?:the )?(weekend)\b", re.I)
TIME_ASKED = re.compile(rf"\b(?:in the )?(morning|afternoon|arvo|evening|night)\b|\b((?:after|before|around|about) {_NUMBER}(?: o'clock| ?[ap]m)?)\b"
                        rf"|\b({_NUMBER} o'clock|\d{{1,2}}(?::\d\d)? ?[ap]m)\b", re.I)
THEIRS = re.compile(r"\b(?:you|your|you'd|you're)\b|\b(?:instead|rather|better|wanted|want|after)\b", re.I)    # what they want, said back
ECHO_OR_NO = re.compile(r"^\W*\{ASKED_(?:DAY|TIME)\}[^.!?]{0,15}\?|\b(?:never|don't|do not|can't|cannot|no)\b", re.I)


REFUSED = re.compile(r"\b(?:no good|not good|not|can't|cannot|busy|doesn't suit|don't suit|impossible|bad|no)\b", re.I)


def requested(text, job):
    """The day and time they ask for that aren't the booking's: {"ASKED_DAY": "Thursday", "ASKED_TIME": "morning"}, or {}."""
    out = {}
    refused = [c for c in re.split(r"[,.;!?]|\bbut\b|\bmaybe\b", text) if REFUSED.search(c)]       # "Saturday no good, maybe Monday?"
    day = next((m for m in DAY_ASKED.finditer(text) if (m[1] or m[2]).lower() != job.day.lower()
                and not any(m[0] in c for c in refused)), None)
    if day:
        out["ASKED_DAY"] = (day[1] or "the " + day[2]).capitalize() if day[1] else "the weekend"
    when = TIME_ASKED.search(text)
    if when:
        phrase = next(g for g in when.groups() if g).lower()
        if day or not when[1] or phrase.replace("arvo", "afternoon") != job.part:
            out["ASKED_TIME"] = phrase
    return out


def asked_to_slots(text, asked):
    """Their asked-for day and time, written out by the model, as their slots."""
    for name, value in (asked or {}).items():
        text = re.sub(rf"(?<!\w){re.escape(value)}(?![\w'])(?!s\b)", f"{{{name}}}", text, flags=re.I)
    return text


def asked_misused(text):
    """{ASKED_DAY} or {ASKED_TIME} anywhere but passing it on, saying it back as a question, or saying no to it."""
    if "{ASKED_" not in text:
        return []
    if COMMIT.search(text) or not (PASS_ON.search(text) or ECHO_OR_NO.search(text) or THEIRS.search(text) or len(re.findall(r"\w+", text)) <= 4):
        return ["what they asked for, said as anything but passing it on"]
    return []


def passed_on(sentence, theirs):
    """The sentence with the day or "cheaper" they just asked for taken out, when it only passes their request on."""
    if not PASS_ON.search(sentence) or COMMIT.search(sentence):
        return sentence
    for word in {w.lower() for w in ASKED_FOR.findall(theirs or "")}:
        sentence = re.sub(rf"\b{word}(?:'s)?\b", "that", sentence, flags=re.I)
    return sentence


def unslotted(text, job):
    """A fact of this job written out instead of as its slot. Wrong values are the character's checks' to catch."""
    rest = true_to_world(SLOT.sub(" ", text))
    found = facts_in(rest, job)                                 # the task in their own words ("dog out back") is true, so it may be said
    return [f"{NAME[f]} written without its slot" for f in FACT.values() if f in found]


# Promises and permissions nothing in the world backs (sealed run, 21 Dec): calling or texting anyone, visiting, the business paying,
# or letting them skip or change what they have to do. Maya ringing them back is the world's; so is them texting Dave.
PROMISE = re.compile(r"\b(?:i'll|i will|i can|we'll|we will|maya'll|maya will|she'll|she will|the office will|he'll|he will)\s+"
                     r"(?:call|ring|text|phone|email|message|send|visit|pop (?:round|over)|drop by)\b(?!\s+(?:you|ya|maya|the office)\b)"
                     r"|\b(?:i'll|i will|we'll|he'll) (?:text|send|email|message) (?:you|ya)\b"
                     r"|\byou can (?:change|skip|swap|leave out|ignore|forget|do (?:it|that) later|choose)\b"
                     r"|\b(?:the business|we|our insurance|insurance)\s+(?:covers?|deals? with|pays? for|sorts?)\s+(?:it|that|any|the)\b", re.I)


def promises(text):
    return [f"a promise or permission nothing backs: '{m[0]}'" for m in PROMISE.finditer(text)]


def misused(text):
    text = re.sub(r"\{ASKED_[A-Z]+\}", "that", text)          # "about {ASKED_DAY}" passes their request on: asked_misused judges it
    return [f"a slot used as something else: '{m[0].strip()}'" for m in MISUSE.finditer(text)]


def to_slots(text, job):
    """A line that went out, with each value put back as its slot: what the model sees of what was said."""
    v, part = values(job), "arvo" if job.part == "afternoon" else job.part
    forms = {"{MOBILE}": [digit_words(job.mobile), spoken(job.mobile)], "{CLOCK}": [v["CLOCK"], v["CLOCK"].replace(" ", "-")],
             "{TIME}": [f"{short(job, 'time')}{comma} in the {p}" for comma in ("", ",") for p in (job.part, part)] + [short(job, "time")]
                       + [f"half {WORDS[job.hour]}"] * (job.minute == 30),
             "{PRICE}": [v["PRICE"], short(job, "price"), f"${job.price}", f"{job.price} dollars",
                         f"{WORDS[job.price // 100]} {WORDS[job.price % 100]}"],
             "{TASK}": [v["TASK"], job.task], "{DAY}": [job.day],
             **{f"{{MOBILE_PART:group{k}}}": [group] for k, group in enumerate(spoken(job.mobile).split(", "), 1)}}
    for slot, ways in forms.items():
        for way in sorted(ways, key=len, reverse=True):
            text = re.sub(rf"(?<![\w$]){re.escape(way)}(?![\w-])", slot, text, flags=re.I)
    return text


async def written(model, messages, deadline, hold=None, timing=None):
    """The model's sentences as they come, all within `deadline` seconds. If the first is later than HOLD_AFTER, `hold()` (a Line)
    comes first, so the caller isn't left in silence. `timing` gets the ms to the first sentence. Errors are the caller's to handle."""
    began = time.monotonic()
    give_up = began + deadline
    async with aclosing(sentences(model.write(messages))) as stream:
        first = asyncio.ensure_future(anext(stream, None))
        try:
            if hold:
                done, _ = await asyncio.wait({first}, timeout=HOLD_AFTER)
                if not done:
                    yield hold()
            sentence = await asyncio.wait_for(first, give_up - time.monotonic())
            if timing is not None:
                timing.append(round((time.monotonic() - began) * 1000))
            while sentence is not None:
                yield sentence
                sentence = await asyncio.wait_for(anext(stream, None), give_up - time.monotonic())
        finally:
            first.cancel()


class Watched:
    """The model, with each character's count of failed requests: real call 70 ran on fallback lines and nobody knew."""
    def __init__(self, model, who):
        self.model, self.who = model, who

    async def write(self, messages):
        got = False
        try:
            async for piece in self.model.write(messages):
                if not got:
                    got, self.who.failing = True, 0
                yield piece
        except Exception:
            self.who.model_failures += 1
            self.who.failing += 1
            raise

    def __getattr__(self, name):
        return getattr(self.model, name)
