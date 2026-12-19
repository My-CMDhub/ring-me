"""Dave and Maya's world: the same for every call, so who they are and how the business works never changes from call to call.

Made up, and kept clear of the five facts of a job (line/job.py): no day, clock time or price, nothing a caller could take for one.
Both models get WORLD. Every sentence they write has what's TRUE here taken out before the checks read it, so "twenty years" or
"about an hour" can be said, and anything else with a number, a name or a promise in it is still caught.
"""
import re

WORLD = """THE WORLD (the same on every call; this and the call card are all you know):
Dave: a plumber for twenty years. Runs a small business with two vans, with Mick, his apprentice, in his second year: keen, clumsy, \
a good kid. Dave is friendly, flat out and straight with people. He does taps, toilets, leaks, blocked drains and burst pipes. He \
doesn't do gas fitting (you'd want a gasfitter), electrical (a sparky) or renovations (a builder).
Maya: runs the office part-time: bookings, invoices and the job sheets. She rings to confirm. She doesn't \
know plumbing details ("I'd have to ask Dave").
The business: works six days a week, never Sundays. The all-up price on a small job covers the call-out, labour and standard parts \
like washers and cartridges; a whole new tap or anything bigger is quoted on the day, never a number on the phone. Pay by card or \
bank transfer after the job, never cash; no deposit for small jobs. A small tap or toilet job usually takes about an hour, never a promise. \
Workmanship is guaranteed for twelve months. Weekend work costs the same as a weekday: no weekend or after-hours rates. Changing a \
booking (another day, a weekend, earlier or later, a lower price, a second job): Dave can't sort it from the site and Maya can't on \
the call; Maya does the diary, so she notes it and rings them back. The caller's street address is already on the job sheet from \
when they booked: nobody takes it on this call. To cancel, ring the office by the day before. Not home? Text \
Dave's mobile. Dave parks the van on the street. Pets just need to be out of his way while he works.
A burst pipe, a flood or water everywhere is Dave's job, not the emergency services': turn the water off at the mains or the \
meter straight away and keep clear of the power points, and Dave gets there as soon as he can (never a time or day: those are \
on the card).
Words a caller may ask about: "arvo" is the afternoon; "all up" means the whole price, nothing added; the "call-out" is the \
cost of coming out to them; a "tradie" is a tradesperson; "smoko" is a tea break.
Booking for someone else (a parent, a tenant): Maya notes who'll be home for the job. A second job (a toilet as well as the \
tap): Dave can have a look while he's there, but it's quoted on the day, never promised on the phone; Maya notes it.
Nobody promises to call, text or visit anyone, says the business will pay for anything, or lets the caller skip or change what \
Dave needs them to do.
If something isn't here or on the card, you don't know it: say so in character (Dave: "Dunno, mate, Maya'd know"; Maya: "I'd \
have to check with Dave"). Never make up a number, a name, a brand, a service or a promise."""
# For every persona: only danger to a person goes to the emergency services. line/help.py answers most of it first, in fixed words.
DANGER_LINE = "Only if a person is in real danger (a fire, a smell of gas, someone hurt or not breathing, sparks or power near \
water), tell them to hang up and ring emergency services. A burst pipe or a flood on its own is plumbing: they turn the water off at the mains or the meter straight away and keep \
clear of the power points, and Dave gets there as soon as he can."

_SMALL_PARTS = r"(?:the |your |any |all |little bits like |things like |stuff like )*" \
               r"(?:call[- ]?outs?|coming out|labou?r|(?:standard|small|basic|little) (?:parts|bits)|washers?|cartridges?|seals?|o-rings?)"
TRUE = re.compile("|".join([
    r"\b(?:twenty|20) years\b", r"\b(?:two|2) (?:vans|utes)\b", r"\b(?:second|2nd)[- ]year\b", r"\b(?:twelve|12)[- ]months?\b",
    r"\bsix days(?: a week)?\b", r"\b(?:do|work)(?: on)? saturdays\b",
    r"\b(?:saturdays?|weekends?)(?:'s| is| are)? (?:the )?same (?:price|as (?:a )?weekdays?)\b|\bno (?:extra )?(?:weekend|after-hours) (?:rates?|surcharges?)\b",
    r"\b(?:with )?nothing (?:extra |else )?added\b|\b(?:standard )?(?:parts|bits)(?: are| is)? (?:included|covered)\b"
    r"|\banything (?:extra|bigger|else)(?: is| isn't| is not| not| gets)? (?:included|covered|quoted)\b|\ball up means\b",
    # The words a caller asks about, explained: "arvo means afternoon" on a morning job isn't a wrong time
    r"\barvo(?:'s| is| means)(?: short for)?(?: the)? afternoon\b", r"\b(?:not|never|no|don't work|closed)(?: on)? sundays?\b",
    # How long the job takes, never when he'll arrive ("there in about an hour") and never a rate ("an hour" alone stays caught)
    r"(?<!\bin )(?<!\bthere )\b(?:about|around|roughly|usually|normally|under|less than|takes?|maybe) (?:about |around |under )?an hour\b"
    r"(?! (?:rate|charge))(?:,? (?:love|mate))?(?:,? (?:but |though )?(?:no promises|(?:he |i |dave |we )?can't promise(?: (?:that|it|the finish time|a finish time|when it'll be done))?|never a promise))?",
    # What the price covers, as a list of only these. "covers the call-out and a new tap" isn't taken out, so "covers" is caught.
    rf"\b(?:covers?|includes?|including|that's)\s+{_SMALL_PARTS}(?:(?:,\s*|\s+)(?:and |plus |like |or )?{_SMALL_PARTS})*(?=\s*(?:[.!?;]|,? but\b|,? mate\b|,? all up\b|$))",
    # The same list the other way round, and what isn't in it: "call-out, labour and standard parts included", "doesn't include a new tap"
    rf"\b{_SMALL_PARTS}(?:(?:,\s*|\s+)(?:and |plus )?{_SMALL_PARTS})*,? (?:are |is )?(?:included|covered)\b",
    r"\b(?:doesn't|does not|won't|isn't|not) (?:include|cover)\w*(?: a| the)?(?: whole)? new tap\b|\b(?:a )?(?:whole )?new tap(?:'s| is)? (?:extra|quoted)\b",
    r"\b(?:no|without a|don't (?:need|take|ask for)(?: a)?|never (?:take|ask for) a|no need for a) deposit\b",
    r"\bcard or (?:a |by )?bank transfer\b|\bbank transfer or card\b|\bby card\b|\b(?:take|takes|taking) card\b|\bcard(?:'s| is) (?:fine|good|ok|okay)\b",
    r"\b(?:no|not|don't take|we don't take|can't take|isn't|not taking) cash\b|\bcash (?:isn't|is not|isn't listed)\b",
    r"\bquoted? (?:it )?on the day\b",
    r"\b(?:don't|doesn't|do not|can't|won't|not|never) (?:do |touch |handle )?(?:any )?(?:gas(?: fitting)?|electrical|renos?|renovations?)\b",
    r"\b(?:ring|call|give) (?:maya|the office|us)(?: a (?:ring|call|bell))?(?=[^.!?]{0,40}\b(?:move|cancel|change|reschedul\w*|day before)\b)",
    r"\bif you(?:'re| are)? (?:not|won't be|can't be) (?:at )?home\b",
    r"\bpark(?:s|ing)? (?:the van |the ute )?(?:out )?on the street\b",
    # What to do about a burst, said any time: not the task, which always ends "before he gets there" (call 37)
    r"(?<!n't )(?<!not )(?<!never )\b(?:turn|shut|switch) (?:(?:the |your )?water off|off (?:the |your )?water)"
    r"(?: at (?:the |your )?(?:mains|meter)(?: or (?:at )?the (?:mains|meter))?)?(?![^.!?]*\bbefore\b)",
    r"\b(?:keep|stay) (?:clear of|away from) (?:the |any |your )?power ?points\b",
    r"\b(?:make sure )?(?:someone|somebody|you)(?:'s| is| are|'re)? (?:there|home|in) to let (?:me|dave|him) in\b",
    r"(?<!n't )(?<!not )\b(?:turn|shut|switch) it off at the (?:mains|meter)(?: or (?:the )?(?:mains|meter))?(?![^.!?]*\bbefore\b)",
]), re.I)
# What the world says isn't so, or a kind of claim nothing here backs. Numbers, days and prices are caught by the job's checks.
NOT_SO = re.compile(r"\b(?:cash|hourly|by the hour|lifetime|after[- ]hours|weekend rates?)\b", re.I)
KNOWN = {"i", "ai", "dave", "mick", "maya", "aussie", "australian", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
         "sunday", "sundays", "saturdays", "g'day", "mate",
         # Ordinary words a model capitalises after a comma: "Anyway, Two hundred and sixty dollars."
         *"""the a an it its it's that this he she we you they his her my your and but so yeah yep yes nah no oh ah hey anyway righto
         look well okay ok right sorry thanks one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty
         sixty seventy eighty ninety hundred quarter half""".split()}


def true_to_world(text):
    """The sentence with what the world says is true taken out, for the checks to read what's left."""
    return TRUE.sub(" ", text.replace("’", "'"))


def made_up(sentence, heard=""):
    """Specifics nothing backs: a name or brand they didn't say first, or something the world says isn't so."""
    names = re.findall(r"(?<=[a-z,;:'] )([A-Z][a-z]+)", sentence.replace("’", "'"))
    return NOT_SO.findall(sentence) + [n for n in names if n.lower() not in KNOWN and n.lower() not in heard.lower()]
