"""Dhruv's first real call, 11 Dec: "too strict and restrictive like a corporate robot". The caller lines are his, as Deepgram wrote them.

Dave pushed a fact group every turn, before he knew the job, and left while the caller was still explaining.
Maya marked "Quarter past seven means?" as a wrong price and answered "repeat all" with "Sorry, I'm just writing it up."
"""
import pytest

from line.job import FACTS, TASKS, Job, make_job, wrong_claims
from line.maya import Maya
from tests.test_dave import Dave, Script, talk
from tests.test_maya import turn

JOB = Job(day="Wednesday", part="morning", hour=7, minute=15, price=260, mobile="0491570313", task=TASKS[1])
HELLO, WHAT = "Hey, man. How are you?", "Yeah. So what you are talking about?"
NOT_SAID = "Right. You are giving me details, but I haven't said you what type of job I want you to do."
NOT_SEEN = "Yeah. Right. Right, though. But listen, I haven't seen you what type of job I would like you to do, so how you can tell me the things I have to do before I tell you what you need to do."
LEAK = "is good. My... currently, my... I'm hearing a leakage in my bathroom."


def dave(*replies):
    d = Dave(JOB, Script(*replies), 2)
    d.heard(d.opening()[0].text, False)
    return d


def said(d, text):
    from line.job import facts_in
    words = " ".join(l.text for l in talk(d, text))
    return words, facts_in(words, JOB)


# 1. The job first

def test_no_booking_until_he_knows_what_is_wrong():
    d = dave("Yeah good mate, flat out. What's busted?", "Just a noisy site, mate. What's the problem?")
    assert said(d, HELLO) == ("Yeah good mate, flat out. What's busted?", set())
    assert said(d, WHAT)[1] == set()


def test_with_the_model_down_code_asks_what_is_wrong():
    d = dave(RuntimeError("down"))
    assert said(d, HELLO) == ("What's the problem, mate?", set())


def test_after_three_turns_without_the_job_he_comes_anyway():
    d = dave("Yeah good, mate.", "Noisy site, mate.", "Righto.")
    said(d, HELLO), said(d, WHAT)
    words, facts = said(d, "A forward job.")
    assert "I'll come have a look anyway" in words and facts == {"day", "time"}


def test_once_he_knows_the_job_the_facts_follow_and_the_model_is_told_the_job():
    d = dave("Yeah good, mate.", "Ah, bathroom leaks, mate.")
    said(d, HELLO)
    words, facts = said(d, LEAK)
    assert words.startswith("Ah, bathroom leaks, mate.") and facts == {"day", "time"}
    assert "leakage in my bathroom" in d.model.asked[1][0]["content"]
    assert "leakage" not in d.model.asked[0][0]["content"]


@pytest.mark.parametrize("text", ["Hi Dave, my kitchen tap's leaking, can you come and fix it?", "My toilet is blocked.",
                                  "G'day, the hot water's gone cold, are you free this week?"])
def test_a_caller_who_opens_with_the_job_gets_the_facts_at_once(text):
    assert said(dave("Ah, bugger, mate."), text)[1] == {"day", "time"}


def test_asking_for_a_fact_before_the_job_still_gets_it():
    assert said(dave(), "How much do you charge?")[1] == {"price"}


# 2. One thing at a time: answer the turn, then steer back

def test_an_objection_is_answered_without_a_new_fact_then_he_steers_back():
    d = dave("Ah, leaky tap, mate.", "Fair call, mate, what's the job?", "Righto, go on.", "Yeah nah, fair enough.")
    assert said(d, "My tap is leaking.")[1] == {"day", "time"}
    assert said(d, NOT_SAID) == ("Fair call, mate, what's the job?", set())
    assert said(d, NOT_SEEN)[1] == set()
    words, facts = said(d, "No. No. No. No.")
    assert words.startswith("Yeah nah, fair enough.") and facts == {"price"}
    assert any(bridge in words for bridge in ("Anyway, mate.", "Right, so."))


def test_a_question_is_answered_without_a_new_fact():
    d = dave("Ah, leaky tap, mate.", "Yeah, card's fine, mate.")
    said(d, "My tap is leaking.")
    assert said(d, "Do you take card?") == ("Yeah, card's fine, mate.", set())


def test_okay_still_gets_the_next_fact():
    d = dave("Ah, leaky tap, mate.")
    said(d, "My tap is leaking.")
    assert said(d, "Okay.")[1] == {"price"}


# 3. He doesn't leave while they're still explaining

def test_he_checks_before_he_goes_and_goes_after_the_next_turn():
    d = dave("Righto, from the sink pipe, yeah.", "Yeah, I'll sort it.")
    d.said, d.problem = set(FACTS), "leak"
    words, _ = said(d, "from my sink pipe.")
    assert "Anything else?" in words and not d.over
    said(d, "And there's water on the floor.")
    assert d.over


@pytest.mark.parametrize("text", ["Yes.", "Okay, thanks.", "Bye, Dave."])
def test_agreeing_at_the_end_still_lets_him_go(text):
    d = dave()
    d.said, d.problem = set(FACTS), "leak"
    said(d, text)
    assert d.over


# 4. Maya answers a question instead of marking it

def maya(*answers):
    m = Maya(JOB)
    m.heard(m.opening()[0].text, False)
    return m, [turn(m, a) for a in answers]


DAY_UNSURE = ("Uh, I'm not sure because I was just clarifying him what type of job he is going to do in my house, but he just saying out loud "
              "everything, every facts, and I did not notice them. So I'm not sure.")
TIME_UNSURE = "even time, I'm not sure. I haven't noted it."


def test_what_a_fact_means_is_explained_not_marked():
    m, (_, _, means) = maya(DAY_UNSURE, TIME_UNSURE, "Okay. Quarter past seven means?")
    assert "seven fifteen" in means and "morning" in means and "price" not in m.marks
    assert "two hundred" not in means                       # the price isn't given away while she's asking for it


def test_repeat_everything_reads_what_she_has_asked_then_asks_again():
    m, said = maya("Wednesday.", "I don't know.", "Not sure.", "Not sure.", "Can you repeat all things again, please?")
    assert all(w in said[-1] for w in ("Wednesday", "quarter past seven", "two hundred and sixty", "oh-four-nine-one, five-seven-oh, three-one-three"))
    assert "task" not in m.marks and "do" in said[-1].lower().split("three-one-three")[-1]


def test_being_told_she_is_wrong_is_not_an_answer():
    m, said = maya("Wednesday.", "I don't know.", "No. You are giving me wrong answer what I'm asking you.")
    assert "price" not in m.marks and "Sorry" in said[-1]


def test_she_does_not_say_the_same_thing_twice_on_the_transcript():
    m, said = maya(DAY_UNSURE, TIME_UNSURE, "Okay. Quarter past seven means?", "No. You are giving me wrong answer what I'm asking you.",
                   "Uh, not sure.", "Can you repeat all things again, please?", "Hello?", "Um.")
    assert sum("writing it up" in s for s in said) <= 1
    assert len(set(said)) == len(said)


def test_what_she_explains_is_true_in_every_job():
    for seed in range(300):
        j = make_job(seed)
        m = Maya(j)
        m.heard(m.opening()[0].text, False)
        lines = [turn(m, a) for a in ("I don't know.", "Not sure.", "What does that mean?", "I don't understand.", "Can you repeat everything?",
                                      "No idea.", "What was it?", "You're wrong.")]
        for line in lines:
            assert wrong_claims(line, j) == [], line


# Reviewing the replay (11 Dec): he asked "what sort of job?" and in the same breath said he'd come anyway; and "No. No. No." before
# he knew the job got the price.

def test_when_he_has_just_asked_a_question_he_waits_for_the_answer():
    d = dave("Yeah good, mate.", "Noisy site, mate.", "Yeah nah, mate, what sort of job?")
    said(d, HELLO), said(d, WHAT)
    assert said(d, "A forward job.") == ("Yeah nah, mate, what sort of job?", set())


def test_no_before_he_knows_the_job_gets_a_question_not_a_price():
    d = dave("Yeah good, mate.", "Noisy site, mate.", "Fair enough, mate.", "Righto, fair enough, mate.")
    said(d, HELLO), said(d, WHAT)
    assert said(d, "No. No. No. No.")[1] == set()


def test_but_he_never_waits_for_ever():
    d = dave(*["What's the job, mate?"] * 6)
    facts = [said(d, text)[1] for text in (HELLO, WHAT, "A forward job.", "No. No.", "Hmm.")]
    assert {"day", "time"} in facts
