"""The coordinator's real-model dry run of 4 varied scripted calls on v20 (17 Dec). Caller lines as the scripts said them.

1. Dave's mobile went out twice in every telling: "My mobile's X. That's X."
2. "What?" before any fact got the whole opening again, and the same fed-up lead-in, four times.
3. Maya opened 5 of 6 turns with "Lovely".
4. "Say that again?" after the task got the same long sentence back.
5. Maya: "Wednesday in the arvo, quarter to five in the arvo."
"""
import re

import pytest

from line.dave import FED_UP, Dave
from line.free_dave import FreeDave
from line.job import FACTS, TASKS, Job, facts_in, plain, says_task, spoken
from tests.test_dave import Script
from tests.test_free_maya import Down, free, turn, words
from tests.test_playback import answer

JOB = Job("Wednesday", "afternoon", 4, 45, 180, "0491571804", TASKS[2])
NUMBER = spoken(JOB.mobile)
CHAT = ["Yeah, no worries, mate."] * 12


def text(lines):
    return " ".join(l.text for l in lines)


def dave(cls=Dave, said=(), problem="My tap's leaking.", replies=CHAT):
    d = cls(JOB, Script(*replies), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = problem, set(said)
    return d


# 1. His mobile once a telling

@pytest.mark.parametrize("n", range(3))
def test_every_wording_of_his_mobile_says_it_once(n):
    assert plain(JOB, "address", n).lower().count(NUMBER) == 1


@pytest.mark.parametrize("cls", [Dave, FreeDave])
def test_your_number_gets_it_once(cls):
    d = dave(cls, said=("day", "time", "price", "address"))
    if cls is FreeDave:                                         # the model's turn now: its slot is said once, whatever it writes
        d.model.replies.insert(0, "Yeah, it's {MOBILE}. Text me on {MOBILE}.")
    assert text(answer(d, "Your number?")).lower().count(NUMBER) == 1


# 2. "What?" before any fact

@pytest.mark.parametrize("cls", [Dave, FreeDave])
def test_what_before_any_fact_gets_a_short_varied_re_ask_not_the_opening(cls):
    d = dave(cls, problem=None, replies=["Yeah, Dave here. What's happening at the place, mate? Tap, toilet, leak or drain?"] + CHAT)
    first = text(answer(d, "Hello?"))
    said = [text(answer(d, "What?")) for _ in range(4)]
    assert len(set(said)) == 4, said
    assert not any(first in s for s in said)
    assert all("problem" in s.lower() or "what's" in s.lower() for s in said)


def test_the_fed_up_lead_ins_never_repeat_in_a_row_of_whats():
    d = dave(Dave, said=("day", "time"))
    answer(d, "What time?")
    said = [text(answer(d, "What?")) for _ in range(5)]
    leads = [f for s in said for f in FED_UP if s.startswith(f)]
    assert len(leads) == len(set(leads)), said


# 4. Say that again, after the task

@pytest.mark.parametrize("task", TASKS)
def test_say_that_again_after_the_task_is_shorter_and_reworded(task):
    job = Job("Wednesday", "afternoon", 4, 45, 180, "0491571804", task)
    d = Dave(job, Script(*CHAT), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = "My tap's leaking.", {"day", "time", "price", "address"}
    told = text(answer(d, "What do you need me to do?"))
    assert says_task(told, task)
    again = text(answer(d, "Wait, wait. Say that again?"))
    assert again != told and says_task(again, task) and len(again) < len(told), (told, again)


# 3 and 5. Maya's openers and the part of day

def test_maya_never_opens_with_the_same_reaction_twice_in_a_row_or_three_times():
    m = free("Lovely, Wednesday. What time?", "Lovely, he said quarter to five, in the arvo. And the price?",
             "Lovely, that's right. Did you get his mobile?", "Lovely. And what does he need from you?",
             "Lovely, he needs you to put the dog out the back.", job=JOB)
    said = [words(turn(m, t)) for t in ("Wednesday.", "Quarter to five.", "180 dollars.", "0491 571 804", "Put the dog out.")]
    openers = [re.match(r"\W*(\w+)", s)[1].lower() for s in said]
    assert openers.count("lovely") <= 2 and all(a != b or a != "lovely" for a, b in zip(openers, openers[1:])), said


def test_maya_without_a_model_varies_her_reactions():
    m = free(model=Down(), job=JOB)
    said = [words(turn(m, t)) for t in ("Wednesday.", "Quarter to five.", "180 dollars.", "0491 571 804")]
    first = [s.split()[0].strip(",.").lower() for s in said]
    assert all(a != b for a, b in zip(first, first[1:])), said


def test_maya_says_the_part_of_day_once_with_day_and_time():
    m = free("Lovely, Wednesday in the arvo, quarter to five in the arvo. And the price?", job=JOB)
    said = words(turn(m, "Wednesday, quarter to five."))
    assert said.count("in the arvo") == 1 and "quarter to five" in said and "Wednesday" in said, said


def test_a_worn_reaction_word_is_only_cut_when_it_stands_alone():
    """v20 rerun: "Lovely chatting. Bye!" came out as "Chatting. Bye!" once "lovely" was worn."""
    from line.free_maya import REACTION
    assert REACTION.match("Lovely, Monday it is.") and REACTION.match("Perfect. And the price?") and REACTION.match("Good on you!")
    assert not REACTION.match("Lovely chatting. Bye!") and not REACTION.match("Great to hear from you.")
