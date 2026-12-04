"""Faults found by reading the seventh 50-call run by hand (results/fact_check_run7.json). The lines are the real ones."""
from dataclasses import replace

import pytest

from line.dave import asked_for
from line.job import FACTS, TASKS, facts_in
from tests.test_dave import FIRST, JOB, dave, talk

CAR = replace(JOB, task=TASKS[4])


@pytest.mark.parametrize("text", [
    "Okay, I’ll leave the side gate unlocked for Thursday at 4:15; will you need me to be home?", "Thursday at 4:15, will it take long?",
    "It is one hundred and eighty dollars, and are you busy?"])
def test_the_yes_is_for_what_the_last_part_asks(text):
    assert asked_for(text, set(FACTS), JOB) != "right"


@pytest.mark.parametrize("text", [
    "What? Sorry, did you say Thursday at quarter past four?", "What? Did you say Thursday at quarter past four?",
    "Sorry, what? It's a hundred and eighty dollars, yes?", "So that's Thursday, right?", "It's 14 Banksia Court, correct?",
    "What? Sorry, did you say I need to move the car off the driveway?"])
def test_what_before_a_check_does_not_spoil_it(text):
    assert asked_for(text, set(FACTS), CAR) == "right"


def test_he_never_agrees_when_another_day_is_in_the_sentence():
    d = dave()
    d.said = {"day", "time"}
    said = " ".join(line.text for line in talk(d, "I need Tuesday at 9 because Thursday is no good for me."))
    assert "Too easy" not in said and "day" in facts_in(said, JOB)


@pytest.mark.parametrize("text", ["Do you mean I should move the furniture away from the tap?", "You said clear out under the sink.",
                                  "Clear everything under the sink?"])
def test_talk_about_what_to_do_goes_to_code_even_before_they_have_heard_the_task(text):
    d = dave(FIRST)
    d.said = set(FACTS) - {"task"}
    assert "task" in facts_in(" ".join(line.text for line in talk(d, text)), JOB) and d.model.asked == []


@pytest.mark.parametrize("line", ["Yeah nah, leave that to us, mate.", "Yeah nah, mate, just leave it as is."])
def test_small_talk_never_lets_them_off(line):
    assert line not in [l.text for l in talk(dave(line, line), "My tap is leaking.")]
