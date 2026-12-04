"""Faults found by reading the eighth 50-call run by hand (results/fact_check_run8.json). The lines are the real ones."""
import pytest

from line.dave import asked_for
from line.job import FACTS, facts_in
from tests.test_dave import FIRST, JOB, dave, talk


@pytest.mark.parametrize("line", ["Yeah nah, I’m not sure, mate.", "Dunno, mate."])
def test_he_is_never_unsure_in_answer_to_a_remark(line):
    d = dave(line, line)
    d.said = {"day", "time", "price"}
    assert line not in [l.text for l in talk(d, "You were saying something about the road.")]


def test_coming_back_to_a_half_heard_address_gets_the_address():
    d = dave()
    d.said = {"day", "time", "price"}
    for text in ("You were saying the number for Banksia Court.", "I don’t know the house number because Dave only said Banksia Court."):
        assert "address" in facts_in(" ".join(l.text for l in talk(d, text)), JOB), text


@pytest.mark.parametrize("text", ["What’s the one more thing, Dave?", "What was the one more thing, sorry?", "What was the last thing?"])
def test_the_one_more_thing_is_the_task(text):
    assert asked_for(text, set(FACTS), JOB) == ["task"]


@pytest.mark.parametrize("text", ["Sorry, the call cut out—what was that?", "Sorry, you’re cutting out.", "Sorry, I missed that."])
def test_a_bad_line_is_a_vague_question(text):
    assert asked_for(text, set(FACTS), JOB) == "vague"


def test_nobody_can_cut_off_the_answer_to_are_you_an_ai():
    assert talk(dave(FIRST), "Are you a real person?")[0].keep_going
