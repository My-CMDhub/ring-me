"""Faults found by reading the ninth 50-call run by hand (results/fact_check.json). The lines are the real ones."""
import pytest

from line.dave import asked_for
from line.job import facts_in
from tests.test_dave import FIRST, JOB, dave, talk


@pytest.mark.parametrize("text, facts", [
    ("Hi Dave, my kitchen tap is leaking badly and I need you to come Thursday at 9 a.m. for 80 dollars, please.", {"time", "price"}),
    ("Please come on Friday.", {"day"})])
def test_a_request_for_something_else_is_never_met_with_no_worries(text, facts):
    said = " ".join(line.text for line in talk(dave(FIRST), text))
    assert "no worries" not in said.lower() and facts <= facts_in(said, JOB)


def test_a_story_with_numbers_in_it_is_not_a_request():
    assert asked_for("Hello, the tap in unit twelve has been leaking since Tuesday.", set(), JOB) is None


@pytest.mark.parametrize("text", ["Need what?", "The receipt for what?"])
def test_for_what_gets_the_task(text):
    assert asked_for(text, {"day", "time"}, JOB) == ["task"]
