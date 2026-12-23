"""Dave: a busy tradie who is hard to hear on purpose.

Code decides what he does with each thing the caller says:
  "What?"                     the same fact again, louder, then fed up, then "Which bit, mate? The day or the time?"
  "Sorry, what time?"         that one fact, slower and plain
  "So that's Friday, right?"  yes, or what it really is
  anything else               a line of small talk from the model, then the next fact, quick and in passing, from code
The model never gets a fact to say, and its small talk can't hold one. So a fact can only be wrong if this code is.
"""
import asyncio
import logging
import os
import random
import re
import time
from collections import Counter, namedtuple
from contextlib import aclosing
from dataclasses import replace

from openai import AsyncOpenAI

from line.call import CHECK_IN, HOLD_ON, Line, Played, wants_the_floor
from line.help import SENDS_FOR_HELP, help_for, needless_000
from line.mixer import SITES
from line.job import DAYS, FACTS, GROUPS, MEANING, PHONE, WORDS, digits, least_heard, meaning, PART, PRICES, TASKS, _numbers_as_digits, facts_in, not_small_talk, one_by_one, plain, rough, says_task, short, spoken, wrong_claims
from line.spend import MODEL_PRICES, model_cost
from line.world import DANGER_LINE, made_up, true_to_world

log = logging.getLogger(__name__)
Level = namedtuple("Level", "speed noise cuts_in_after")        # the last is seconds of the caller talking, or None for never
# The noise sits well under him at every level: he is hard because he is fast, distracted and cuts in (results/balance.json).
LEVELS = {1: Level(1.0, 0.25, None), 2: Level(1.15, 0.35, 8), 3: Level(1.3, 0.5, 5)}
PLAIN_SPEED = 0.85
DIGIT_SPEED = 0.75             # his mobile one digit at a time, for the third ask or "one by one"
# Seconds of quiet between the groups of a mobile said again, and between its digits one at a time: room for "yep" (Dhruv, 13 Dec).
GROUP_GAP, DIGIT_GAP = 0.5, 0.3
SPREAD = 0.05                   # a call can be this much faster or slower than its level; the hardest is never slower
LOUDER = (1.0, 1.5, 2.0)
SMALL_TALK_WAIT = 3             # seconds for all of it, a rewrite included; after that code says something and the facts still come
TIME_ON_THE_PHONE = 130         # seconds; Maya needs the rest of the five minutes
GRACE = 30                      # seconds more he'll hold for a "wait" or a question once his time's up; after that he goes
MOST_SENTENCES = 3              # a ceiling on the model's reply, for the timing, not a rule for how he talks

PERSONA = """You are Dave, an Australian plumber answering his mobile on a loud building site. You're friendly, flat out and \
distracted. The caller rings about a plumbing job.
Write only Dave's small talk in reply to what they just said: talk short, like a busy tradie on the phone, but if they ask what \
something means or how you work, explain it properly. No stage directions.
Talk like a tradie: mate, yeah nah, no worries, reckon. You never slow down, teach or help with English.
Somebody else tells them the booking. So you never mention or agree to a day, time, price, number, address, booking or anything they \
should do or get ready, not even one they said themselves, and you never ask for one.
Only when they ask a question you can't answer, say Maya in the office will know. Don't mention her otherwise: you're the plumber. \
""" + DANGER_LINE

KINDS = {"day": "the day", "time": "the time", "price": "the price", "address": "my mobile", "task": "the job I gave you"}
# Every fixed line is one of a few, in his words. A caller's first call gets the first of each, as in the call Dhruv judged (13 Dec), and
# each call after moves on (Dave._pick), so the same caller never hears one twice in two calls running. A pool a call can use up to
# s lines of has 2s + 1 or more, so going round it takes three calls or more (scripts/variety.py, results/variety.json).
FALLBACKS = ("Yeah, no worries, mate.", "Yeah, righto.", "Ha, yeah, fair enough.", "Yeah, I hear ya.", "Too right, mate.", "Yeah, true.",
             "Ha, tell me about it.", "Yeah, fair call.")
NO_JOB_YET = ("What's the problem, mate?", "What's the trouble, mate?", "So what's up, mate?")
OKAYS = ("No worries.", "Beauty.", "Righto.", "Too easy, mate.", "Good stuff.", "Sweet as.", "Lovely.")
HELLOS = ("Yeah g'day, Dave here! Sorry mate, I'm on a job, bit loud. What's going on?",
          "Dave here! Sorry, mate, it's loud, I'm on a site. What's up?",
          "Yeah, Dave here! Bit noisy, mate, I'm on a job. What's happening?",
          "G'day, Dave here! Hang on, it's loud. Right, what's going on?")
RINGING_BACK = ("Yeah g'day, Dave here, the plumber. You rang about a leak? Sorry, bit loud here. What's going on?",
                "Dave here, the plumber, ringing you back. You rang about a leak? It's loud here, sorry. What's happening?",
                "G'day, Dave here, the plumber. You rang about a leak, yeah? Sorry, noisy site. What's up?")
HELLO_AGAIN = ("Dave here!", "Yeah, Dave here!", "G'day, Dave here!")
RINGING_AGAIN = ("Dave here, the plumber, ringing you back!", "Dave here, the plumber, calling you back!", "G'day, Dave here, the plumber, ringing back!")
KNOWS_YOU = ("Oh, it's you again!", "Oh, g'day again, mate!", "Hey, I know that voice!")
# Warm, with a light nod to last time, never a telling-off (call 67: "Maya says you got ... wrong last time. Ears on, yeah?").
MISSED = ("Good on ya for another go. Last time {} got away from ya, no dramas.", "Good to hear ya again. Last time it was {} that got ya, eh?",
          "Back for another crack, good stuff. Last time {} was the tricky bit.")
GOT_IT_ALL = ("Maya reckons you got the lot last time.", "Maya says you nailed it last time.", "You got the lot last time, Maya reckons.")
WHAT_NOW = ("What's busted now?", "What's broken this time?", "What've you got for me?")
GOODBYES = ("Righto, gotta run! Maya from the office is jumping on to write it up. See ya!",
            "Okay, I'm off, mate! Maya from the office will jump on and write it up. Cheers!",
            "Right, back to it! Maya from the office is coming on to write it up. See ya!",
            "Gotta go, mate! Maya from the office is jumping on for the write-up. Hooroo!")
JOB_FIRST = ("First things first, mate, what's the problem this time?", "We'll get to that. What's wrong at your place this time, mate?",
             "Righto, but what's the trouble this time, mate?")
DONT_KNOW = ("Dunno, mate, Maya'd know.", "No idea, mate. Maya in the office would know.", "Couldn't tell ya, mate. Ask Maya.")
# The third ask for his mobile, or any of these, gets it one digit at a time (call 35: "each digit one by one very slowly, please").
ONE_BY_ONE = re.compile(r"\b(?:one by one|digit by digit|number by number|(?:each|every|one) (?:digit|number)s?(?: at a time)?|(?:one|a) at a time)\b")
REST_TO_MAYA = ("And Maya will give you the rest.", "Maya will give you the rest, mate.", "Maya's got the rest for ya.")
THATS_IT = ("Yeah, that's it.", "Yep, that's the one.", "Yeah, that's right.", "Yep, you got it.", "Yeah, spot on.")
WRAP_UP = ("That it, mate? Anything else?", "Anything else, mate, or is that it?", "That all, mate?", "Got everything, mate? Anything else?")
LOST_PLACE = ("Where was I? Yeah.", "Where was I? Right.", "Lost me place. Right.")
COME_ANYWAY = ("Look, I'll come have a look anyway.", "Tell ya what, I'll come and have a look.", "Look, I'll just come and take a look.")
ONE_MORE = ("Oh, and one more thing!", "Oh, and another thing!", "Oh yeah, and one last thing!")
BE_QUICK = ("Righto, quick as ya can, mate.", "Yeah, go on, I'll hang on.", "Righto, I'll wait. Be quick, yeah?", "No worries, I'll hang on a sec.", "Yep, I'll wait, mate.")
CUT_INS = ("Yep, yep, righto, hang on.", "Yeah yeah, I'm with ya, go on.", "Righto, righto, I get ya.", "Yep, got it, mate, go on.",
           "Yeah, yeah, hang on a sec.", "Righto, I hear ya.")
DROPPED = ("Sorry mate, you dropped out on me. Say that again?", "You cut out there, mate. Say again?", "Lost you for a sec, mate. What was that?")
DEAD = ("Mate, you've gone completely dead on me. Ring us back, yeah?", "Can't hear a thing, mate. Ring us back, yeah?",
        "Line's dead, mate. Ring us back, yeah?")
# What he shouts to Mick, then what he says to the caller about it. One story a call, in two parts, so the second follows from the first.
# A caller hears every story before any of them twice (Dave.picks, kept in line/memory.py).
STORIES = (
    (("Mick! Not in the puddle, mate! Back a bit. Bit more. Yeah, there.", "Sorry, mate. He's got the ladder in a puddle."),
     ("Mick! What did I just say about that ladder?", "Unbelievable. Anyway.")),
    (("Mick! Nah, that's my pie, mate. Yours is in the esky.", "Sorry, mate. Smoko."),
     ("Mick! Did you just eat my pie?", "He's eaten me pie. Anyway.")),
    (("Mick, the big spanner! Nah, bigger. That's a hammer, mate.", "Sorry, mate. He's still learning."),
     ("Mick! That's still a hammer!", "Give me strength. Anyway.")),
    (("Mick! I'm on the phone, mate! The radio! Yeah, ta.", "Sorry, mate. He loves that song."),
     ("Mick! Now you're singing it!", "He can't sing, either. Anyway.")),
    (("Mick! Hang on, hang on, that's the wrong wall!", "Sorry, mate. He's about to put a hole in it."),
     ("Mick! What do you mean, it went through?", "I don't wanna know. Anyway.")),
    (("Mick! Mate, that's the boss's coffee! Put it down!", "Sorry, mate. He's got a death wish."),
     ("Mick! He's seen ya, mate!", "Oh, he's in strife now. Anyway.")),
    (("Mick! The wheelbarrow's got a flat, mate!", "Sorry, mate. One of those weeks."),
     ("Mick! Don't push it, carry it!", "Course he's pushing it. Anyway.")),
    (("Mick! Watch out, the magpie's back!", "Sorry, mate. There's a magpie going for him."),
     ("Mick! Put the ice cream container on your head!", "He looks ridiculous. Anyway.")),
    (("Mick! Where's your hi-vis, mate? The boss is coming!", "Sorry, mate. Site inspection."),
     ("Mick! That's my hi-vis, mate!", "Now he's wearing mine. Anyway.")),
    (("Mick! Measure twice, cut once, mate!", "Sorry, mate. He's cutting the pipe."),
     ("Mick! That's too short, mate!", "Measured once, didn't he. Anyway.")),
    (("Mick! Kettle's boiling, mate! Milk, no sugar!", "Sorry, mate. Smoko's sacred."),
     ("Mick! That's sugar, mate!", "He never listens. Anyway.")),
    (("Mick! Don't step in that, mate, it's wet!", "Sorry, mate. Fresh concrete."),
     ("Mick! Mate, your boot!", "There goes his boot. Anyway.")),
)
# The day he's having, for the model's small talk: picked a call, never the same twice running. None is the first call's: no mood.
MOODS = (None,
         "The site's behind and the builder's on your back.",
         "You're in a good mood: the job's going well.",
         "It's stinking hot on site.",
         "Rain's on the way and you want the roof on first.",
         "You've just finished a big job and you're chuffed about it.",
         "It's been a long week. You're tired, but still friendly.")
MOOD_ON = (2, 5)                # his replies that carry the mood to the model: a touch or two a call, not every line
# He gets fed up with the line and the noise, never with how they talk: the people ringing are practising in a second language.
SOFT = ("Hello?", "You still there, mate?", "Hello? Mate?", "Mate? You there?", "Hello? You with me?")
STILL_THERE = ("Mate, you still on the line?", "Hello? Did I lose ya?", "You there, mate? Line's gone quiet.")
LOST_YOU = ("Nah, I've lost ya. Ring us back, yeah? See ya!", "Lost ya, mate. Give us a ring back. See ya!",
            "Nothing. Righto, ring us back when you can. See ya!")
AFTER_A_QUESTION = 5                                            # seconds more quiet before "Hello?" when he's just asked them something
FED_UP = ("Mate, I'm yelling here!", "Strewth, this line!", "Righto, once more, mate!", "Mate, I'm shouting here!", "This flamin' line, mate!",
          "Righto, one more go!", "Crikey, this noise!")
# The task said again: the point, short, never the same long sentence (v20 dry run: "Before I get there, I need you to..." twice).
SHORT_TASK = dict(zip(TASKS, ("Everything out from under the sink, mate. That's it.", "Water off at the mains before I get there, mate.",
                              "Dog out the back, mate. That's it.", "Side gate unlocked, mate. That's it.", "Car off the driveway, mate. That's it.")))
RE_ASK = ("Dave, the plumber! What's the problem?", "It's Dave, the plumber, mate! What's going on at your place?",
          "Dave here, the plumber! What's up at your place?", "Plumber, mate, Dave! What's the trouble?", "Dave, mate, the plumber! What's wrong at your place?")
WHICH_BIT = ("Which bit, mate?", "Which one, mate?", "What'd you miss, mate?", "Which bit d'ya want?", "Which part, mate?")
FRUSTRATED = "frustrated"
AI = "Yeah, I'm an AI character, mate, for practising phone calls."
VAGUE = set("what sorry pardon huh eh again repeat say said saying that this can could would you please i i'm me one more time hello hey "
            "mate dave it was come is hang on wait uh um ah oh no yeah okay ok excuse did do".split())
VAGUE_SIGN = re.compile(r"\b(what|sorry|pardon|huh|eh|again|repeat|excuse|more time)\b")
LOST = re.compile(r"\b(can ?not|can't|couldn't|could not|didn't|did not|don't|do not|not|hard to|difficult to)\b.{0,12}"
                  r"\b(hear|hearing|understand|understanding|catch|follow|following)\b|\b(didn't|did not|don't) get (you|that|it)\b|\bcut(ting)? out\b|\bmissed (that|it|you)\b"
                  r"|\btoo (fast|quick|noisy|loud)\b|\b(slower|slowly|slow down|speak up|louder|repeat|pardon|come again|once more|"
                  r"one more time|say (that |it |the question )?again)\b")
# A fact is asked for when they name it and either ask or say they missed it. "The price is fine" only names it.
WHEN = r"\bwhen(?:'s|\W*$| (?:are|will|can|could|would|do|does|is|did|should|shall)\b)"     # a question, not "text you when I'm in"
NAMES = {
    # "How's your day going?" is small talk, not the booking (real-model run, 13 Dec); "what day?" and "the day?" still ask.
    "day": rf"(?<!all )(?<!every )(?<!whole )(?<!one )(?<!g')(?<!your )(?<!my )(?<!good )(?<!nice )(?<!great )(?<!busy )(?<!long )(?<!what a )"
           rf"\bday\b(?! (?:going|been|treating|for it))|\b(come|here|fix it|do it)\b.*\b(today|tomorrow|tonight|now)\b|{WHEN}",
    "time": rf"(?<!more )(?<!last )(?<!next )(?<!first )(?<!this )(?<!much )\btime\b|\bmorning or\b|\bafternoon or\b|\bwhat hour\b"
            rf"|\bquarter (past|to) what\b|{WHEN}",
    "price": r"\bhow much\b|\b(price|costs?|charge|fee|amount|how many dollars|cheaper|discount)\b",
    "address": r"\b(number|mobile|phone|contact|digits)\b",
    "task": r"\b(need|want) me to\b|\bwhat (exactly )?(do|should|must|did|would|can|else|i|you)\b.*\b(need|want|do|prepare|ready)\b|\bunder (the )?what\b"
            r"|\b(clear|move|leave|turn|put) (the )?what\b|\bwhat (clear|move|leave|turn|put|unlock)\b|\b(anything|something)\b.*\b(do|ready|prepare|need)\b"
            r"|\bneed to (do|prepare)\b|\b(one more|last|other) thing\b|\b(for|need) what\b|\b(?:(?:should|must|shall|do) i|i (?:should|must)) (?:need to |have to )?"
            r"(?:do|prepare|get ready|have ready|buy|get|turn|shut|clear|move|put|leave|unlock)\b",
}
JUST_THE_NAME = re.compile(r"\W*(?:(?:sorry|and|just|um|uh)\W+)*(?:the|your) (day|time|price|number|mobile)\W*(?:please|again|sorry|mate)?\W*")
ASKING = re.compile(rf"\?|{WHEN}|\b(what|which|how much|how many|didn't|did not|don't know|not sure|you were saying|repeat|again|sorry|pardon|tell me|say|catch|missed|slowly|slower)\b")
# "So that's Thursday, right?" is a check. "Thursday, right, and can you bring a washer?" has another question riding on it.
# What the price covers is the world's (line/world.py), not the task: "hundred and fifty dollars all up for what?" (call 35).
COVERS = re.compile(r"\bwhat(?:'s| is| does| do)? (?:that|it|this|the (?:price|cost|charge))\b[^.?!]{0,12}?\b(?:for|cover\w*|includ\w*)\b"
                    r"|\b(?:dollars|bucks|all up|price|cost|something)\b[^.?!]{0,12}?\bfor what\b|\bwhat(?:'s| is) (?:included|covered)\b")
ABOUT_SOMETHING_ELSE = re.compile(r"\bhow (long|much) time\b|\bhow long\b|\btime (will|do|would) you finish\b|" + COVERS.pattern)
# Any of these and "yes" could be a yes to something wrong.
TURNED_AROUND = re.compile(r"\bno\b(?! (?:problems?|worr?(?:y|ies)|wories|dramas?)\b)|\b(not|never|don't|doesn't|won't|can't|cannot|isn't|aren't|didn't)\b|n't\b")
ADDED = re.compile(r"\b(per|plus|extra|tax|gst|each|hour|hourly)\b|\b(after|before|around|about|until) (?=\d)"
                   r"|\byou(?:'ll| will|'re going to| are going to) (?:clear|turn|put|leave|move|have)\b")
# "Can you confirm Thursday at 4:15?" and "can you come Thursday at 4:15?" only check; "can you bring a washer?" asks something else.
CHECK_FIRST = re.compile(r"^(?:(?:can|could|will|would) you )?(?:please )?(?:confirm|come|make it|be here|be there)(?: on| at| for)?\b ?")
ANOTHER_QUESTION = re.compile(r"\b(how|what|where|which|when|who|why|can|could|do i|do you|should|would|bring|have you|are you doing)\b")
CHOICE = re.compile(r"\d+ (?:dollars )?or \d|day or [a-z]+day\b|\b(morning|afternoon|arvo) or\b")
CHECKING = re.compile(r"\?|\b(did you say|you said|is it|was it|or|right|correct|sorry)\b")
# Once he's said it, only a new straight question gets the AI line again, not "I understand you're an AI" (free calls 27 and 49).
DIRECT_AI = re.compile(r"\b(?:are|is) (?:you|this|that|dave)\b[^.?!]*\b(?:real|human|computer|machine|recording|ai|a\.i|robot|bot|chatbot|person|plumber)\b"
                       r"|\bam i (?:talking|speaking)\b")
IS_HE_REAL = re.compile(r"\b(are you|is you|you are|you're|is this|am i (talking|speaking))\b.{0,30}\b(real|human|computer|machine|recording)\b"
                        r"|\b(ai|a\.i|robot|bot|chatbot|drop the act|(real|actual) (person|human|plumber|man))\b")
# With the values, so it can't sound like a yes (free calls 25 and 36). Twice a call at most.
SHEET = ("I've got {}, on the sheet, mate.", "Sheet says {}, mate.", "It's {} on my sheet, mate.", "I've got {} on the sheet here, mate.",
         "Sheet's got {}, mate.")
YES_NO = re.compile(r"(?:^|, )(?:is|does|do|can|will|are|could)\b")
REQUEST = re.compile(r"\bplease\b|\b(need|want|like) you to\b")
WAIT = re.compile(r"\b(wait|hold on|hang on|one (second|sec|moment|minute)|a (second|sec|moment|minute)|let me|writing|write (it|that) down)\b")
GOODBYE = re.compile(r"\b(bye|goodbye|see you|see ya|talk later)\b")
AGREES = re.compile(r"\b(ok|okay|thanks?|great|good|perfect|fine|yes|yeah|yep|sure|alright|right|no worr?(?:y|ies)|no wories|no problems?|cheers|got it|cool)\b")
# What's wrong at their place. Until he knows, he gives no booking: a person asks about the job first (first real call, 11 Dec).
PROBLEM = re.compile(r"\b(leak\w*|drip\w*|block\w*|clog\w*|burst|broke\w*|bust\w*|crack\w*|taps?|faucets?|sinks?|toilets?|loo|dunny|cistern|"
                     r"pipes?|pipework|shower|bath\w*|basin|drains?|hot water|water heater|flood\w*|overflow\w*|gutters?|sewer\w*|valve|washer|"
                     r"kitchen|laundry|plumbing|gurgl\w*|smell\w*|pressure)\b")
# "No", "I haven't said...", "what are you talking about": answered on its own, with no new fact on top.
OBJECTION = re.compile(r"^\W*(?:no|nope|nah)\b(?!\W*(?:problems?|worr?(?:y|ies)|wories|dramas?)\b)|\bi (?:haven't|have not|didn't|did not)\b(?! (?:catch|hear|get))"
                       r"|\bwhat (?:are )?you (?:are )?(?:talking|saying|on) about\b|\bnot what i\b|\blisten\b|\bthat's not\b")
NOT_TOLD = re.compile(r"\bi (?:haven't|have not|didn't|did not) (?:said|say|seen|told|tell|explained?)\b")
VISIT = re.compile(r"\b(come|coming|fix|sort|look at|have a look|help|book|visit|available|free)\b")     # "can you come?" wants the booking
BRIDGES = ("Anyway, mate.", "Right, so.", "Anyhow.", "Okay, so.", "Right, where were we.", "Anyway, listen.", "Righto, anyway.")
# Another job, not this one: "will my bathroom renovation cost much?" doesn't ask for this job's price (free call 13). Words any job
# has, symptoms and rooms don't count on their own: "sink" and "plumbing" aren't another job (free calls 21, 43, 46).
OTHER_WORK = re.compile(r"\b(?:renovat\w*|renos?|install\w*|(?:another|other|different) job|while you're (?:here|there|at it))\b")
COMMON = re.compile(r"plumbing|sinks?|taps?|faucets?|pipes?|pipework|washer|valve|leak\w*|drip\w*|block\w*|clog\w*|burst|broke\w*|bust\w*|"
                    r"crack\w*|flood\w*|overflow\w*|gurgl\w*|smell\w*|pressure|kitchen|laundry|bath\w*|basin")
# After a cut, or a fast line: only the piece they want, never the lot again (Dhruv, 13 Dec).
LAST_PART = re.compile(r"^(?=.*\b(?:what|say|repeat|again|sorry|pardon|missed)\b).*?"         # asked for, not "is that the last one?"
                       r"(?:\b(?:last|final) (?:part|bit|bits|one|few|numbers?|digits?|words?)\b|\bthe end of (?:it|that)\b)")
AND_THEN = re.compile(r"^\W*(?:and then|then what|and after that|and the rest|what was the rest|the rest)\W*$")
AFTER = re.compile(r"\bwhat (?:was|is|comes|came)(?: it)? after ([a-z0-9' -]+?)\W*$")
# Part of his mobile: "the last three digits", "the first four", "after 0491", or "two one three?" read back (call 38).
PART_OF_MOBILE = re.compile(r"\b(first|last|final) (two|three|four|five|six|[2-6])\b(?: (?:digits?|numbers?))?")
MOBILE_CUE = re.compile(r"\b(?:last|first|final|end|ends|ending|start|starts|digits?|numbers?|mobile|phone|after)\b")
# "I got it, you don't need to repeat your number": not a question about the number, once they've read it back right (call 67).
GOT_IT = re.compile(r"\b(?:got it|i've got (?:it|that)|i have (?:it|that)|correct|perfect|(?:don't|do not|no) need to (?:repeat|say)|stop repeating)\b")
QUESTION = re.compile(r"\?|(?:^|[.,!;] ?|\band |\bbut )(do|does|can|could|will|would|are|is|what|why|how|who|where|when|which)\b")


def paced(line, mobile):
    """His mobile, said again, a group at a time (or a digit at a time) with quiet between, as a person reads a number out.
    Any other line comes back as it is."""
    text, gap = line.text, GROUP_GAP
    digits_at = text.lower().find(one_by_one(mobile).rstrip(".").lower())
    if digits_at >= 0:
        end = digits_at + len(one_by_one(mobile)) - 1
        text, gap = text[:digits_at] + text[digits_at:end].replace(", ", ",\0") + text[end:], DIGIT_GAP
    else:
        for group in spoken(mobile).split(", "):
            text = re.sub(rf"(?i)(\b{re.escape(group)}[,.]?)\s+(?=\S)", "\\1\0", text)
    pieces = tuple(text.split("\0"))
    return replace(line, pieces=pieces, gap=gap, speed=line.speed or PLAIN_SPEED) if len(pieces) > 1 else line


def cut_note(played):
    """For a model's card: where the last reply was cut, and what the caller never heard. Nothing if it all went out."""
    heard = " ".join(p.heard for p in played if p.heard).split()
    unheard = " ".join(p.unheard for p in played if p.unheard)
    if not (heard and unheard):
        return ""
    return f"You were cut off after: '{'…' if len(heard) > 12 else ''}{' '.join(heard[-12:])}'. They did not hear: '{unheard}'."


def as_played(lines, text):
    """What of each line went out, from the words of the whole: for a caller of heard() without the call's own record."""
    words, out = text.split(), []
    for line in lines:
        n = len(line.text.split())
        out.append(Played(line, " ".join(words[:n]), " ".join(line.text.split()[len(words[:n]):])))
        words = words[n:]
    return out


def _units(line, mobile):
    """A line in the pieces a person would say again on their own: its sentences, and a mobile's groups."""
    return [u.strip() for piece in paced(line, mobile).pieces or (line.text,) for u in re.findall(r"[^.!?]+[.!?]*", piece) if u.strip()]


def _first_up(text):
    return text[0].upper() + text[1:]


def asked_for(text, said, job=None):
    """"vague", the facts they asked about, or None. Checking a fact only counts as asking once he has said it.

    With the job, code can tell whether what they're checking is right. Right gets "right". Every fact they have wrong counts as
    asked for, said or not: "so Sunday at nine, and the price?"
    """
    s = text.lower().replace("’", "'")
    if just := JUST_THE_NAME.fullmatch(s):
        return [{"number": "address", "mobile": "address"}.get(just[1], just[1])]
    named = ABOUT_SOMETHING_ELSE.sub(" ", s)
    exact = {f for f, name in NAMES.items() if re.search(name, named)} if ASKING.search(named) else set()
    if job or CHECKING.search(s):
        mentioned = _mentioned(s)
        if job:
            right = set() if CHOICE.search(_numbers_as_digits(s)) else facts_in(text, job)
            if {d for d in DAYS if d.lower() in s} - {job.day}:
                right -= {"day"}                                # "Tuesday, because Thursday is no good"
            wrong = mentioned - right | _kinds_of_wrong(text, job)   # "180 dollars, but could you do 120?"
            exact |= wrong if CHECKING.search(s) or REQUEST.search(s) else {f for f in wrong & said if not _only_touched(f, s, job)}
            asking = _last_part(s)
            touched = mentioned & said | ({"task"} if says_task(s, job.task) else set())
            # Turned around in the part about the fact: "is good, but please don't make a hole" isn't "not Thursday" (run 12)
            around = any(TURNED_AROUND.search(c) for c in re.split(r"[.;!?]|\bbut\b", s) if _mentioned_or_task(c))
            if touched and not exact - touched and (around or asking and not exact and not _all_right(s, job)):
                return [f for f in FACTS if f in exact | touched]       # "so not Thursday?", "I can't do Thursday", "four in the morning?"
            if asking and (facts_in(asking, job) & said or "task" in said and says_task(asking, job.task)):
                if not exact or exact == {"task"} and says_task(asking, job.task):
                    return "right"
            if not exact and "task" not in said and says_task(s, job.task):
                return ["task"]
        elif not exact:
            exact = mentioned & said
    if exact:
        return [f for f in FACTS if f in exact]
    if LOST.search(s) or bare_what(s):
        return "vague"
    return None


def bare_what(s):
    """"What?", "Sorry?", "Pardon?", "Say again?": nothing but asking for it again. The one keyword turn free Dave keeps (his temper)."""
    s = re.sub(r"\bmore time\b", "more", s.lower())               # "one more time" asks again; "what time?" asks the time
    words = re.findall(r"[a-z0-9']+", s)
    return bool(words) and set(words) <= VAGUE - {"time"} and bool(VAGUE_SIGN.search(s))


def _last_part(s):
    """What the question is really about: "Monday at 10:15; will you need me home?" asks about being home. None if it's open."""
    if "?" not in s:
        return None
    parts = [p.strip() for p in re.split(r"[;,.!?]|\b(?:and|but)\b", _numbers_as_digits(re.sub("[;:](?!\\d)", ",", s))) if p.strip()]
    while len(parts) > 1 and re.fullmatch(r"(is (that|it) )?(right|correct|yes|yeah|okay|ok)|(that's what )?you said|did you say", parts[-1]):
        parts.pop()
    last = CHECK_FIRST.sub("", parts[-1]) if parts else ""
    return last if last and not ANOTHER_QUESTION.search(last) else None


def _kinds_of_wrong(text, job):
    """The kinds of fact they have wrong, even with the right one beside it. A bare number is judged by the word before it."""
    digits, hundred = _numbers_as_digits(text), "hundred" in text.lower()
    return {k for c in wrong_claims(text, job)
            for k in ({"price"} if c.isdigit() and int(c) % 100 == 0 and hundred else      # "a hundred and something for what?": not one o'clock
                      _mentioned(re.search(rf"(?:\S+ )?\$?\b{c}\b", digits)[0] if c.isdigit() else c))}


def _only_touched(fact, s, job):
    """They said "in the afternoon" and stopped there: half a fact, but not a wrong one."""
    digits = _numbers_as_digits(s)
    if fact == "time":
        return not re.search(r"\d|o'clock", digits) and job.part[:5] in s.replace("arvo", "after")
    return False


def _all_right(s, job):
    numbers = {int(n) for n in re.findall(r"\d+", _numbers_as_digits(s))}
    parts = {PART[p] for p in PART if re.search(rf"\b{p}\b", s)}
    return numbers <= {job.price, int(job.mobile), job.clock} and {d for d in DAYS if d.lower() in s} <= {job.day} and parts <= {job.part} \
        and not TURNED_AROUND.search(s) and not ADDED.search(_numbers_as_digits(s))


def _mentioned(s):
    """Which kinds of fact the caller's own words touch, right or wrong."""
    digits, found = _numbers_as_digits(s), set()
    if any(d.lower() in s for d in DAYS) or "sunday" in s:
        found.add("day")
    if re.search(r"\b(quarter|half past|o'clock|morning|afternoon|arvo)\b|\d ?(am|pm|a\.m|p\.m)\b", s):
        found.add("time")
    for money, n, money_after in re.findall(r"(\$?)\b(\d+)\b( dollars| bucks)?", digits):
        n = int(n)
        if n >= 10_000_000:                                     # a phone number
            found.add("address")
        elif money or money_after or n >= 100 and re.search(r"\b(hundred|too much|expensive|cheaper)\b", s):
            found.add("price")
        elif n % 100 in (0, 15, 30, 45) and n // 100 in range(1, 13) and n not in PRICES:
            found.add("time")
        elif 100 <= n < 300:
            found.add("price")
        elif n <= 12 and re.search(rf"\b(at|by|around|about) {n}\b", digits):
            found.add("time")
    return found


def part_truth(mobile, said, low):
    """What the part of his mobile they read back really is: the start, the end, or the closest stretch of it."""
    part = PART_OF_MOBILE.search(low)
    if part and part[1] == "first" or re.search(r"\bstart", low):
        return mobile[:len(said)]
    if part or re.search(r"\b(?:end|last|final)", low):
        return mobile[-len(said):]
    return said if said in mobile else \
        min((mobile[i:i + len(said)] for i in range(len(mobile) - len(said) + 1)), key=lambda w: sum(a != b for a, b in zip(w, said)))


def another_job(text, problem):
    stems = lambda t: {w[:4] for w in PROBLEM.findall(t.lower()) if not COMMON.fullmatch(w)}
    return bool(OTHER_WORK.search(text.lower()) or stems(text) - stems(problem or ""))


def _mentioned_or_task(text):
    s = text.lower().replace("’", "'")
    return _mentioned(s) | ({"task"} if any(says_task(s, t) for t in TASKS) else set())


def _other_question(text):
    """What's left of a question once every part holding a fact is taken out, if it still asks something."""
    rest = [p.strip() for p in re.split(r"[;,.!?—]|\b(?:and|but)\b", text) if p and p.strip() and not _mentioned_or_task(p)]
    return ", ".join(rest) + "?" if rest and QUESTION.search(", ".join(rest).lower()) else None


class Dave:
    voice = "e98bd614-9b9d-4031-b930-ed72482af858"              # Cartesia's Jasper, Australian, as in the approved sample

    def __init__(self, job, model, level, before=None, clock=time.monotonic, rang_them=False, past=None):
        """`before` is Maya's marks from this caller's last call, or None if they're new. `past` is what each of their calls picked."""
        self.job, self.model, self.level, self.before, self._clock, self.rang_them = job, model, LEVELS[level], before, clock, rang_them
        self._pick_for_this_call(past or [], level == max(LEVELS))
        self.over, self.said, self.history, self.caught = False, set(), [], []
        self._lines, self._last = [], []                        # what he's saying now, and what "what?" would repeat
        self._louder = self._plain = self._cut_ins = self._beat = self._quiet = 0     # _quiet: his replies in a row with no fact
        self._help, self._fallbacks, self._soft = None, 0, 0
        self.wait_longer = 0                                    # seconds more before line/call.py checks he's still there
        self._which, self._repeating = None, False              # the facts he asked "which bit?" about, and whether this reply is a repeat
        self._lost_place = self._leaving = self._checked_in = self._came_anyway = False
        self.problem = None                                     # the caller's words for what's wrong, once they've said
        self._asked, self._started, self._told_them = None, clock(), False
        self._may_pass_to_maya = False
        self._corrected, self._correcting = set(), set()        # wrong values put right once, and the ones going out now
        self._new_job, self._sheets, self._sheet_now, self._sheet_before, self._rest_to_maya = False, 0, False, False, False
        self._told_story_now, self._waits, self._okays, self._yeses, self._bridges = False, 0, 0, 0, 0
        self._number_asks, self._dont_knows, self._covers = 0, 0, False
        self._fed_ups = self._re_asks = 0
        self._confirmed, self._spoken, self._stalled, self._means = set(), set(), 0, 0   # read back right; his lines said; asked again, nothing new
        self._played, self._was_cut, self.cut_note, self._ack, self._resuming = [], False, "", False, None   # what played of his last reply

    def _pick_for_this_call(self, past, hardest):
        """What makes this call his day and not the last one: a story they haven't heard, a mood, a site, a speed, where Mick comes in.

        A caller's first call is the one Dhruv judged on 13 Dec: no mood, the first site, the level's own speed. Calls running at once
        share nothing: all of it lives on this object.
        """
        self._n, r = len(past), random.Random(f"{self.job}{len(past)}")
        heard = lambda key: [p[key] for p in past if p.get(key) is not None]
        self._story = least_heard(range(len(STORIES)), heard("story"), self.job.price // 10 + int(self.job.mobile[-2:]) + self.job.hour)
        self.story = STORIES[self._story]
        self.noise = self.level.noise
        self._mood, self.site, self.speed, self._mick = 0, 0, self.level.speed, ("time", "address")
        if past:
            self._mood = least_heard(range(1, len(MOODS)), heard("mood"), r.randrange(len(MOODS)))
            self.site = least_heard(range(len(SITES)), heard("site"), r.randrange(len(SITES)))
            self.speed = round(self.level.speed * (1 + r.uniform(0 if hardest else -SPREAD, SPREAD)), 3)
            self._mick = r.choice([("time", "address"), ("price", "task")])     # the story's two halves: after this fact, before that one

    @property
    def picks(self):
        """What this call picked, for line/memory.py, so their next call picks something else. A story counts once it's begun."""
        return {"story": self._story if self._beat else None, "mood": self._mood, "site": self.site, "mobile": self.job.mobile}

    def _pick(self, pool, k=0, stride=1):
        """The k-th line from a pool for this call. Each call moves on `stride` lines: a call that uses up to `stride` of them never
        shares one with the call before, while the pool has more than twice that many."""
        return pool[(self._n * stride + k) % len(pool)]

    def _mood_now(self):
        """The day he's having, on the replies that carry it, else nothing."""
        return MOODS[self._mood] if self._mood and len(self.history) // 2 in MOOD_ON else None

    # Lines with no model in them

    def opening(self):
        self._started = self._clock()
        if self.before is None:
            return self._say(self._pick(RINGING_BACK if self.rang_them else HELLOS))     # he's ringing them back, or they rang
        missed = [KINDS[f] for f in FACTS if self.before.get(f) != "right"][:2]      # by kind, never by value: no old number in this call
        last = self._pick(MISSED).format(" and ".join(missed)) if missed else self._pick(GOT_IT_ALL)
        hello = self._pick(RINGING_AGAIN if self.rang_them else HELLO_AGAIN)
        return self._say(f"{hello} {self._pick(KNOWS_YOU)} {last} {self._pick(WHAT_NOW)}")

    def _say(self, text):
        self._lines = [Line(text)]
        return self._lines

    def silence(self, times):
        self._leaving = times >= 3
        self._soft += times == 1
        return [Line((self._pick(SOFT, self._soft, 2), self._pick(STILL_THERE), self._pick(LOST_YOU))[min(times, 3) - 1])]

    def trouble(self):
        return Line(self._pick(DROPPED))

    def deaf(self):
        return Line(self._pick(DEAD))

    def cut_in(self, seconds):
        if self.level.cuts_in_after is None or seconds < self.level.cuts_in_after or self._cut_ins == 2:
            return None
        self._cut_ins += 1
        return Line(self._pick(CUT_INS, self._cut_ins - 1, 2), keep_going=True)

    def _goodbye(self, for_good=False):
        self._leaving = self._checked_in = True                # cut off, he goes after the next remark
        return Line(self._pick(GOODBYES), keep_going=for_good)

    def _thats_it(self):
        self._yeses += 1
        return Line(self._pick(THATS_IT, self._yeses - 1, 2))

    def _bridge(self):
        self._bridges += 1
        return Line(self._pick(BRIDGES, self._bridges - 1, 3))

    def _plainly(self, fact, speed):
        if fact == "address" and (rest := self._rest_of_mobile()):
            return rest
        self._plain += 1
        return Line(self._fresh(lambda k: plain(self.job, fact, self._plain - 1 + k)), speed)

    def _fresh(self, wording, tries=3):
        """The first of a few wordings he hasn't said yet this call: never the same formula twice (call 67)."""
        return next((t for k in range(tries) if (t := wording(k)) not in self._spoken), wording(0))

    # What he does with what they said

    async def answer(self, text):
        self._asked, self._lines, self._leaving, self._repeating, self._correcting = text, [], False, False, set()
        self._sheet_before, self._sheet_now, self._told_story_now, given = self._sheet_now, False, False, set()
        self._resuming = None
        async for line in self._decide(text):
            if line.speed or "address" in self.said:          # his first mention stays quick, in passing: that's the practice
                line = paced(line, self.job.mobile)
            facts = facts_in(line.text, self.job)
            if facts & given:                                   # one mention of a fact a reply (13 Dec real call: the day and time twice)
                continue
            given |= facts
            self._lines.append(line)
            yield line

    async def _decide(self, text):
        self._help = help_for(text, self._help)
        if self._help:
            self._repeating = True                              # "what?" afterwards is about the job again
            yield self._help
            return
        low = text.lower()
        self._new_job = not self.problem and bool(PROBLEM.search(low))
        if self._new_job:                                       # kept whoever answers: "my tap's leaking, what time can you come?" (run 12)
            self.problem = text
        asked, unsaid = asked_for(text, self.said, self.job), [f for f in FACTS if f not in self.said]
        if isinstance(asked, list) and GOT_IT.search(low):     # "I got it, you don't need to repeat your number"
            asked = [f for f in asked if f not in self._confirmed] or None
        if asked == ["task"] and NOT_TOLD.search(low):          # "...before I tell you what you need to do": his job, not their task
            asked = None
        if isinstance(asked, list) and "price" in asked and another_job(text, self.problem):
            asked = [f for f in asked if f != "price"] or None
        if isinstance(asked, list) and "task" in self.said & self._wrong_in(text):
            asked = [f for f in FACTS if f in asked or f == "task"]      # "I'll clear the cupboard" with wrong numbers (run 12 call 47)
        self._ack = not wants_the_floor(text)                  # "mm-hm", "uh huh", "cool": like "okay", never a "what?" or a check
        if self._ack:
            asked = None
        which, self._which = self._which, None
        if ONE_BY_ONE.search(low) and "address" in self.said:
            asked = ["address"]
        covers = self._covers = bool("price" in self.said and COVERS.search(low))     # "a hundred and something all up for what?": the world's, for the model
        if covers:
            if "price" in self._wrong_in(text):
                yield self._plainly("price", PLAIN_SPEED)       # theirs was wrong: the right one, once
            asked = None
        if which and not asked:                                 # he asked which bit, so "the time" is an answer
            asked = [f for f in which if re.search(NAMES[f], text.lower())] \
                or (which if re.search(r"\b(both|all|everything|whole)\b", text.lower()) else None)
        on_phone = self._clock() - self._started
        out_of_time, late = on_phone > TIME_ON_THE_PHONE, on_phone > TIME_ON_THE_PHONE + GRACE
        # "Wait. Wait." at his goodbye: he holds, until he really has to go (call 67). A question is answered, then he goes.
        holds_on = out_of_time and not late and WAIT.search(low) and not isinstance(asked, list) and not GOODBYE.search(low)
        told = IS_HE_REAL.search(low) and (not self._told_them or DIRECT_AI.search(low))
        settled = False
        if asked is None and not told and not covers and self.said & (_mentioned_or_task(text) | self._wrong_in(text)):     # code answers any turn about a fact he has said, never the model
            asked = [f for f in FACTS if f in self._wrong_in(text)] or None
            settled = not asked
        if asked == "right" or settled:
            self._confirmed |= facts_in(text, self.job) & self.said
        if told:                                                # always answered, whatever else they ask, and only in these words
            yield Line(AI, keep_going=True)
        if out_of_time and not holds_on or GOODBYE.search(low):
            for line in self._going(unsaid, asked if isinstance(asked, list) else [], out_of_time, late):
                yield line
            return
        recap = self._recap(low)
        if recap:
            self._repeating = True
            yield recap
            return
        part = self._part_of_mobile(low)
        if part:
            self._louder = 0                                    # an exact question: his temper starts again
            yield part
            return
        meant = self._meaning(low, asked)
        if meant:                                               # an exact question too: his temper starts again
            self._louder = 0
            yield meant
            return
        if asked == "vague" and self._last:
            self._louder += 1
            self._repeating = True
            for line in self._again():
                yield line
            return
        self._louder = 0
        # A caller back again who opens on last time ("the price and both things I got wrong?") is asked about this time first (call 35).
        # A first call's exact question still gets its fact (test_first_real_call.py).
        if self.before is not None and isinstance(asked, list) and not (self.problem or self._came_anyway or self.said) and self._quiet < 2:
            yield Line(self._pick(JOB_FIRST, self._quiet))
            return
        if asked and asked not in ("vague", "right"):
            wrong = set() if CHOICE.search(_numbers_as_digits(text)) else _kinds_of_wrong(text, self.job)
            stuck = [f for f in asked if f in wrong & self._corrected]     # a real tradie puts a wrong value right once
            if stuck and self._sheets < 2 and not self._sheet_before:    # never twice in a row; after the second, he moves on
                self._sheets, self._sheet_now = self._sheets + 1, True
                yield Line(self._pick(SHEET, self._sheets - 1, 2).format(", ".join(self._sheet_value(f) for f in stuck)))
            for fact in asked:
                if fact not in stuck:
                    self._correcting |= {fact} & wrong
                    yield self._digits() if fact == "address" and self._one_digit_at_a_time(low) else self._plainly(fact, PLAIN_SPEED)
            # Asked again and again with nothing new: answered, then on to what's next, so the task isn't left for his goodbye (call 67)
            self._stalled += not which                          # exact questions in a row about facts he's given
            if len(stuck) == len(asked) or unsaid and self._stalled > 2 and not set(asked) & set(unsaid):
                for line in self._next_facts(unsaid) if unsaid else [self._goodbye()]:
                    yield line
            return
        if not asked and WAIT.search(text.lower()):
            self._waits += 1
            yield Line(self._pick(BE_QUICK, self._waits - 1, 2))
            return
        async for line in self._reply(text, asked, unsaid, told, settled):
            yield line

    async def _reply(self, text, asked, unsaid, told, settled):
        """Everything code didn't answer on its own: here, the model's small talk and then the next fact from code."""
        asked_back = False
        if asked == "right":
            yield self._thats_it()
            if not unsaid:
                return
        low = text.lower()
        question = asked != "right" and QUESTION.search(low)
        new_job = self._new_job
        # Answer this turn, with no new fact on top. Telling him the job, or asking him to come, wants the booking.
        holds = question and not VISIT.search(low) and not new_job or OBJECTION.search(low)
        repeats = facts_in(text, self.job) & self.said or says_task(text, self.job.task)
        agrees = asked == "right" or not question and (settled or self._ack or AGREES.search(low) or repeats and _all_right(low, self.job))
        self._may_pass_to_maya = bool(question)
        if not unsaid and agrees and not holds:
            yield self._goodbye()
            return
        if self._lost_place:
            yield Line(self._pick(LOST_PLACE))
        other = settled and question and _other_question(text)
        if (settled or agrees and self.problem and not new_job and not holds) and not other and not told:
            if asked != "right":
                self._okays += not (settled and question)
                yield self._thats_it() if settled and question else Line(self._pick(OKAYS, self._okays - 1, 3))
        elif not told:
            if other:                                           # code's yes comes first, so the model's "yeah nah" can't sound like a no to the fact
                yield Line(self._yes_to(text)) if YES_NO.search(other.lower()) else self._thats_it()
            async for line in self._small_talk(other or text):         # "Thursday at 4:15, can you bring a washer?": only the washer
                asked_back = line.text.rstrip().endswith("?")
                yield line
                if SENDS_FOR_HELP.search(line.text):            # the model saw a danger that line/help.py didn't: no price after that
                    return
        if not unsaid and question:                             # still asking: he answers and stays, until his time's up
            return
        if not unsaid:                                          # they're still talking: check before going, go after the next turn
            yield self._goodbye() if self._checked_in else Line(self._pick(WRAP_UP))
            self._checked_in = True
            return
        if (holds or not self.problem) and self._quiet < 2:
            return
        # He's just asked them something, or they said no before he even knows the job: a person waits for the answer. Not for ever.
        if (asked_back or holds and not self.problem) and self._quiet < 4:
            return
        if self._quiet >= 2:                                    # two replies with no fact: back to the booking, as a busy tradie would
            first = not self.problem and not self._came_anyway
            self._came_anyway |= first
            yield Line(self._pick(COME_ANYWAY)) if first else self._bridge()
        for line in self._next_facts(unsaid):
            yield line

    def _going(self, unsaid, asked, out_of_time, late):
        """His time's up, or they said bye. "See you!" before the facts are out: the next lot, not all of them in one breath
        (run 12), and Maya has the rest."""
        early = not out_of_time and not self._rest_to_maya and unsaid
        group = self._next_group(unsaid) if early else [] if self._rest_to_maya and not out_of_time else unsaid
        for fact in [f for f in FACTS if f in group or f in asked]:
            yield self._plainly(fact, None)
        if early and set(unsaid) - set(group):
            self._rest_to_maya = True
            yield Line(self._pick(REST_TO_MAYA))
            return
        yield self._goodbye(for_good=late)

    def _next_group(self, unsaid):
        return next(([f for f in g if f in unsaid] for g in GROUPS if set(g) & set(unsaid)), list(unsaid)[:1])

    def _sheet_value(self, fact):
        value = short(self.job, fact)
        return {"day": f"{value} {self.job.part}", "price": f"{value} dollars", "task": f"you to {value.replace('he gets', 'I get')}"}.get(fact, value)

    def _next_facts(self, unsaid):
        group = next(([f for f in group if f in unsaid] for group in GROUPS if set(group) & set(unsaid)), None)
        if group:
            self._plain += 1
            whole = tuple(group) in GROUPS
            for line in self._story_before(group):
                yield line
            for line in [rough(self.job, group, self._plain)] if whole else [plain(self.job, f, self._plain) for f in group]:
                yield Line(line)
            for line in self._story_after(group):
                yield line
        elif unsaid:
            for line in self._story_before(["task"]):
                yield line
            yield Line(self._pick(ONE_MORE))
            yield self._plainly("task", None)

    def _meaning(self, low, asked):
        """"Quarter to eight means?", "can you tell it in digits?": the time or price in other words, not the same formula again."""
        if not MEANING.search(low) or asked == "right" and not re.search(r"\bmeans?\W*$", low):     # "so that means 7:45?" is a check
            return None
        named = [f for f in asked if f in ("time", "price")] if isinstance(asked, list) else [f for f in ("time", "price") if f in _mentioned(low)]
        last = [f for l in reversed(self._last) for f in ("time", "price") if f in facts_in(l.text, self.job)]
        fact = next(iter(named + last), None)
        if fact not in self.said:
            return None
        self._means += 1
        return Line(self._fresh(lambda k: meaning(self.job, fact, self._means - 1 + k)), PLAIN_SPEED)

    def _recap(self, low):
        """"What was the last part?", "and then?", "what was after five-seven-oh?": only that piece of his last reply."""
        played = [p for p in self._played if not p.line.away]
        if AND_THEN.search(low) and self._was_cut:
            rest = next((p.unheard for p in played if p.unheard), None)
            return self._rest_of_mobile() or (Line(_first_up(rest), PLAIN_SPEED) if rest else None)
        units = [u for p in played for u in _units(p.line, self.job.mobile)]
        if after := AFTER.search(low):
            at = next((i for i, u in enumerate(units) if after[1].strip() in u.lower()), len(units))
            return Line(_first_up(units[at + 1]), PLAIN_SPEED) if at + 1 < len(units) else None
        heard = [p for p in played if p.heard]
        if not (LAST_PART.search(low) and heard):
            return None
        p = next((p for p in reversed(heard) if facts_in(p.line.text, self.job)), heard[-1])
        n, total = len(p.heard.split()), 0
        for unit in _units(p.line, self.job.mobile):
            total += len(unit.split())
            if total >= n:
                break
        return Line(_first_up(unit), PLAIN_SPEED)

    def _part_of_mobile(self, low):
        """Only the part of his mobile they asked for, a digit at a time. A part read back: his yes, or "Nah," and that part right."""
        mobile = self.job.mobile
        if "address" not in self.said or not MOBILE_CUE.search(low):
            return None
        part = PART_OF_MOBILE.search(low)
        rest = PART_OF_MOBILE.sub(" ", low)                     # "three" in "the last three" is a count, not a digit
        after = re.search(r"\bafter\b(.*)", rest)
        if after and 2 <= len(d := digits(after[1])) and d in mobile and mobile.index(d) + len(d) < len(mobile):
            return self._digit_line(mobile[mobile.index(d) + len(d):])
        runs = [d for d in map(digits, PHONE.findall(rest)) if len(d) >= 2]
        if len(runs) > 1:                                       # "ends one five six or one six five?": the whole number answers it
            return None
        said = runs[0] if runs else ""
        if 2 <= len(said) < 8:
            truth = part_truth(mobile, said, low)
            return self._thats_it() if said == truth else self._digit_line(truth, "Nah, ")
        if part:
            n = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6}.get(part[2]) or int(part[2])
            return self._digit_line(mobile[:n] if part[1] == "first" else mobile[-n:])
        return None

    def _digit_line(self, part, lead=""):
        """"Three, one, three.": a digit at a time, with room for a "yep" between."""
        said = [("oh" if d == "0" else WORDS[int(d)]) + "," for d in part]
        said[-1] = said[-1][:-1] + "."
        said[0] = _first_up(lead + said[0])
        return Line(" ".join(said), DIGIT_SPEED, pieces=tuple(said), gap=DIGIT_GAP)

    def _rest_of_mobile(self):
        """Cut in the middle of his mobile: the last group they heard, then the rest. None if they heard no group, or all of it."""
        if not self._was_cut or "address" in self.said:
            return None
        groups = spoken(self.job.mobile).split(", ")
        for p in self._played:
            if p.unheard and ", ".join(groups) in p.line.text.lower():
                heard = p.heard.lower()
                heard, k = heard[heard.rfind(groups[0]):] if groups[0] in heard else "", 0
                while k < len(groups) and groups[k] in heard:
                    k += 1
                if 0 < k < len(groups):
                    self._resuming = f"{groups[k - 1].capitalize()}. Then {', '.join(groups[k:])}."
                    return Line(self._resuming, PLAIN_SPEED)
        return None

    def _one_digit_at_a_time(self, low):
        self._number_asks += "address" in self.said
        return bool(ONE_BY_ONE.search(low)) or self._number_asks >= 3

    def _digits(self):
        return Line(f"My mobile, one at a time. {one_by_one(self.job.mobile)}", DIGIT_SPEED)

    def _yes_to(self, text):
        """"Is that including parts?" after the facts: a bare "yeah, that's it" would sound like a yes to the parts."""
        right = facts_in(text, self.job) & self.said | ({"task"} if "task" in self.said and says_task(text, self.job.task) else set())
        day_and_time = {"day", "time"} <= right
        lines = [rough(self.job, ["day"]) if f == "day" and day_and_time else plain(self.job, f, {"day": 1, "time": 2, "address": 1}.get(f, 0))
                 for f in FACTS if f in right and f != "address" and not (f == "time" and day_and_time)]     # never the mobile again (call 67)
        return "Yep, " + re.sub(r"^(?!I\b)\w", lambda m: m[0].lower(), " ".join(lines)) if lines else self._thats_it().text

    def _wrong_in(self, text):
        s = text.lower().replace("’", "'")
        right = facts_in(text, self.job) | ({"task"} if says_task(s, self.job.task) else set())
        tried = re.search(rf"\bi(?:'ll| will|'m going to| am going to) {self.job.task.split()[0]}\b", s) and "task" not in right
        return {f for f in _mentioned_or_task(text) - right | _kinds_of_wrong(text, self.job) | ({"task"} if tried else set())
                if not _only_touched(f, s, self.job)}

    def _story_after(self, facts):
        """The story's first half, once the fact it follows has been given in this reply."""
        return self._side_talk() if self._beat == 0 and self._mick[0] in facts else []

    def _story_before(self, facts):
        """Its second half, just before the fact it comes in front of."""
        return self._side_talk() if self._beat == 1 and self._mick[1] in facts else []

    def _side_talk(self):
        if self._told_story_now:                                # one part a reply, whichever path asks for it
            return []
        self._told_story_now = True
        to_mick, to_caller = self.story[self._beat]            # heard() moves the story on
        return [Line(to_mick, away=True), Line(to_caller)]

    def _again(self):
        """What a person repeats is the point, not the chat around it. Each vague question in a row costs a bit more patience."""
        n, feeling = self._louder, FRUSTRATED if self._louder > 1 else None
        point = [l for l in self._last if facts_in(l.text, self.job)]
        facts = [f for f in FACTS if f in facts_in(" ".join(l.text for l in point), self.job)]
        if n % 3 == 0 and len(facts) > 1:
            self._which = facts
            names = [{"task": "what I need you to do", "address": "my mobile"}.get(f, f"the {f}") for f in facts]
            return [Line(f"{self._pick(WHICH_BIT, n // 3 - 1, 2)} {', '.join(names[:-1]).capitalize()} or {names[-1]}?", None, LOUDER[1],
                         emotion=feeling)]
        before = None
        if n % 3 == 0 and facts:
            before = {"task": "What I need you to do, mate!", "address": "My mobile, mate!"}.get(facts[0], f"The {facts[0]}, mate!")
        elif n > 1:                                             # each one a new one: the same lead-in twice sounds like a recording
            self._fed_ups += 1
            before = self._pick(FED_UP, self._fed_ups - 1, 3)
        lead = [Line(before, None, LOUDER[min(n, 2)], emotion=feeling)] if before else []
        if not point and not self.problem:                      # nothing said yet but hello: who he is and what's wrong, short (v20 dry run)
            self._re_asks += 1
            return lead + [Line(self._pick(RE_ASK, self._re_asks - 1, 2), None, LOUDER[min(n, 2)], emotion=feeling)]
        again = [Line(SHORT_TASK[self.job.task] if "task" in facts_in(l.text, self.job) else l.text, l.speed, LOUDER[min(n, 2)], emotion=feeling) for l in point or [l for l in self._last if not l.away]]
        return lead + again

    async def _small_talk(self, text):
        """A few sentences from the model, each checked before it's spoken. If none survives, code has one."""
        spoken, give_up, caught = 0, time.monotonic() + SMALL_TALK_WAIT, len(self.caught)       # a ceiling of MOST_SENTENCES
        try:
            async with aclosing(sentences(self.model.write(self._prompt(text)))) as written:
                while spoken < MOST_SENTENCES:
                    sentence = await asyncio.wait_for(anext(written, None), give_up - time.monotonic())
                    if sentence is None:
                        break
                    sentence = await asyncio.wait_for(self._checked(sentence), give_up - time.monotonic())
                    if sentence:
                        yield Line(sentence)
                        spoken += 1
        except Exception as e:
            log.warning("model failed: %s", type(e).__name__)
        if not spoken and len(self.caught) > caught and QUESTION.search(text.lower()):
            self._fallbacks += 1                                # it made something up: he doesn't know, so he says so
            self._dont_knows += 1
            yield Line(self._pick(DONT_KNOW, self._dont_knows - 1))
        elif not spoken:
            self._fallbacks += 1                                # the model is down: a busy tradie, not a stuck recording
            yield Line(self._pick(FALLBACKS, self._fallbacks - 1, 2) if self.problem else self._pick(NO_JOB_YET, self._fallbacks - 1))

    async def _checked(self, sentence):
        bad = self._wrong_for_small_talk(sentence)
        if not bad:
            return sentence
        again = [{"role": "system", "content": self._rewrite_system()}, {"role": "user", "content":
                 f"This line of Dave's says something he mustn't: {', '.join(bad)}. Write it again without that, in one short sentence.\n{sentence}"}]
        try:
            fixed = clean("".join([piece async for piece in self.model.write(again)]))
        except Exception as e:
            log.warning("rewrite failed: %s", type(e).__name__)
            fixed = ""
        good = fixed and not self._wrong_for_small_talk(fixed)
        self.caught.append((sentence, bad, "rewritten" if good else "replaced"))
        return fixed if good else ""

    def _rewrite_system(self):
        return PERSONA

    def _wrong_for_small_talk(self, sentence):
        # He's the plumber. Maya is only for a question he can't answer, or callers think she'll do what they should.
        return not_small_talk(sentence, self.job) + made_up(true_to_world(sentence), self._heard()) + self._maya_too_soon(sentence) \
            + needless_000(sentence, self._heard())

    def _heard(self):
        """Everything the caller has said, so a name they gave can be said back."""
        return " ".join([m["content"] for m in self.history if m["role"] == "user"] + [self._asked or ""])

    def _maya_too_soon(self, sentence):
        return ["Maya"] if re.search(r"\b(maya|office|someone else|not sure|dunno|don't know)\b", sentence.lower()) and not self._may_pass_to_maya else []

    def _prompt(self, text):
        job = f"The job, in their words: {self.problem}\nReact to that job." if self.problem else \
            "You don't know the job yet: react, then ask what's wrong."
        mood = f"\nHow your day's going, for a touch of small talk: {self._mood_now()}" if self._mood_now() else ""
        return [{"role": "system", "content": f"{PERSONA}\n{job}{mood}"}, *self.history[-6:], {"role": "user", "content": text}]

    def heard(self, text, cut, played=None):
        """What had gone out of the last thing he said. The rest never happened."""
        self.wait_longer = HOLD_ON - CHECK_IN if self._asked and WAIT.search(self._asked.lower()) \
            else AFTER_A_QUESTION if text.rstrip().endswith("?") else 0
        if text:
            self._played, self._was_cut = played or as_played(self._lines, text), cut
            if self._asked:
                self.history.append({"role": "user", "content": self._asked})
            self.history.append({"role": "assistant", "content": text})
            new = facts_in(text, self.job) - self.said
            self._stalled *= not new
            self._spoken |= {p.line.text for p in self._played if p.heard}
            self.said |= facts_in(text, self.job) | ({"address"} if self._resuming and self._resuming in text else set())
            self._quiet = 0 if facts_in(text, self.job) else self._quiet + bool(self._asked)
            self._corrected |= self._correcting & facts_in(text, self.job)
            self._told_them = self._told_them or AI in text
            self._last = self._last if self._repeating else self._lines or self._last
            self._beat += self._beat < len(self.story) and self.story[self._beat][0] in text
        elif cut and self._repeating:
            self._louder = max(0, self._louder - 1)            # they hadn't finished, so it was one question, not two
            self._fed_ups -= any(l.text in FED_UP for l in self._lines)      # and that lead-in never went out
        self.cut_note = cut_note(self._played) if text and cut else ""
        if text or not cut:     # he lost his place only if a fact of this reply never got out
            self._lost_place = cut and any(facts_in(l.text, self.job) - facts_in(text, self.job) for l in self._lines)
        self.over = self._leaving and not cut
        self._asked, self._lines, self._leaving = None, [], False


def clean(text):
    """Only what should be read out: no stage directions, quote marks or markdown, and no capitals for the voice to spell.
    A slot ({DAY}, {MOBILE_PART:last3}) is kept whole, for line/slots.py to fill."""
    kept = []
    text = re.sub(r"\{[^{}]*\}", lambda m: kept.append(m[0]) or f"\0{len(kept) - 1}\0", text)
    text = re.sub(r"\b[Ss]hout(?:s|ing)?:\s*", "", text)
    text = re.sub(r"\*[^*]*\*|\([^)]*\)|\[[^\]]*\]|[\"“”*_#]", " ", text)
    text = re.sub(r"\b(?!AI\b)[A-Z]{2,}\b", lambda m: m[0].lower(), re.sub(r"\s+", " ", text).strip())
    text = re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), text)
    return re.sub(r"\0(\d+)\0", lambda m: kept[int(m[1])], text)


async def sentences(pieces):
    """The model's words as whole sentences, so the first can be spoken while the rest is being written."""
    waiting, shortest = "", 6                                   # a quick "Yeah, no worries." buys time for the rest
    async for piece in pieces:
        if not isinstance(piece, str):                          # what the model understood (line/slots.py Heard): passed straight on
            yield piece
            continue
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

    FAILING_AFTER = 3           # requests failed in a row before /health says the model is failing

    def __init__(self, key, meter, http_client=None, name=None):
        # No retries inside the library: each try has to pass the meter, and a late answer is no use on a phone call.
        self.name = name or os.environ.get("MODEL_NAME") or self.NAME           # MODEL_NAME picks another one, without a code change
        if self.name not in MODEL_PRICES:
            raise ValueError(f"no price known for {self.name}: add it to line/spend.py MODEL_PRICES first")
        self._client, self.meter = AsyncOpenAI(api_key=key, max_retries=0, timeout=5, http_client=http_client), meter
        self._failed = 0                                        # in a row, across every call: real call 70 ran on no credit unseen

    @property
    def health(self):
        return "failing" if self._failed >= self.FAILING_AFTER else "ok"

    async def write(self, messages):
        most = model_cost(sum(len(m["content"]) for m in messages) / 2 + 100, self.LONGEST, self.name)
        self.meter.charge("model", most)
        try:
            stream = await self._client.chat.completions.create(
                model=self.name, messages=messages, reasoning_effort="none", max_completion_tokens=self.LONGEST,
                stream=True, stream_options={"include_usage": True})
        except Exception as e:
            self._failed += 1
            if self._failed == self.FAILING_AFTER:
                log.warning("the model is failing: %d requests in a row (%s); calls run on fallback lines", self._failed, type(e).__name__)
            raise
        self._failed = 0
        async with stream:
            async for chunk in stream:
                if chunk.usage:
                    self.meter.refund("model", most - model_cost(chunk.usage.prompt_tokens, chunk.usage.completion_tokens, self.name))
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

    async def warm(self):
        """Opens the connection while the notice plays. The first request of a call took about 2 s longer without this."""
        try:
            async for _ in self.write([{"role": "user", "content": "Say ok."}]):
                pass
        except Exception as e:
            log.warning("model warm-up failed: %s", type(e).__name__)

