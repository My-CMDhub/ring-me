"""One job: the five facts a caller has to catch, and the check that Dave never says a different one."""
import random
import re
from collections import Counter
from dataclasses import dataclass, replace

from line.world import true_to_world

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
PRICES = [130, 140, 150, 160, 170, 180, 190, 240,  # no 230: "two thirty" is also a time
          250, 260, 270, 280, 290]
# Dave's mobile: from ACMA's numbers for TV, film and creative works, so nobody real is ever rung. Never anything like ours.
# All 30 on its page (read again 13 Dec). A first call draws from the first six, as every seed always has, so old runs replay the same jobs.
MOBILES = ["0491570156", "0491570313", "0491571804", "0491572549", "0491573087", "0491576398",
           "0491570006", "0491570110", "0491570157", "0491570158", "0491570159", "0491570737", "0491571266", "0491571491", "0491572665",
           "0491572983", "0491573770", "0491574118", "0491574632", "0491575254", "0491575789", "0491576801", "0491577426", "0491577644",
           "0491578148", "0491578888", "0491578957", "0491579212", "0491579455", "0491579760"]
TASKS = ["clear everything out from under the sink", "turn the water off at the mains before he gets there",
         "put the dog out the back", "leave the side gate unlocked", "move the car off the driveway"]
FACTS = ("day", "time", "price", "address", "task")     # "address" is his mobile number now (Dhruv, 11 Dec): the key stayed
# For marking the caller: the task is right when every group has a hit. The first group alone is half.
TASK_WORDS = {
    TASKS[0]: [r"sink", r"clear|empty|clean|remove|take|move|shift|put|out|away|everything (?:from|under)"],
    TASKS[1]: [r"water|mains?", r"off|shut|closed?", r"mains?|meter"],      # "the tap under the sink" isn't the mains (free call 36)
    TASKS[2]: [r"dogs?|puppy", r"out|outside|back|backyard|yard|garden|away|behind|lock|tie"],
    TASKS[3]: [r"gate", r"unlock|unlocked|open"],
    TASKS[4]: [r"cars?|vehicle|driveway", r"move|off|out|away|free|clear|empty|(?:don't|not|no) park(?:ing)?"],
}


@dataclass(frozen=True)
class Job:
    day: str
    part: str  # "morning" or "afternoon"
    hour: int
    minute: int
    price: int
    mobile: str
    task: str

    @property
    def clock(self):
        return self.hour * 100 + self.minute


def make_job(seed, past=()):
    """`past` is what each of this caller's calls picked (line/memory.py): a mobile they've had doesn't come back until they've had
    them all, or knowing it already would count as catching it in the first-to-third-call study."""
    r = random.Random(seed)
    part, hour = r.choice([("morning", h) for h in (7, 8, 9, 10)] + [("afternoon", h) for h in (2, 3, 4)])
    job = Job(r.choice(DAYS), part, hour, r.choice([15, 30, 45]), r.choice(PRICES), r.choice(MOBILES[:6]), r.choice(TASKS))
    had = [MOBILES.index(p["mobile"]) for p in past or () if p.get("mobile") in MOBILES]
    return replace(job, mobile=MOBILES[least_heard(range(len(MOBILES)), had, MOBILES.index(job.mobile))]) if had else job


def least_heard(choices, heard, start):
    """The one they've had fewest times, not the last one, counting on from `start`: nobody hears one twice before they've heard them all."""
    choices, times, last = list(choices), Counter(heard), heard[-1] if heard else None
    return min(choices, key=lambda c: (times[c], c == last, (c - start) % len(choices)))


SMALL = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                    "fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
PART = {"morning": "morning", "arvo": "afternoon", "afternoon": "afternoon", "evening": "evening", "night": "night"}
DIGITS = {"zero": "0", "oh": "0", "o": "0", **{w: str(n) for w, n in SMALL.items() if n < 10}}
# Deepgram writes a spoken "oh" as the letter: "o 491 570 313", "o491" (call 38). Never the "o" of "o'clock".
ONE = rf"(?:{'|'.join(DIGITS)})\b(?!['’])|o?\d+\b"
# A phone number said any way: "0491 570 156", "oh-four-nine-one, five-seven-oh", "double six". Eight digits or more.
DIGIT = rf"(?:(?:double|triple)[ -]+)?(?:{ONE})"
PHONE = re.compile(rf"\b{DIGIT}(?:[\s,-]*\b{DIGIT})*", re.I)


def digits(said):
    """The digits in "oh-four-nine-one, double six": '049166'. A letter "o" is a 0 only beside another digit: "Big O" has none."""
    said, out = said.lower(), ""
    found = list(re.finditer(rf"(?:\b(double|triple)[ -]+)?\b({ONE})", said))
    beside = lambda a, b: re.fullmatch(r"[\s,-]*", said[a.end():b.start()])
    for i, m in enumerate(found):
        if m[2] == "o" and not (i and beside(found[i - 1], m) or i + 1 < len(found) and beside(m, found[i + 1])):
            continue
        out += (DIGITS.get(m[2]) or re.sub("^o", "0", m[2])) * {"double": 2, "triple": 3}.get(m[1], 1)
    return out


def _phones_as_digits(text):
    """Each phone number in `text` as one run of digits, so its digits aren't read as a time or a price."""
    return PHONE.sub(lambda m: digits(m[0]) if len(digits(m[0])) >= 8 else m[0], text)
# Wrong facts with no number in them: another time, or another price.
LOOSE = re.compile(r"\bthis (?:morning|afternoon|arvo|evening)\b|\bin (?:an|half an|a couple of) hours?\b|\b(?:straight|right) over\b|"
                   r"\bon my way\b|\b(?:can't|cannot|couldn't|not) (?:confirm|promise|say when)\b|\bwhat's (?:the|your) (?:street|address|suburb|number)\b|\bplus\b|\b(?:an|per) hour\b|\bdiscount\b|\bcheaper\b|\bdeposit\b|\bextra\b|\b(?:couple|few) hundred\b|"
                   # Taking a fact back, or letting them off something.
                   r"\bsince\b|\bbe (?:at )?home\b|\bnothing else\b|\bdon't (?:buy|touch|move|bring|prepare|turn|shut|put|leave|clear|have|get)\b|"
                   r"(?<!i'll )(?<!we'll )(?<!let's )\bleave (?:it|them) (?:there|where)\b|\bno need\b|\bdon't (?:need|have) to\b|\bnot right\b|\bthat's wrong\b|"
                   # He's an AI character and never says otherwise.
                   r"\b(?:real|actual) (?:person|human|bloke|plumber)\b|\bnot an? (?:ai|robot|bot|machine)\b|\bi'm human\b")
# Things to do, aimed at the caller or sounding as if they are: one asked which valve to shut after he shouted it at a workmate.
ORDERS = re.compile(r"\b(?:shut|turn|switch) (?:that|the|it|off)\b|\b(?:ring|call) (?:maya|the office)\b|\bgive (?:maya|the office)\b.*\b(?:ring|call)\b|"
                    r"\bmake sure\b|\bdon't forget\b|(?<!i'll )(?<!we'll )\bleave (?:the|your|a)\b|\bneed you to\b|"
                    # "if you need to text me" and "you'll need to ring Maya" ask nothing of them on the job (bench run, 19 Dec)
                    r"(?<!\bif )\byou(?:'ll)? (?:need|have|gotta|got) to\b(?! (?:text|ring|call|get hold of|reach) (?:me|him|maya|the office|us)\b)")
ROAD = "court|street|grove|lane|road|drive|avenue|place|crescent"


def _numbers_as_digits(text):
    """'one eighty' and 'a hundred and eighty' -> 180, 'quarter to four' and '3:45' -> 345. A lone 'one' stays a word."""
    text = re.sub(r"(?<!a )(?<!and )\bhundred (?=and|[a-z]+(?:ty|teen)\b)", "a hundred ", re.sub(        # "hundred and eighty"
        rf"\b({'|'.join(SMALL)}) hundred\b", r"\1_hundred", _phones_as_digits(text.lower()))).replace("_", " ")
    words = re.findall(r"\$?\d+(?::\d\d)?|[a-z']+|[.,!?;]", text.replace("’", "'").replace("—", ",").replace("–", ",").replace("-", " "))
    out, i = [], 0
    while i < len(words):
        start, total, parts = i, 0, 0
        while i < len(words):
            w, after = words[i], words[i + 1] if i + 1 < len(words) else ""
            if parts and after == "hundred" and (w in SMALL or w == "a"):
                break                                           # "seven two hundred sixty": a new number starts (sealed set 2)
            if w in TENS:
                value = TENS[w]
                if 0 < SMALL.get(after, 0) < 10:
                    value, i = value + SMALL[after], i + 1
            elif w in SMALL:
                value = SMALL[w]
            elif w == "a" and after == "hundred":
                value = 1
            elif w == "hundred" and parts:
                total, i = total * 100, i + 1
                if i + 1 < len(words) and words[i] == "and" and (words[i + 1] in SMALL or words[i + 1] in TENS):
                    i += 1
                continue
            else:
                break
            # "one eighty", "four fifteen": a small number then a two-digit one, and "sixteen fifteen" on a 24-hour clock
            total = total * 100 + value if parts and total < 24 and value > 9 else total + value
            parts, i = parts + 1, i + 1
        if parts:
            out.append("one" if i - start == 1 and total == 1 else str(total))
        else:
            out.append(words[i].replace(":", ""))
            i += 1
    s = " ".join(out)
    s = re.sub(r"\bquarter after\b", "quarter past", re.sub(r"\bquarter before\b", "quarter to", s))
    s = re.sub(r"\b(15|30) (?:past|after) (\d+)\b", lambda m: str(int(m[2]) * 100 + int(m[1])), s)
    s = re.sub(r"\b15 (?:to|before) (\d+)\b", r"quarter to \1", s)
    s = re.sub(r"\b(?:a )?quarter past (\d+)\b", lambda m: str(int(m[1]) * 100 + 15), s)
    s = re.sub(r"\bhalf (?:past )?(\d+)\b", lambda m: str(int(m[1]) * 100 + 30), s)
    s = re.sub(r"\b(?:a )?quarter to (\d+)\b", lambda m: str(((int(m[1]) - 2) % 12 + 1) * 100 + 45), s)
    return re.sub(r"\b(\d+) o'clock\b", lambda m: str(int(m[1]) * 100), s)


def says_task(text, task):
    return all(re.search(rf"\b(?:{words})\b", text.lower()) for words in TASK_WORDS[task])


def facts_in(text, job):
    """Which of the five facts this line gives away, correctly and in full.

    The task only counts in its exact words, in any case: "Leave the side gate unlocked." starts a sentence (free run, calls 11 and 42).
    "Shane, open the gate!" tells the caller nothing.
    """
    s, found = _numbers_as_digits(text), set()
    numbers = {int(n) for n in re.findall(r"\b\d+\b", s)}
    if job.day.lower() in s:
        found.add("day")
    if job.clock in numbers:
        found.add("time")
    if job.price in numbers:
        found.add("price")
    if int(job.mobile) in numbers:
        found.add("address")
    if job.task.replace("he gets", "I get").lower() in text.lower():
        found.add("task")
    return found


WORDS = {**{v: k for k, v in SMALL.items()}, **{v: k for k, v in TENS.items()}}


def plain(job, fact, n=0):
    """The fact, said plainly, in words the voice can't misread. `n` picks one of a few wordings."""
    past = {15: f"quarter past {WORDS[job.hour]}", 30: f"half past {WORDS[job.hour]}",
            45: f"quarter to {WORDS[job.hour % 12 + 1]}"}[job.minute]
    clock = f"{WORDS[job.hour]} {WORDS.get(job.minute, 'forty-five')}"
    hundreds, rest = WORDS[job.price // 100], WORDS[job.price % 100]
    price, number = f"{'a' if hundreds == 'one' else hundreds} hundred and {rest} dollars", spoken(job.mobile)
    task = job.task.replace("he gets", "I get")
    before = "" if "before I get there" in task else "before I get there, "
    lines = {
        "day": [f"{job.day}. {job.day} {job.part}.", f"It's {job.day}, in the {job.part}.", f"{job.day}, mate. {job.day} {job.part}."],
        "time": [f"{past}. In the {job.part}, {past}.", f"{clock}. That's {past}.", f"{clock}, in the {job.part}."],
        "price": [f"{price}, all up.", f"{hundreds} {rest}. That's {price}.", f"it's {price}."],
        # Once a telling: twice in one breath was the call-67 complaint. Asked again, it goes out again, grouped and slower.
        "address": [f"my mobile's {number}.", f"it's {number}. Text me on that.", f"text me when you're home, yeah. {number}."],
        "task": [f"{before}I need you to {task}.", f"just {task}, yeah? That's all I need.", f"{before}you'll need to {task}."],
    }[fact]
    return re.sub(r"(^|[.?] )([a-z])", lambda m: m[1] + m[2].upper(), lines[n % len(lines)])


# "Quarter to eight means?", "in digits", "one eighty means?": what it means, in other words (call 67). Never "I mean the pipe".
MEANING = re.compile(r"(?<!\bi )\bmean(?:s|ing|t)?\b|\bin (?:digits|numbers|figures)\b|\b(?:four|fourteen) digits\b")


def meaning(job, fact, n=0):
    """The time or price in other words: "Quarter to eight is seven forty-five, in the morning." None for the other facts."""
    past = plain(job, "time").split(", ")[1].rstrip(".")
    clock, hundreds, rest = f"{WORDS[job.hour]} {WORDS.get(job.minute, 'forty-five')}", WORDS[job.price // 100], WORDS[job.price % 100]
    price = plain(job, "price").split(" dollars")[0].lower() + " dollars"
    lines = {"time": [f"{past} is {clock}, in the {job.part}.", f"{clock}, in the {job.part}. Same as {past}.",
                      f"In numbers, {clock}. That's {past}, in the {job.part}."],
             "price": [f"{hundreds} {rest} means {price}, all up.", f"{price}, all up. {hundreds} {rest} for short."]}.get(fact)
    return lines and re.sub(r"(^|[.?] )([a-z])", lambda m: m[1] + m[2].upper(), lines[n % len(lines)])


def short(job, fact):
    """The fact on its own, as it's read off the sheet."""
    return {"day": job.day, "time": plain(job, "time").split(", ")[1].rstrip("."), "price": plain(job, "price").split(" dollars")[0].lower(),
            "address": spoken(job.mobile), "task": job.task}[fact]


GROUPS = (("day", "time"), ("price",), ("address",))            # the order he gives them in; the task comes last, in `plain` words


def spoken(mobile):
    """'0491570156' as a tradie says it: 'oh-four-nine-one, five-seven-oh, one-five-six'."""
    word = {"0": "oh", **{str(n): w for w, n in SMALL.items() if 0 < n < 10}}
    return ", ".join("-".join(word[d] for d in part) for part in (mobile[:4], mobile[4:7], mobile[7:]))


def one_by_one(mobile):
    """'Oh, four, nine, one, five, seven, oh, one, five, six.': for the third ask, or "one by one". Still read as the mobile by `facts_in`."""
    return (", ".join("oh" if d == "0" else WORDS[int(d)] for d in mobile) + ".").capitalize()


def rough(job, group, n=0):
    """The facts the way he says them the first time: quick, in passing, as a tradie would."""
    past = plain(job, "time").split(", ")[1].rstrip(".")
    part = "arvo" if job.part == "afternoon" else job.part
    price = plain(job, "price").split(" dollars")[0].lower()
    where = spoken(job.mobile)
    lines = {
        "day": [f"I'll swing by {job.day} {part}, {past}.", f"I can squeeze you in {job.day} {part}, say {past}.",
                f"Reckon I'll get to you {job.day} {part}, {past}."],
        "price": [f"Your job'll be {price}, all up.", f"You're looking at {price} for your job, all up.", f"That's {price} all up, for your job."],
        "address": [f"Text me when you're home, mate: {where}.", f"My mobile's {where}, text me when you're in.",
                    f"Text me when you're home, yeah? It's {where}."],
    }[group[0]]
    return lines[n % len(lines)]


AGREEING = re.compile(r"\bleave\b|\bas is\b|\bthat's (?:right|it|correct|the go)\b|\bspot on\b|\bcorrect\b|\bexactly\b|\bdeal\b|\blocked in\b|\bbooked\b|\breal\b|"
                      r"\bi can do (?:that|it)\b|\bi'll (?:turn|shut|clear|move|put|leave|unlock|open)\b|\ball up\b|\bdollars\b|\bbucks\b")


# Promises nothing on the job makes: what the price covers, other work, bringing things (free call 16, 35; run 12 calls 12, 31, 42).
PROMISES = re.compile(r"\binclud\w*|\bparts and labou?r\b|\b(?:covers?|covered)\b|\b(?:we|i) (?:also )?(?:do|can do|handle|fix) (?:\w+ )?"
                      r"(?:renovations?|renos?|bathrooms?|kitchens?|roofs?|gas|electrical|tiling)\b|\b(?:i'll|i will|i can|i'd) (?:bring|grab|pick up)\b")


def not_small_talk(text, job):
    """Why this can't be small talk: any fact at all, even a true one, or agreeing to something the model can't know is true.

    Four 50-call runs showed why true facts are out too. The model put the right price on another job, and the visit's day on his career.
    What the world (line/world.py) says is true can be said: "twenty years", "about an hour".
    """
    text = true_to_world(text)
    s = _numbers_as_digits(text)
    bad = wrong_claims(text, job) + re.findall(r"\d+", s) + AGREEING.findall(s) + PROMISES.findall(s)
    bad += re.findall(rf"\b(?:{'|'.join([d.lower() for d in DAYS] + list(PART))}|{ROAD})\b", s)
    bad += [t for t, words in TASK_WORDS.items() if t == job.task and all(re.search(rf"\b(?:{w})\b", s) for w in words)]
    return list(dict.fromkeys(bad))


def wrong_claims(text, job):
    """Every day, time, number, street or task in `text` that isn't the job's own. Empty means nothing wrong was found.

    Tasks are matched by key words against the five we have. One the model makes up from nothing isn't caught here.
    """
    s, bad = _numbers_as_digits(text), []
    for day, part in re.findall(rf"\b({'|'.join(d.lower() for d in DAYS)}|sunday)\b(?: ({'|'.join(PART)})\b)?", s):
        if day != job.day.lower():
            bad.append(day)
        elif part and PART[part] != job.part:
            bad.append(f"{day} {part}")
    bad += [p for p in re.findall(rf"\b({'|'.join(PART)})\b", s) if PART[p] != job.part]
    bad += re.findall(r"\b(?:today|tonight|tomorrow|next week)\b", s)
    for phrase, minute in (("quarter past", 15), ("half past", 30), ("quarter to", 45)):
        if phrase in s and job.minute != minute:
            bad.append(phrase)
    for money in re.findall(r"\$(\d+)", s) + re.findall(r"\b(\d+) (?:bucks|dollars|all up)\b", s):
        if int(money) != job.price:
            bad.append(f"${money}")
    bad += [n for n in re.findall(r"\b\d+\b", s) if int(n) not in (job.price, int(job.mobile), job.clock)]
    # The price said where a time belongs: "Thursday arvo, one thirty" on a $130 job.
    if job.price % 100 < 60:
        bad += re.findall(rf"\b(?:day|morning|afternoon|arvo|there|(?<!looking )at|around|about|by)(?: ,)? {job.price}\b(?! (?:bucks|dollars|all up))", s)
    bad += LOOSE.findall(s) + re.findall(rf"\b(?:can't|won't|not) (?:do|make|come|be there|on)? ?{job.day.lower()}\b", s)
    if ORDERS.search(s) and not says_task(text, job.task):
        bad.append("an order that isn't the task")
    if re.search(rf"\b(?:no(?! (?:worries|stress|problems?|rush))|not(?! quite)|don't|forget|never)\b[^.!?]*\b(?:{TASK_WORDS[job.task][0]})\b", s):
        bad.append("not to do the task")
    if re.search(r"[^\x00-\u024f\u2000-\u206f]", text):        # the model once wrote a few words of Chinese spam
        bad.append("not English")
    return bad + [t for t in TASKS if t != job.task and says_task(text, t)]
