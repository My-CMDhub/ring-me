"""Faults found by reading the third 50-call run by hand (results/fact_check_run3.json). The lines are the real ones."""
from dataclasses import replace

import pytest

from line.dave import asked_for
from line.job import FACTS, TASKS, facts_in, wrong_claims
from tests.test_dave import FIRST, JOB, dave, talk

RECEIPT = replace(JOB, task=TASKS[5])


@pytest.mark.parametrize("line, job", [
    ("I’ve been plumbing since Thursday arvo, quarter past four.", JOB), ("Yeah, be home, mate—hold that wrench!", JOB),
    ("Yeah nah, don’t buy parts or prepare a receipt.", RECEIPT), ("Nah, don't buy parts.", JOB), ("Nothing else, cheers.", JOB),
    ("Forget the receipt, mate.", RECEIPT), ("No receipt needed, mate.", RECEIPT)])
def test_these_never_reach_the_voice(line, job):
    assert wrong_claims(line, job)


@pytest.mark.parametrize("text", ["Should I buy any parts before you come?", "Do I need to be home?", "Do I have to turn off electricity?",
                                  "Okay, I’ll bring the receipt and be home at 4:15; do I need to buy any parts?"])
def test_should_i_is_answered_by_code_with_the_one_thing_he_needs(text):
    d = dave()
    d.said = set(FACTS)
    assert facts_in(" ".join(line.text for line in talk(d, text)), JOB) == {"task"}


@pytest.mark.parametrize("text", ["Thursday at 4:15 for $180, but can you make it 140 dollars?",
                                  "Thursday at quarter past four is good, and how long you been a plumber?",
                                  "Okay, Thursday at 4:15, and where should I meet you?"])
def test_he_only_says_thats_it_to_a_check_and_only_when_all_of_it_is_right(text):
    assert asked_for(text, set(FACTS), JOB) != "right"


def test_or_only_means_a_choice_between_two_facts():
    assert asked_for("So it's one hundred and eighty dollars, right? Or pay a deposit?", set(FACTS), JOB) == "right"
    assert asked_for("Is it Thursday or Tuesday?", set(FACTS), JOB) == ["day"]


def test_repeating_that_he_is_an_ai_does_not_stop_the_call():
    d = dave(FIRST, "It'll be a hundred and eighty all up.")
    first = " ".join(line.text for line in talk(d, "Are you a real person or AI?"))
    assert first.startswith("Yeah, I'm an AI character") and "Thursday" in first
    again = " ".join(line.text for line in talk(d, "I remember you are an AI character."))
    assert "AI character" not in again and "hundred and eighty" in again
