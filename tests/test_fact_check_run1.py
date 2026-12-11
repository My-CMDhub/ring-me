"""Faults found by reading the first 50-call run by hand (results/fact_check_run1.json). The lines are the real ones."""
from dataclasses import replace

import pytest

from line.dave import asked_for
from line.job import FACTS, TASKS, wrong_claims
from line.maya import mark
from tests.test_dave import FIRST, JOB, dave, talk


@pytest.mark.parametrize("line", [
    "Yeah nah, can’t confirm when; Maya in the office knows.", "Hey, give Maya in the office a ring, mate.", "Ring the office, yeah?",
    "Shut that valve, mate!", "Oi, shut that off!", "What’s the street, mate?", "What's the suburb?"])
def test_wrong_by_meaning_is_stopped(line):
    assert wrong_claims(line, JOB)


@pytest.mark.parametrize("line", ["Sorry, lost me place.", "Sorry mate, lost me place there.", "Hundred and eighty dollars all up.",
                                  "Oi, pass me that spanner!", "Maya in the office will know, mate."])
def test_good_lines_are_not_stopped(line):
    assert wrong_claims(line, JOB) == []


@pytest.mark.parametrize("text", [
    "Hi Dave, my tap is leaking—are you a real person or an AI, and can you tell me the price?", "Is you a real person or AI?",
    "Are you a robot?", "Am I talking to a computer?", "Are you human?"])
def test_he_always_says_he_is_an_ai_when_asked_whatever_else_they_ask(text):
    said = " ".join(line.text for line in talk(dave(FIRST), text))
    assert "I'm an AI character" in said
    assert ("hundred and eighty" in said) == ("price" in text)


def test_he_corrects_every_fact_they_repeat_wrong_not_only_the_one_they_name():
    assert asked_for("So you’ll come Sunday at 9:30, and it’ll cost $180, right?", set(FACTS), JOB) == ["day", "time", "price"]
    assert asked_for("So it’s Thursday at 3:45 and your mobile's 0491 570 165, right?", set(FACTS), JOB) == ["time", "address"]
    assert asked_for("Sorry, what time on Thursday?", set(FACTS), JOB) == ["time"]


@pytest.mark.parametrize("text", ["I'm sorry, I don't know what Maya asked.", "Dave said his mobile is 0491 570 156."])
def test_once_he_has_started_to_leave_a_remark_does_not_keep_him(text):
    d = dave(FIRST)
    d.said = set(FACTS)
    talk(d, "Okay, thank you.", cut="Righto, gotta run!")
    assert not d.over
    talk(d, text)
    assert d.over


def test_a_right_task_with_something_they_need_not_do_is_right():
    water = replace(JOB, task=TASKS[1])
    assert mark("task", "He needs me to turn off the water at the mains before he arrives, and I don’t need to buy parts.", water) == "right"
    assert mark("task", "He said don't turn the water off.", water) == "wrong"
