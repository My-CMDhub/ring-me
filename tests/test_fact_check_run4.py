"""Faults found by reading the fourth 50-call run by hand (results/fact_check_run4.json). The lines are the real ones."""
import pytest

from line.job import FACTS, TASKS, facts_in, make_job, plain
from tests.test_dave import FIRST, JOB, dave, talk


@pytest.mark.parametrize("line", ["Yeah nah, I’m real, mate.", "Yeah, mate, I can do that.", "Bathroom renos, yeah, a hundred and eighty dollars all up.",
                                  "I’ve been plumbing Thursday arvo, quarter past four.", "ninety was for oh four nine one, five seven oh, one five six"])
def test_these_never_reach_the_voice(line):
    d = dave(line, line)
    d.said = {"day", "time"}
    assert line not in " ".join(l.text for l in talk(d, "How long you been a plumber?"))


def test_when_asked_if_he_is_real_the_model_gets_no_say():
    d = dave()
    said = [line.text for line in talk(d, "Hi Dave, are you a real person or an AI?")]
    assert "I'm an AI character" in said[0] and d.model.asked == []


def test_the_task_is_never_worded_as_if_he_might_do_it_himself():
    for task in TASKS:
        for seed in range(6):
            job = make_job(seed)
            for n in range(3):
                assert "can you" not in plain(job, "task", n).lower()


@pytest.mark.parametrize("text, facts", [
    ("Okay, $170 for Friday morning, and text you on 0491 570 165.", {"day", "price", "address"}),
    ("So you'll come Thursday at quarter past four, for 420 dollars.", {"price"}),
    ("I remember your old quote was ninety dollars.", {"price"})])
def test_a_wrong_fact_is_put_right_even_when_it_is_not_a_question(text, facts):
    d = dave()
    d.said = set(FACTS)
    assert facts <= facts_in(" ".join(line.text for line in talk(d, text)), JOB) and not d.over


def test_can_you_come_today_gets_the_day():
    assert "Thursday" in talk(dave(FIRST), "My tap is leaking badly, can you come today?")[0].text
