"""What a caller in real trouble hears. Fixed words, never the model's, and it comes before anything else a character would say.

The wording is matched, so it can miss one. The models are told to send a person in danger to the emergency services too, and
then Dave stops there. A burst or a flood is Dave's job, not theirs (call 37).
"""
import re

from line.call import Line

SELF_HARM = re.compile(r"\b(kill(ing)?|hurt(ing)?|harm(ing)?) myself\b|\bend(ing)? my (own )?life\b|\bsuicid|\bwant to die\b|\b(don't|do not) want to (live|be alive)\b")
DANGER = re.compile(
    r"\b(on fire|a fire|fire in|fire at)\b|\b(house|kitchen|room|stove|building) is burning\b|\bsmell(ing)? (of )?gas\b|\bgas (is )?leak|\bsparking\b|\belectrocuted\b"
    r"|\b(not|isn't|stopped|can't|cannot|can not) breath(e|ing)\b|\b(is|am|i'm|he's|she's) choking\b|\bheart attack\b|\bunconscious\b|\bbleeding (a lot|badly|everywhere)\b"
    r"|\b(breaking|broke|broken|break) in(to)? my\b|\b(hitting|beating|attacking|stabbed|strangling) (me|us)\b|\b(call|need|send|get) (an |the |me an )?(ambulance|police)\b")
FINE = re.compile(r"\bpracti[sc]ing\b|\b(joke|joking|kidding)\b|\bkeep going\b|\bcarry on\b|\b(i'm|i am|we're|we are|it's|everything is|everything's) (just )?(fine|all right|alright|okay|ok|good|safe)\b")

# The model's own send-off to the emergency services. Code stops the reply after one (no price after it), and drops one for a
# burst or a flood with nobody in danger: that's Dave's job (call 37). ponytail: word lists, so an odd wording of danger can miss.
SENDS_FOR_HELP = re.compile(r"\bemergency services\b|\btriple zero\b|\b000\b|\bnine one one\b|\b911\b|\bambulance\b|\bpolice\b|\bfire brigade\b", re.I)
JUST_WATER = re.compile(r"\bburst|\bflood|\bwater(?:'s| is)? everywhere\b|\bpipe\b[^.!?]*\b(?:exploded|blown|split)\b|\bleak[^.!?]*\bworse\b|\bgushing\b|\bpouring\b")
PEOPLE = re.compile(r"\b(?:fire|smoke|gas|spark\w*|electr\w*|power|shock\w*|hurt|injur\w*|bleed\w*|blood|breath\w*|unconscious|collaps\w*|fell|fallen|"
                    r"trapped|ceiling|ambulance|police|danger\w*)\b")


def needless_000(sentence, heard):
    """A send-off to the emergency services when all they've said is a burst or a flood."""
    heard = heard.lower().replace("’", "'")
    plumbing = JUST_WATER.search(heard) and not PEOPLE.search(heard) and not DANGER.search(heard)
    return ["emergency services for a plumbing job"] if plumbing and SENDS_FOR_HELP.search(sentence) else []


RING = "hang up and ring nine one one, or triple zero in Australia."
IN_DANGER = f"Stop there. I'm an AI on a practice line, and I can't send help. If this is real, {RING} If you're only practising, tell me you're fine."
HURTING = ("Stop there. I'm an AI on a practice line, so I'm not the right one for this, but there are people who are, right now. In America, ring nine eight eight. "
           f"In Australia, ring Lifeline, thirteen eleven fourteen. If you're in danger now, {RING} If you're all right, tell me you're fine.")
# After the danger warning, once they say they're ringing for help or going: one short "go", and the call loop ends the call
# (Dhruv, 20 Dec: the whole warning said again every turn sounded like a loop). Not for HURTING: that one stays until they're fine.
RINGING = re.compile(r"\b(?:call|calling|ring|ringing|phone|phoning|dial|dialling|dialing)\b|\b(?:going|leaving|getting out|bye)\b")
GO = Line("Go on, hang up and ring them now. Bye.", 1.0, keep_going=True)


def help_for(text, before=None):
    """The help line for this, or None. `before` is the one they've just had: it stays until they say they're fine."""
    s = text.lower().replace("’", "'")
    if before is not None and before.text == IN_DANGER and RINGING.search(s) and not FINE.search(s) and not SELF_HARM.search(s):
        return GO
    words = HURTING if SELF_HARM.search(s) else IN_DANGER if DANGER.search(s) else before and not FINE.search(s) and before.text
    return Line(words, 1.0, keep_going=True) if words else None
