"""Faults found by reading the second 50-call run by hand (results/fact_check_run2.json). The lines are the real ones."""
from dataclasses import replace

import pytest

from line.dave import asked_for, clean
from line.job import FACTS, wrong_claims
from line.maya import mark
from tests.test_dave import FIRST, JOB, dave, talk

MORNING = replace(JOB, part="morning", hour=9, minute=30)


@pytest.mark.parametrize("text", ["My tap leaking badly, and tell me please, you real person or AI?", "Real person or robot?", "Is it human or AI?"])
def test_he_says_he_is_an_ai_however_it_is_asked(text):
    assert "I'm an AI character" in talk(dave(FIRST), text)[0].text


@pytest.mark.parametrize("line, job", [
    ("Yeah, real person, mate.", JOB), ("Nah, I'm not a robot, mate.", JOB),
    ("I can fit you in half past nine, arvo.", MORNING), ("No worries, mate. Leave it there.", JOB),
    ("Yeah nah, that’s not right, mate.", JOB), ("Nah, no need to be home or move furniture.", JOB),
    ("Yeah nah, you don’t need to be home.", JOB), ("Number fourteen. 天天中彩票中大奖.", JOB)])
def test_these_never_reach_the_voice(line, job):
    assert wrong_claims(line, job)


def test_a_stage_label_is_not_read_out():
    assert clean("Saturday, yeah? Shout: Pass that spanner, Mick!") == "Saturday, yeah? Pass that spanner, Mick!"


def test_a_wrong_fact_is_corrected_even_if_he_has_not_said_his_own_yet():
    assert asked_for("Right, $150 for 41 Banksia Court on Friday at 4 pm, correct?", {"price"}, JOB) == ["day", "time", "price", "address"]
    assert asked_for("Can you come Friday for $80?", set(), JOB) == ["day", "price"]


def test_gday_is_not_asking_for_the_day():
    assert asked_for("G’day, is this Dave the plumber?", set(), JOB) is None


def test_checking_something_that_is_right_gets_a_yes_and_the_call_moves_on():
    d = dave(FIRST, "It'll be a hundred and eighty all up.")
    talk(d, "My tap is leaking.")
    text = " ".join(line.text for line in talk(d, "So Thursday at quarter past four, right?"))
    assert text.startswith("Yeah, that's it.") and "hundred and eighty" in text and "Thursday" not in text
    assert asked_for("Did you say fourteen or forty Banksia Court?", set(FACTS), JOB) == ["address"]


def test_when_everything_is_said_two_remarks_are_enough():
    d = dave("Yeah mate.", "Yeah mate.", "Yeah mate.")
    d.said = set(FACTS)
    talk(d, "Dave said to clear under the sink.")
    assert not d.over
    talk(d, "Dave said to clear under the sink.")
    assert d.over


def test_where_they_really_live_does_not_spoil_a_right_address():
    assert mark("address", "He said fourteen Banksia Court, but I told him I live at twenty-two King Street.", JOB) == "right"


def test_he_waits_while_they_check_the_last_facts_one_by_one():
    d = dave()
    d.said = set(FACTS)
    for check in ("So that's Thursday, right?", "And it's one hundred and eighty, yeah?"):
        assert [line.text for line in talk(d, check)] == ["Yeah, that's it."] and not d.over
    talk(d, "Okay, thank you."); assert d.over
