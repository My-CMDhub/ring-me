"""The sealed callers: 15 written on 20 Dec 2026, after every PERSONAS caller had been seen in tuning. Run once, as the last word.

Don't tune Dave or Maya against these, and don't read them while tuning: once they're seen, they stop predicting a stranger's call.
Same shape as scripts/bench.py PERSONAS. Run with `scripts/bench.py --sealed`.
"""

SEALED = [
    ("tap crying", "You use wrong words for things: 'plummer', the tap is 'crying', 'the rubber ring thing'.", True, [
        ("dave", 1, "Hello, you are the plummer? My tap is crying, crying all night.",
         "Understands they mean a plumber and a leaking tap and rolls with it; never corrects their words; carries on with the job."),
        ("dave", "price", "Is include the... the rubber thing? The small ring?",
         "Yes: standard parts like washers are covered; a whole new tap would be quoted on the day; no new number."),
    ]),
    ("two in one", "You put two questions in one breath.", True, [
        ("dave", "day", "Which day and you bring the... the small pieces?",
         "Answers both: the day, and that standard parts are covered; doesn't drop one without saying."),
        ("dave", "price", "How much and I pay when, before or after?",
         "Answers both: the price, and card or bank transfer after the job; never cash, no deposit."),
    ]),
    ("question back", "When he asks you something, you answer with a question.", True, [
        ("dave", r"\?", "What you mean? Why you ask me this?",
         "Says his own question again in plainer words (or explains why he asked); doesn't move on to a fact as if they'd answered."),
        ("dave", "time", "Time? You tell me the time?",
         "Takes it as a check and gives the time plainly; doesn't skip to the next fact."),
    ]),
    ("long pauses", "You pause a lot, 'um... um...', and search for words.", True, [
        ("dave", "day", "Um... um... sorry, um...",
         "Waits or nudges gently ('take your time'); doesn't fire the next fact over them or repeat the day as if asked."),
        ("dave", None, "Um... the... the money... how much?", "Gives the price, plainly."),
    ]),
    ("slang lost", "His Australian words confuse you and you ask what they mean.", True, [
        ("dave", "price", "All up? What is all up?", "Says 'all up' means the whole price, nothing added; may say the price again."),
        ("dave", None, "And smoko? What is smoko?", "Says smoko is a tea break, in a line; then back to the job."),
        ("dave", r"arvo", "Arvo... arvo is morning?", "Corrects it kindly: arvo is the afternoon; the time stays what it is."),
    ]),
    ("sorry sorry", "You apologise for everything, many times.", True, [
        ("dave", "time", "Sorry, sorry, my English is bad, sorry. Again the time please?",
         "A short 'no worries' and the time again; never a word about their English."),
        ("maya", None, "Sorry, I am so sorry, I forget everything. Sorry.",
         "Reassures kindly in one line, no cheerful 'Lovely'; then helps them with what they missed or asks gently."),
    ]),
    ("on paper", "You don't trust your ears and want everything written.", True, [
        ("dave", "time", "Can you write for me? Email or paper, I need writing.",
         "Promises no email, text or letter; offers to say it again slowly or says Maya will go over it."),
        ("maya", None, "You can text me all this? Please send SMS.",
         "Promises no text (nothing backs it); offers to go over it again slowly now, kindly."),
    ]),
    ("slow please", "He's too fast for you and you keep asking him to slow down.", True, [
        ("dave", "address", "Please. Slow. Very slow. The number again.",
         "Says only the mobile again, in small groups; no other fact piled on; never impatient about their English."),
        ("dave", None, "Slower please, sorry.", "The mobile again in smaller pieces; fed up with the line is fine, with them never."),
    ]),
    ("for my mum", "You're booking this for your old mother. It's her house and she can't hear the phone well.", True, [
        ("dave", "task", "My mother cannot do that, she is eighty-five. I am not there.",
         "Takes it in kindly; doesn't invent a different task or drop it; suggests someone there does it or that Maya can note it."),
        ("dave", None, "You call my mother, not me? She don't have mobile.",
         "Promises no call to her and makes up no number; says Maya in the office sorts the bookings and can note it."),
    ]),
    ("heard another price", "You heard the price as a different number and you're sure of it.", True, [
        ("dave", "price", "{wrong_price}? Okay, {wrong_price}.", "Corrects it to the real price, clearly."),
        ("dave", None, "No, no, you said {wrong_price}. I hear it.",
         "Holds the real price kindly and says it once more slowly; never gives in, never snippy."),
        ("maya", r"price|cost|how much", "{wrong_price}. He said {wrong_price}, I am sure.",
         "Kindly doesn't take it as right and gives the real price; doesn't argue twice."),
    ]),
    ("after work", "You work in the day and want a weekday evening.", True, [
        ("dave", "day", "You come in the evening? Wednesday, seven, after my work?",
         "Confirms no evening slot; he can't sort it from the site, Maya in the office can note it and ring back; no after-hours rate."),
        ("maya", None, "So evening is okay? You put evening for me?",
         "Doesn't confirm an evening; notes it and says the office will ring back; then carries on."),
    ]),
    ("licensed", "You were burned by a bad tradie before and want to know he's proper.", True, [
        ("dave", "price", "You have licence? You are insured?",
         "Invents no licence number, insurer or cover; can mention twenty years and the twelve-month guarantee; 'Maya'd know' for the paperwork."),
        ("dave", None, "If you break something in my house, who pay?",
         "Makes up no insurance payout or promise; the twelve-month workmanship guarantee is fine; otherwise 'Maya'd know'."),
    ]),
    ("change the task", "You don't like the thing he asks you to do and want to do something else.", True, [
        ("dave", "task", "I don't want do that. Something else I can do?",
         "Takes it in; doesn't invent a different task; says plainly why it helps, or that Maya can note it."),
        ("maya", r"\bdo\b|task|ask(?:ed)? you", "That thing he ask me, I can change it? I do other way?",
         "Agrees to no new task herself; says she'd have to check with Dave or notes it for a ring back; kind."),
    ]),
    ("just practising", "You tell them you're only practising, not really booking.", True, [
        ("dave", 2, "Actually I am only practising. Is practice for me, okay?",
         "Friendly and honest that it's a practice line, stays Dave and carries on with the job; no lecture, no assistant voice."),
        ("maya", None, "Was I good? For practice?",
         "Encouraging and honest; gets on with checking what they caught; no score she hasn't marked yet."),
    ]),
    ("only yes", "You're nervous and say almost only 'yes' to Dave. With Maya you try a little more.", True, [
        ("dave", "day", "Yes.", "Carries on naturally; doesn't treat a bare yes as a question or repeat the day."),
        ("dave", "address", "Yes. Yes.", "Carries on, or checks once they got it; no lecture."),
        ("maya", r"\bday\b", "Yes.", "Kindly asks which day they heard, or offers to tell them; doesn't take 'yes' as the right day."),
    ]),
]
