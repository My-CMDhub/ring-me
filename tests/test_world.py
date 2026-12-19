"""One world for every call (line/world.py): Dave and Maya can say what's true about themselves and the business, and nothing else.

The caller lines marked "call 35" are from Dhruv's third real call (13 Dec, Heroku), as Deepgram wrote them. He: Maya "doesn't seem
capable of speaking freely… we seem to be relying on just five or six predefined facts".
"""
import asyncio

import pytest

from line.dave import DIGIT_SPEED, PLAIN_SPEED, asked_for
from line.free_dave import FreeDave
from line.free_maya import FreeMaya
from line.job import FACTS, Job, digits, facts_in, make_job, not_small_talk
from line.world import WORLD
from tests.test_dave import Script, Slots

TAP = Job(day="Tuesday", part="afternoon", hour=3, minute=15, price=150, mobile="0491570156", task="clear everything out from under the sink")
JOBS = [TAP] + [make_job(seed) for seed in range(12)]

TRUE_LINES = [
    "Twenty years on the tools, mate.", "Been plumbing twenty years now.", "There's a twelve month guarantee on the work.",
    "Usually takes about an hour, but no promises.", "No deposit for small jobs.", "Card or bank transfer after the job is fine.",
    "That covers the call-out, labour and standard parts like washers.", "A whole new tap gets quoted on the day.",
    "Nah, I don't do gas, you'd want a gasfitter for that.", "Mick's my apprentice, second year.", "We've got two vans.", "I park the van on the street, no worries.",
    "Just ring the office by the day before to move it.", "If you're not home, just text me.", "We work six days a week, never Sundays.",
    "Yeah, card's fine.",
]
MADE_UP = [
    "Thirty years on the tools, mate.", "There's a two year guarantee on everything.", "Usually takes about three hours.",
    "We charge by the hour.", "It's sixty an hour, mate.", "We take a deposit upfront.", "Cash only, mate.",
    "Yeah, we do gas fitting too.", "That covers a new tap too.", "That includes everything.", "I get all my taps from Bunnings.",
    "I'll be there in about an hour.", "Mick's been with me fifteen years.", "That covers the call-out and a brand new tap.",
    "Lifetime guarantee, mate.",
]


def dave_after_a_question(job):
    d = FreeDave(job, Slots(job), 2)
    d.problem, d._may_pass_to_maya, d.said = "my tap's leaking", True, set(FACTS)
    return d


def maya_after_the_sheet(job):
    m = FreeMaya(job, Slots(job))
    m.marks = {f: "right" for f in FACTS}
    return m


@pytest.mark.parametrize("line", TRUE_LINES)
def test_what_the_world_says_is_true_can_be_said_by_both_in_any_job(line):
    for job in JOBS:
        assert dave_after_a_question(job)._wrong_for_small_talk(line) == [], (line, job)
        assert maya_after_the_sheet(job)._wrong(line, praise=True) == [], (line, job)
        assert not_small_talk(line, job) == [], (line, job)


@pytest.mark.parametrize("line", MADE_UP)
def test_a_made_up_number_name_service_or_promise_is_caught_by_both(line):
    for job in JOBS:
        assert dave_after_a_question(job)._wrong_for_small_talk(line), (line, job)
        assert maya_after_the_sheet(job)._wrong(line, praise=True), (line, job)


def test_a_name_the_caller_said_first_can_be_said_back():
    d = dave_after_a_question(TAP)
    d._asked = "I'm Priya, by the way"
    assert d._wrong_for_small_talk("Good to meet you, Priya.") == []
    assert d._wrong_for_small_talk("Good to meet you, Sharon.")


def test_the_world_holds_no_fact_of_any_job():
    for job in [make_job(seed) for seed in range(200)]:
        assert not facts_in(WORLD, job)
    assert not any(d in WORLD for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "$", "dollars"))


def test_both_models_get_the_same_world_and_the_same_boundary_in_every_call():
    from line.free_dave import PERSONA as DAVE
    from line.free_maya import PERSONA as MAYA
    assert WORLD in DAVE and WORLD in MAYA                    # constants: nothing in them moves with the job
    assert "Maya'd know" in WORLD and "check with Dave" in WORLD and "Never make up" in WORLD


# Questions about the world go to the model, not to a fact

@pytest.mark.parametrize("text", [
    "How long have you been a plumber?", "What's the price for?", "How much time will it take?", "How long will it take?",
    "Do you do gas?", "Can I pay by card?", "What if I'm not home?", "Who's Mick?", "Who's Maya?", "What does that include?",
])
def test_a_question_about_the_world_is_not_taken_for_a_fact(text):
    assert asked_for(text, set(FACTS), TAP) in (None, "right")


def talk(c, text):
    async def go():
        return [line async for line in c.answer(text)]
    lines = asyncio.run(go())
    c.heard(" ".join(line.text for line in lines), False)
    return lines


def words(lines):
    return " ".join(line.text for line in lines)


def test_call_35_all_up_for_what_is_what_the_price_covers_not_the_task():
    d = FreeDave(TAP, Slots(TAP, "Ah, bugger. I'll swing by Tuesday arvo, quarter past three.",
                             "Righto. A hundred and fifty dollars, all up.",
                             "That covers the call-out, labour and standard parts like washers."), 2)
    d.heard(d.opening()[0].text, False)
    talk(d, "My kitchen tap is leaking.")
    talk(d, "Okay.")
    assert "price" in d.said
    said = words(talk(d, "hundred and fifty dollars all up for what?"))
    assert "sink" not in said and "covers the call-out" in said


def test_unknown_gets_daves_boundary_line_when_the_model_makes_something_up():
    d = FreeDave(TAP, Slots(TAP, "We use Reece taps, mate.", "Mostly Reece ones, mate."), 2)
    d.problem, d.said = "my tap's leaking", set(FACTS)
    said = words(talk(d, "What brand of taps do you use?"))
    assert "Reece" not in said and ("Maya" in said or "Dunno" in said)


# The mobile, one digit at a time

def test_call_35_the_third_ask_for_the_number_slowly_is_read_one_digit_at_a_time():
    d = FreeDave(TAP, Slots(TAP), 2)
    d.problem, d.said = "my tap's leaking", {"day", "time", "price", "address"}
    lines = []
    for text in ("Can you say the number slowly?", "Sorry, the number again slowly please?",
                 "The number, slowly please."):
        lines.append(talk(d, text))
    first, third = [l for l in lines[0] if TAP.mobile in digits(l.text)], [l for l in lines[2] if TAP.mobile in digits(l.text)]
    assert first[0].speed == PLAIN_SPEED and "oh-four" in first[0].text
    assert third[0].speed == DIGIT_SPEED and "Oh, four, nine, one, five, seven, oh, one, five, six" in third[0].text
    assert "address" in facts_in(third[0].text, TAP)


def test_call_35_one_by_one_gets_the_digits_at_once_from_dave_and_maya():
    d = FreeDave(TAP, Slots(TAP, "Righto, {MOBILE}."), 2)
    d.problem, d.said = "my tap's leaking", {"day", "time", "price", "address"}
    said = talk(d, "each digit one by one very slowly, please")
    assert any(l.speed == DIGIT_SPEED and "four, nine, one, five" in l.text for l in said)
    m = FreeMaya(TAP, Slots(TAP, "Course. His mobile's {MOBILE}."))
    m.heard(m.opening()[0].text, False)
    m.marks = {"day": "right", "time": "right", "price": "right"}
    said = talk(m, "Can you tell me his number each digit one by one very slowly, please")
    assert any(l.speed == DIGIT_SPEED and "four, nine, one, five" in l.text for l in said)


def test_maya_reads_it_one_digit_at_a_time_the_third_time():
    m = FreeMaya(TAP, Slots(TAP, "Sure. His mobile's {MOBILE}.", "Course. It's {MOBILE}.", "Yep, nice and slow. {MOBILE}."))
    m.heard(m.opening()[0].text, False)
    m.marks = {"day": "right", "time": "right", "price": "right"}
    speeds = [[l.speed for l in talk(m, "Can you say the mobile number again slowly?") if TAP.mobile in digits(l.text) or "oh-four" in l.text.lower() or "four, nine" in l.text]
              for _ in range(3)]
    assert speeds[0] == [PLAIN_SPEED] and speeds[2] == [DIGIT_SPEED]


# Maya: a correction sounds like one, and she stays for questions after the sheet

def test_call_35_a_correction_never_starts_no_worries():
    m = FreeMaya(TAP, Slots(TAP, "No worries, he said Tuesday, in the arvo. And what time did he give you?"))
    m.heard(m.opening()[0].text, False)
    said = words(talk(m, "He said Monday"))
    assert m.marks["day"] == "wrong"
    assert "no worries" not in said.lower() and said.startswith(("Ah, not quite", "Close, but")) and "Tuesday" in said


def done_but_the_task(*replies):
    m = FreeMaya(TAP, Slots(TAP, "Lovely.", "Lovely.", "Lovely.", "Lovely.", *replies))
    m.heard(m.opening()[0].text, False)
    for a in ("Tuesday.", "Quarter past three.", "A hundred and fifty.", "0491 570 156."):
        talk(m, a)
    return m


def test_call_35_maya_answers_questions_after_the_sheet_and_never_repeats_her_ending():
    m = done_but_the_task("Lovely, clearing under the sink.", "Usually about an hour, love, but Dave can't promise.",
                          "About an hour for a small job, usually.", "Usually takes about an hour, love.")
    ending = words(talk(m, "Clear everything out from under the sink. And how much time it will take?"))
    assert m.marks["task"] == "right" and "You got every one" in ending
    assert not m.over                                           # they asked something: she stays
    said = [words(talk(m, t)) for t in ("No. No. How much time it will take to finish the job?",
                                        "But I am asking how much time it will take to complete the job.")]
    assert all("an hour" in s for s in said) and not any("every one" in s for s in said)
    assert not m.over
    bye = words(talk(m, "Okay, thanks, bye."))
    assert "every one" not in bye and "ye" in bye.lower() and m.over


def test_after_her_ending_silence_gets_a_short_goodbye_not_lost_you():
    m = done_but_the_task("Lovely.", "About an hour, usually.")
    talk(m, "Clear everything out from under the sink. How long will it take?")
    assert m.wait_longer < 0                                    # a short wait, then she goes
    line = m.silence(1)[0].text
    assert "lost" not in line.lower() and "every one" not in line
    m.heard(line, False)
    assert m.over


def test_cut_off_in_her_ending_she_stays_and_answers():
    m = done_but_the_task("Lovely.", "I'd have to check with Dave on that one.")
    async def go():
        return [line async for line in m.answer("Clear everything out from under the sink.")]
    ending = asyncio.run(go())
    m.heard(ending[-1].text[:20], True)                         # they talked over it
    said = words(talk(m, "Wait, does Dave do solar panels?"))
    assert "check with Dave" in said and not m.over


def test_unknown_after_the_sheet_gets_her_boundary_line_when_the_model_makes_something_up():
    m = done_but_the_task("Lovely.", "Yes, we sell Methven taps.", "We sell Methven taps.")
    talk(m, "Clear everything out from under the sink. Do you sell taps?")
    said = words(talk(m, "Do you sell taps?"))
    assert "Methven" not in said and "check with Dave" in said


# Dave: job first, for a returning caller too

def test_call_35_a_returning_caller_asking_about_last_time_is_still_asked_whats_wrong():
    d = FreeDave(TAP, Slots(TAP, "We'll get to that. What's wrong at your place this time, mate?",
                            "Ah, dripping tap, bugger. I'll swing by Tuesday arvo, quarter past three."), 2,
                 before={"day": "right", "time": "wrong", "price": "wrong", "address": "right", "task": "right"})
    d.heard(d.opening()[0].text, False)
    said = words(talk(d, "Can you tell me the price and both things I got wrong?"))
    assert not facts_in(said, TAP) and "sink" not in said and said.rstrip().endswith("?")
    said = words(talk(d, "My bathroom tap is dripping."))
    assert {"day", "time"} <= facts_in(said, TAP)


def test_a_world_question_in_the_middle_of_the_sheet_is_answered_and_not_marked():
    m = FreeMaya(TAP, Slots(TAP, "Tuesday, lovely. And the time?", "Usually about an hour, love. So what time did he say?"))
    m.heard(m.opening()[0].text, False)
    talk(m, "Tuesday.")
    said = words(talk(m, "How much time will the job take?"))
    assert "time" not in m.marks and said.startswith("Usually about an hour") and said.endswith("?")


# Real-model text run of the world build (gpt-5.6-luna, make_cast(make_job(20261213)), 13 Dec)

RUN = make_job(20261213)                                        # Wednesday morning, half past nine, $250, move the car


def dave_told_everything(*replies):
    d = FreeDave(RUN, Slots(RUN, *replies), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = "my tap's leaking", set(FACTS)
    return d


@pytest.mark.parametrize("text", ["A hundred and something all up for what?", "The price is for what?", "What's that for?",
                                  "What does that include?"])
def test_run_what_the_price_is_for_goes_to_the_model_and_never_repeats_the_last_fact(text):
    d = dave_told_everything("That covers the call-out, labour and standard parts like washers.")
    said = talk(d, text)
    assert "covers the call-out" in words(said)
    assert not facts_in(words(said), RUN) - {"price"}             # never the time, the mobile or the task again
    assert sum("price" in facts_in(l.text, RUN) for l in said) <= 1


def test_run_a_wrong_price_with_for_what_gets_the_right_price_once_then_what_it_covers():
    d = dave_told_everything("Nah, {PRICE}, mate. That covers the call-out, labour and standard parts like washers.")
    said = words(talk(d, "A hundred and something all up for what?"))
    assert "price WRONG (it's {PRICE})" in d.model.asked[-1][-2]["content"] and "time WRONG" not in d.model.asked[-1][-2]["content"]
    assert "two hundred and fifty" in said.lower() and "half past nine" not in said and "car" not in said


def test_run_dave_stays_while_the_caller_keeps_asking():
    d = dave_told_everything("Usually about an hour, mate.", "Mick's my apprentice, second year.", "Ha, nah.", "Yeah, no worries.")
    for text in ("How long will the job take?", "Who's Mick?"):
        said = words(talk(d, text))
        assert "Maya from the office" not in said and "Anything else" not in said and not d.over
    said = words(talk(d, "Okay, thanks."))
    assert "Maya from the office" in said


def test_run_dave_checks_then_goes_on_the_second_remark_that_is_no_question():
    d = dave_told_everything("Ha, yeah.", "Ha, yeah, mate.")
    talk(d, "My neighbour has a dog")
    assert not d.over and d._checked_in
    said = words(talk(d, "It barks a lot"))
    assert "Maya from the office" in said


def maya_on_the_mobile(*replies):
    m = FreeMaya(RUN, Slots(RUN, *replies))
    m.heard(m.opening()[0].text, False)
    m.marks = {"day": "right", "time": "right", "price": "right"}
    return m


def test_run_maya_never_asks_for_the_callers_own_number():
    m = maya_on_the_mobile("Lovely. Could you give me your mobile number, please?", "Lovely. Could you give me your number, please?")
    m.marks = {"day": "right", "time": "right"}
    said = words(talk(m, "Two hundred and fifty."))
    assert "your mobile" not in said and "your number" not in said
    assert any(w in said.lower() for w in ("his mobile", "dave's mobile", "his number"))
    assert "Dave's mobile" in card(m) or "his mobile" in card(m)


def card(m):
    return m.model.asked[-1][-2]["content"]


def test_run_one_digit_at_a_time_is_only_the_mobile_and_never_the_time():
    m = maya_on_the_mobile("Sure, it's {MOBILE}.")
    lines = talk(m, "Can you tell me the number one digit at a time?")
    assert not any("half past nine" in l.text for l in lines)
    assert any(l.speed == DIGIT_SPEED and RUN.mobile in digits(l.text) for l in lines)


def test_run_a_wrong_task_is_never_close_but():
    m = maya_on_the_mobile("Close, but he needs you to move the car off the driveway.")
    m.marks["address"] = "right"
    said = words(talk(m, "He said something about the sink."))
    assert m.marks["task"] == "wrong" and not said.startswith("Close") and said.startswith("Ah, not quite")


def test_run_the_ending_invites_questions_and_she_does_not_hang_up():
    m = maya_on_the_mobile("Lovely.", "Lovely.", "Usually about an hour, love.")
    talk(m, "0491 572 549.")
    ending = words(talk(m, "Move the car off the driveway."))
    assert "every one" in ending and "Bye" not in ending and ending.rstrip().endswith("?") and not m.over
    assert "an hour" in words(talk(m, "How long will it take?")) and not m.over
    assert "Bye" in words(talk(m, "No, that's all, thanks.")) and m.over


# Real-model run on f44f300 (13 Dec): the price put right, then Mick and the mobile, and never what the price covers

def dave_before_the_mobile(*replies):
    d = FreeDave(RUN, Slots(RUN, *replies), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said, d._beat = "my tap's leaking", {"day", "time", "price"}, 1     # Mick's second half is due before the mobile
    d._quiet = 2                                                # and the mobile is overdue, as in the run
    return d


@pytest.mark.parametrize("model", ["That covers the call-out, labour and standard parts like washers.",
                                   "Two hundred and fifty covers the call-out, labour and standard parts like washers.",
                                   "Ha, yeah, the usual."])
def test_run_a_wrong_price_for_what_gets_the_price_then_what_it_covers_before_mick_or_the_mobile(model):
    d = dave_before_the_mobile(model)
    said = [l.text for l in talk(d, "A hundred and something all up for what?")]
    assert "price WRONG (it's {PRICE})" in d.model.asked[0][-2]["content"]
    assert sum("price" in facts_in(l, RUN) for l in said) == (model.startswith("Two"))     # the model's to say: code adds no fact
    assert not any("Mick" in l or "address" in facts_in(l, RUN) for l in said)
