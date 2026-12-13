"""Dhruv, 13 Dec, after his first real call with free Dave: "If I make the same call five to seven times, will Dave still feel like a
real person?" Code's own lines move on from call to call for the same caller, and nothing gets said twice in one breath.
"""
import pytest

from line.dave import STORIES
from line.job import facts_in
from scripts.variety import repeats, seven_calls
from tests.test_dave import talk
from tests.test_free_dave import DAY_TIME, LEAK, free
from tests.test_first_real_call import JOB


@pytest.fixture(scope="module", params=["free", "scripted"])
def calls(request):
    return seven_calls(request.param)


# One mention per fact per reply

def test_a_fact_said_twice_in_one_reply_goes_out_once():
    """13 Dec real call: "Monday arvo, quarter to three. I'll swing by Monday arvo, quarter to three." """
    d = free("Wednesday morning, quarter past seven. " + DAY_TIME)
    lines = [l.text for l in talk(d, LEAK)]
    assert sum(bool(facts_in(l, JOB)) for l in lines) == 1, lines


def test_each_half_of_the_story_is_told_once(calls):
    for job, lines in calls:
        for story in STORIES:
            for to_mick, _ in story:
                assert lines.count(to_mick) <= 1, to_mick
