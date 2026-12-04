"""Faults found by reading the sixth 50-call run by hand (results/fact_check_run6.json). The lines are the real ones."""
from dataclasses import replace

import pytest

from line.dave import SHOUTS, asked_for
from line.job import FACTS, TASKS, facts_in, rough
from tests.test_dave import JOB, dave, talk

CAR = replace(JOB, task=TASKS[4])


@pytest.mark.parametrize("text", [
    "Okay, I’ll move the car off the driveway; do I need buy any parts?", "I’ll move the car; do I need turn off electricity?",
    "Okay, Thursday at quarter past four, and I move the car off the driveway; do I need pay a deposit?",
    "Okay, I’ll move the car off the driveway, can you bring a washer?"])
def test_a_yes_is_never_given_to_a_second_question_riding_on_a_right_fact(text):
    assert asked_for(text, set(FACTS), CAR) != "right"


@pytest.mark.parametrize("text", ["So, just confirming, you’ll come Thursday at 4:15 in the afternoon?", "You come Thursday at quarter past four?",
                                  "Move the car off the driveway?", "Sorry, did you say I need to move the car off the driveway?"])
def test_a_plain_check_gets_a_yes_without_the_word_right(text):
    assert asked_for(text, set(FACTS), CAR) == "right"


def test_the_price_always_says_what_it_is_for():
    assert all("job" in rough(JOB, ("price",), n) for n in range(4))


def test_a_shout_to_a_workmate_names_him_or_a_tool():
    assert all(any(w in s for w in ("Mick", "spanner", "ladder")) for s in SHOUTS)
    assert not any("the other one" in s.lower() for s in SHOUTS)


@pytest.mark.parametrize("line", ["No worries, mate, the office will know.", "Yeah nah, I reckon someone else can help, mate."])
def test_he_does_not_pass_on_a_remark(line):
    assert line not in [l.text for l in talk(dave(line, line), "My tap is leaking badly.")]
