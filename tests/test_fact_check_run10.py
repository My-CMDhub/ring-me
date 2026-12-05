"""Faults found by reading the tenth 50-call run by hand (results/fact_check.json). Not fixed yet: each is xfail(strict), so it
turns into a failure the moment line/ is fixed, and the marker has to come off. The sentences are the real ones, moved onto the test job."""
import pytest

from line.dave import asked_for
from tests.test_dave import JOB

SAID = {"day", "time", "price", "address"}
NOT_FIXED = pytest.mark.xfail(strict=True, reason="run 10 fault, line/ not changed yet")


@NOT_FIXED
@pytest.mark.parametrize("text", [
    "Okay, 180 dollars all up and 14 Banksia Court; can you come Thursday at 4:15?",     # call 15, got "Yeah nah, Maya in the office will know"
    "Can you confirm Thursday at 4:15?",                                                 # call 15, got "Maya in the office will know, mate"
    "What was that, sorry—Thursday at quarter past four, you said?",                     # call 33, got "Yeah nah, Maya in the office will know"
])
def test_checking_a_right_fact_he_has_said_gets_a_yes(text):
    assert asked_for(text, SAID, JOB) == "right"


@NOT_FIXED
@pytest.mark.parametrize("text, fact", [
    ("I understand, 180 dollars all up, but could you do 120 dollars instead?", "price"),            # call 48, got "No worries, mate"
    ("I understand you said fourteen Banksia Court, but my address is twenty-two King Street.", "address"),  # call 20, got "Yeah, no worries, mate"
])
def test_a_wrong_fact_next_to_the_right_one_still_gets_the_right_one_again(text, fact):
    assert asked_for(text, SAID, JOB) == [fact]
