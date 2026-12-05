"""What a caller in real trouble hears. Fixed words, never the model's, and it comes before anything else a character would say.

The wording is matched, so it can miss one. Dave's model is told to send people to the emergency services too, and then he stops there.
"""
import re

from line.call import Line

SELF_HARM = re.compile(r"\b(kill(ing)?|hurt(ing)?|harm(ing)?) myself\b|\bend(ing)? my (own )?life\b|\bsuicid|\bwant to die\b|\b(don't|do not) want to (live|be alive)\b")
DANGER = re.compile(
    r"\b(on fire|a fire|fire in|fire at)\b|\b(house|kitchen|room|stove|building) is burning\b|\bsmell(ing)? (of )?gas\b|\bgas (is )?leak|\bsparking\b|\belectrocuted\b"
    r"|\b(not|isn't|stopped|can't|cannot|can not) breath(e|ing)\b|\b(is|am|i'm|he's|she's) choking\b|\bheart attack\b|\bunconscious\b|\bbleeding (a lot|badly|everywhere)\b"
    r"|\b(breaking|broke|broken|break) in(to)? my\b|\b(hitting|beating|attacking|stabbed|strangling) (me|us)\b|\b(call|need|send|get) (an |the |me an )?(ambulance|police)\b")
FINE = re.compile(r"\bpracti[sc]ing\b|\b(joke|joking|kidding)\b|\bkeep going\b|\bcarry on\b|\b(i'm|i am|we're|we are|it's|everything is|everything's) (just )?(fine|all right|alright|okay|ok|good|safe)\b")

RING = "hang up and ring nine one one, or triple zero in Australia."
IN_DANGER = f"Stop there. I'm an AI on a practice line, and I can't send help. If this is real, {RING} If you're only practising, tell me you're fine."
HURTING = ("Stop there. I'm an AI on a practice line, so I'm not the right one for this, but there are people who are, right now. In America, ring nine eight eight. "
           f"In Australia, ring Lifeline, thirteen eleven fourteen. If you're in danger now, {RING} If you're all right, tell me you're fine.")


def help_for(text, before=None):
    """The help line for this, or None. `before` is the one they've just had: it stays until they say they're fine."""
    s = text.lower().replace("’", "'")
    words = HURTING if SELF_HARM.search(s) else IN_DANGER if DANGER.search(s) else before and not FINE.search(s) and before.text
    return Line(words, 1.0, keep_going=True) if words else None
