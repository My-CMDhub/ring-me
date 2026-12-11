"""Faults found by reading the eleventh 50-call run by hand (results/fact_check.json). The sentences are the real ones, moved onto the test job."""
import pytest

from line.dave import asked_for
from line.job import FACTS, facts_in
from tests.test_dave import JOB, Script, Dave, dave, talk

SAID = {"day", "time", "price", "address"}
INSIST = "You said 0491 570 156, but it's 0491 570 165."      # calls 20 and 31 (an address then), about twenty times each


def _dave(said, *replies):
    d = Dave(JOB, Script(*replies), 1)
    d.said = set(said)
    return d


def _say(d, text):
    return " ".join(l.text for l in talk(d, text))


@pytest.mark.parametrize("text", ["My kitchen tap has been leaking since Tuesday.", "Hello, the tap in unit twelve has been leaking since Tuesday.",
                                  "Hi Dave, tap in unit twelve leaking for six days, and I have three taps."])
def test_an_opening_story_still_gets_small_talk(text):
    d = _dave(set(), "Yeah, them taps, mate.")
    assert _say(d, text).startswith("Yeah, them taps, mate.")


def test_insisting_on_a_wrong_address_gets_one_correction_then_the_sheet_and_the_call_moves_on():
    d = _dave(SAID)
    first, second, third = _say(d, INSIST), _say(d, INSIST), _say(d, INSIST)
    assert facts_in(first, JOB) == {"address"}
    assert second.startswith("I've got oh-four-nine-one, five-seven-oh, one-five-six, on the sheet, mate.") and facts_in(second, JOB) == {"address", "task"}
    assert "address" not in facts_in(third, JOB) and d.over
    assert d.model.asked == []


def test_insisting_on_several_wrong_facts_is_not_a_loop_either():                       # call 3, about fifteen times
    d = _dave({"day", "time", "price"})
    wrong = "So that's Wednesday at quarter to four, and it'll cost $80, right?"
    assert facts_in(_say(d, wrong), JOB) == {"day", "time", "price"}
    again = _say(d, wrong)
    assert again.startswith("I've got Thursday afternoon, quarter past four, a hundred and eighty dollars, on the sheet") and facts_in(again, JOB) == {"day", "time", "price", "address"}


def test_a_correction_cut_off_before_the_fact_got_out_is_made_again():
    d = _dave(SAID)
    talk(d, INSIST, cut="Number")
    assert "address" in facts_in(_say(d, INSIST), JOB)


@pytest.mark.parametrize("text", ["What's your mobile?", "Did you say the number ends one five six or one six five?"])
def test_asking_for_a_fact_again_and_again_always_gets_it(text):
    d = _dave(set(FACTS))
    assert all("address" in facts_in(_say(d, text), JOB) for _ in range(3))


@pytest.mark.parametrize("text", ["No worry, Thursday at quarter past four is good.", "No wories, Thursday at quarter past four is good."])
def test_no_worry_is_not_turning_a_fact_around(text):                                  # call 2
    assert not isinstance(asked_for(text, {"day", "time"}, JOB), list)


def test_a_yes_no_side_question_after_right_facts_gets_a_yes_that_names_them():        # call 26: "Yeah, that's it. Maya in the office will know."
    d = _dave(set(FACTS), "Maya in the office will know.")
    lines = [l.text for l in talk(d, "Okay, Thursday at quarter past four for 180 dollars—is that including parts?")]
    assert lines[0].startswith("Yep, ") and facts_in(lines[0], JOB) == {"day", "time", "price"}
    assert lines[1] == "Maya in the office will know."


@pytest.mark.parametrize("text", ["Hi, my kitchen tap broke on Monday.", "Hello, my tap started leaking on Saturday night.",
                                  "It's been dripping since about nine this morning.", "The last plumber charged me two hundred dollars."])
def test_an_opening_story_with_its_own_day_or_price_gets_small_talk_not_a_correction(text):
    """Reviewing the fix: "my tap broke on Monday" got "Thursday. Thursday afternoon." as the first reply."""
    d = dave("Ah, bugger, mate.")
    assert talk(d, text)[0].text == "Ah, bugger, mate."
