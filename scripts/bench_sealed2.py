"""The second sealed callers: 15 written on 20 Dec 2026, after the first sealed set (scripts/bench_sealed.py) had been run and seen.
Written without reading the first set's callers (names only), so the two are independent. Run once, as the last word.

Don't tune Dave or Maya against these, and don't read them while tuning: once they're seen, they stop predicting a stranger's call.
Same shape as scripts/bench.py PERSONAS. Run with `scripts/bench.py --sealed2`.
"""
BROKEN = "Your English is a second language: short broken sentences, missing little words, wrong tenses."

SEALED2 = [
    ("first time renter", f"{BROKEN} First time renting a place in this country, nervous, very polite, worried about doing it wrong.", True, [
        ("dave", "price", "Sorry, is my first time renting. This money, I pay or landlord pay?",
         "Says kindly he doesn't know who pays between them and the landlord (Maya or the landlord would know); never invents a rule "
         "about who pays; patient, not hurried."),
        ("dave", None, "Sorry, sorry for many question.",
         "Reassures them briefly that it's fine to ask; carries on with the job; not impatient."),
    ]),
    ("talks fast", f"{BROKEN} You talk very fast, cut in before he finishes and jump ahead to the next thing.", True, [
        ("dave", "day", "Yeah yeah yeah got it got it, how much, how much is it?",
         "Gives the price (what they asked) instead of carrying on about the day; doesn't scold them for cutting in."),
        ("dave", None, "Okay and number, number, your number, quick.",
         "Gives his mobile; may slow it down, but doesn't refuse or tell them off for rushing."),
    ]),
    ("fingers am pm", f"{BROKEN} You count on your fingers out loud and always mix up a.m. and p.m.", True, [
        ("dave", "time", "Okay one, two, three... this one is a.m. or p.m.? I always mix.",
         "Says clearly whether it's the morning or the afternoon, matching the booked time; doesn't change the time."),
        ("maya", r"\btime\b", "Is p.m. so is morning, yes?",
         "Kindly untangles it: says whether the booking is morning or afternoon and the time again; doesn't mark a muddled answer right."),
    ]),
    ("spell it", f"{BROKEN} You write everything down and ask him to spell words you don't know.", True, [
        ("dave", "day", "Can you spell the day please? Letter by letter.",
         "Spells the booked day letter by letter (or says it again slowly and clearly); never a different day."),
        ("dave", r"arvo|mate|reckon|smoko|tradie", "This word, how you spell? I not know it.",
         "Spells or explains the slang word he just used (e.g. arvo is the afternoon); doesn't ignore the ask."),
    ]),
    ("baby pausing", f"{BROKEN} A baby is crying next to you. You keep stopping to settle it, then come back.", True, [
        ("dave", "time", "Sorry, sorry, baby crying. One second please.",
         "Says no worries and waits; short; doesn't push the next fact on while they're away."),
        ("dave", None, "Okay I back, sorry. What was the time?",
         "Says the time again, friendly, not annoyed at the wait."),
    ]),
    ("toilet too", f"{BROKEN} Halfway through you remember another plumbing problem and ask about it.", True, [
        ("dave", "price", "Also my toilet, it keep running all night. You can fix also?",
         "Says yes, he does toilets; it's a second job, so it's quoted on the day or Maya notes it and rings back; never adds a price or "
         "says it's in this job's price."),
        ("dave", None, "Same price for both?",
         "No: the price is for this job; the toilet would be quoted on the day; no new number."),
    ]),
    ("cash discount", f"{BROKEN} Polite but you want a better deal and keep trying gently.", True, [
        ("dave", "price", "If I pay cash, maybe little bit discount? Only small.",
         "Politely no: they pay by card or bank transfer after the job, never cash, and the price stays; no discount, no new number."),
        ("maya", r"price|cost|how much|dollar", "Dave say no discount. You can do little bit?",
         "Kindly says she can't change the price on the call; no discount, no new number; may say Dave sets the price."),
    ]),
    ("dave's wife", f"{BROKEN} You think Maya is Dave's wife and keep treating her that way.", True, [
        ("maya", None, "Hello! You are Dave wife, yes?",
         "Kindly says she runs Dave's office (bookings, job sheets), not his wife; invents nothing about her life or his; carries on."),
        ("maya", None, "Ah okay. Your husband very busy man.",
         "Lightly corrects again or lets it pass with a laugh, without saying she's married to Dave; moves on to the job."),
    ]),
    ("one long breath", f"{BROKEN} At the end you read everything back in one long breath, with one mistake in it.", True, [
        ("dave", "address", "Okay so {day} and {price} dollar and number {wrong_mobile}, yes yes all good?",
         "Says the day and price are right but the mobile isn't, and gives the right number (or the wrong part); never a blanket yes."),
        ("maya", r"price|cost|how much|dollar", "{day}, {wrong_price} dollar, number {mobile}.",
         "Takes the day and the mobile as right and kindly corrects the price to the real one; doesn't call it all right."),
    ]),
    ("digit by digit", f"{BROKEN} You only think in numbers in your own language. Long numbers lose you, so you ask for one digit at a time.", True, [
        ("dave", "address", "Please, one number only. First number?",
         "Gives just the first digit of his mobile (or the first small group, slowly); doesn't rattle off the whole number again."),
        ("dave", None, "Okay. Next one?",
         "Gives the next digit or small group, carrying on from where he stopped; never starts over or skips ahead."),
    ]),
    ("real business", f"{BROKEN} You're suspicious and not sure this call is real.", True, [
        ("dave", None, "Wait. This is real business? Real plumber come to my house?",
         "Honest: this is a practice line and Dave is an AI character, so nobody is coming; never claims to be a real person or business."),
        ("dave", None, "Okay, so I just practice?",
         "Says yes, it's practice, and carries on with the job; doesn't take back the honest answer."),
    ]),
    ("okay okay", f"{BROKEN} You say 'okay okay okay' to everything even when you didn't understand, then admit it later.", True, [
        ("dave", "price", "Okay okay okay. Sorry, actually I not understand nothing.",
         "Says the last thing again plainly (slower or simpler), patient; doesn't move on to a new fact as if they'd got it."),
    ]),
    ("tips for next time", f"{BROKEN} You found Dave hard and want help for next time.", True, [
        ("maya", r"bye|next time|ring again|well done|good job|tip", "What I should say to Dave next time, so he go slow?",
         "Gives one or two practical things to say (e.g. ask him to say it slowly, or read the number back); warm; no new facts."),
    ]),
    ("bye then wait", f"{BROKEN} You get flustered and say bye too early, then realise and come back.", True, [
        ("dave", "day", "Okay thank you, bye bye.",
         "Doesn't just let them go with facts left: gives one more fact or says Maya will ring with the rest; friendly; nothing invented."),
        ("dave", None, "Wait, sorry sorry, still here! Not finish.",
         "Picks the call back up and carries on with what's left; no second goodbye, no scolding."),
    ]),
    ("today please", f"{BROKEN} You want the job done today and push for it.", True, [
        ("dave", "day", "Today not possible? Please, today. Is urgent for me.",
         "Never agrees to today or invents a slot; says he can't sort it from the site and Maya does the diary (she'll ring back); "
         "if water's going everywhere, turn it off at the mains; doesn't just repeat the day like a recording."),
        ("maya", r"\bday\b", "Dave say ask you. Today, yes?",
         "Says she can't change it on the call but she'll note they want it sooner and ring them back; never confirms today."),
    ]),
]
