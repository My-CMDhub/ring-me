"""Faults found by reading the tenth 50-call run by hand (results/fact_check.json). The sentences are the real ones, moved onto the test job."""
from dataclasses import replace

import pytest

from line.dave import asked_for
from line.job import FACTS, TASKS, facts_in, plain
from tests.test_dave import JOB, Script, Dave, talk

SAID = {"day", "time", "price", "address"}
CAR = replace(JOB, task=TASKS[4])


@pytest.mark.parametrize("text", [
    "Okay, 180 dollars all up and 14 Banksia Court; can you come Thursday at 4:15?",     # call 15, got "Yeah nah, Maya in the office will know"
    "Can you confirm Thursday at 4:15?",                                                 # call 15, got "Maya in the office will know, mate"
    "What was that, sorry—Thursday at quarter past four, you said?",                     # call 33, got "Yeah nah, Maya in the office will know"
])
def test_checking_a_right_fact_he_has_said_gets_a_yes(text):
    assert asked_for(text, SAID, JOB) == "right"


@pytest.mark.parametrize("text, fact", [
    ("I understand, 180 dollars all up, but could you do 120 dollars instead?", "price"),            # call 48, got "No worries, mate"
    ("I understand you said fourteen Banksia Court, but my address is twenty-two King Street.", "address"),  # call 20, got "Yeah, no worries, mate"
])
def test_a_wrong_fact_next_to_the_right_one_still_gets_the_right_one_again(text, fact):
    assert asked_for(text, SAID, JOB) == [fact]


def test_no_problem_is_not_turning_a_fact_around():                                    # calls 35, 41, 46
    assert not isinstance(asked_for("No problem, Thursday at quarter past four is good.", {"day", "time"}, JOB), list)


@pytest.mark.parametrize("text, job, fact", [
    ("Sorry, what was the exact amount?", JOB, "price"),                                                  # call 21
    ("What exactly do you need me to have ready?", JOB, "task"),                                          # call 44
    ("What was the exact thing you need me to move off the driveway?", CAR, "task"),                      # call 11
])
def test_other_ways_to_ask_for_a_fact(text, job, fact):
    assert asked_for(text, set(FACTS), job) == [fact]


def _dave(said):
    d = Dave(JOB, Script(), 2)
    d.said = set(said)
    return d


@pytest.mark.parametrize("text, said", [
    ("Thursday at quarter past four, mate.", {"day", "time"}),
    ("Thursday at quarter past four, and I'm at number 22.", {"day", "time"}),
    ("Quarter past four, Thursday arvo, and the call-out is eighty dollars.", {"day", "time"}),     # call 3
    ("I remember you said the address is fourteen Banksia Court, but I live at twenty-two King Street.", SAID),  # call 20
])
def test_the_model_never_answers_a_turn_about_a_fact_he_has_said(text, said):
    d = _dave(said)
    talk(d, text)
    assert d.model.asked == []


def test_a_wrong_fact_in_a_turn_about_facts_is_put_right_not_agreed_to():
    d = _dave({"day", "time"})
    lines = talk(d, "Thursday at quarter past four, and I'm at number 22.")
    assert d.model.asked == []
    assert "address" in facts_in(lines[0].text, JOB) and lines[0].text not in ("No worries.", "Beauty.", "Righto.", "Too easy, mate.")


def test_a_second_question_riding_on_right_facts_reaches_the_model_without_the_facts():
    d = Dave(JOB, Script("Yeah, I've got a bag of them."), 2)
    d.said = set(FACTS)
    talk(d, "Okay, Thursday at quarter past four, can you bring a washer?")
    asked = d.model.asked[0][-1]["content"].lower()
    assert "washer" in asked and "thursday" not in asked and "four" not in asked


def test_where_was_i_only_when_a_fact_was_cut_off():
    d = Dave(JOB, Script("Twenty years, mate."), 2)
    d.said = set(FACTS)
    talk(d, "Thursday at quarter past four, is that right?", cut="Yeah, that")
    assert not talk(d, "How long have you been a plumber?")[0].text.startswith("Where was I")
    d = _dave(set())
    talk(d, "My tap is leaking.", cut="Yeah, no worries, mate. I'll swing by")       # the job first, since the first real call
    assert talk(d, "Okay, cheers.")[0].text.startswith("Where was I")


def test_a_sentence_after_a_full_stop_starts_with_a_capital():
    assert ". Fourteen Banksia Court." in plain(JOB, "address", 2)


def test_a_right_fact_with_a_second_question_gets_its_yes_from_code_first():
    """"Yeah nah, no worries" to the washer, straight after "Thursday at 4:15", sounds like a no to Thursday (found reviewing the fix)."""
    d = Dave(JOB, Script("Yeah nah, no worries."), 2)
    d.said = set(FACTS)
    lines = [l.text for l in talk(d, "So Thursday at quarter past four, and can you bring a washer?")]
    assert lines[:2] == ["Yep, I'll swing by Thursday arvo, quarter past four.", "Yeah nah, no worries."]   # names the fact: run 11, call 26
