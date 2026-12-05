"""Faults found by reading the eleventh 50-call run by hand (results/fact_check.json). The sentences are the real ones, moved onto the test job."""
import pytest

from line.dave import asked_for
from line.job import FACTS, facts_in
from tests.test_dave import JOB, Script, Dave, dave, talk

SAID = {"day", "time", "price", "address"}
INSIST = "You said fourteen Banksia Court, but I live at twenty-two King Street."      # calls 20 and 31, about twenty times each


def _dave(said, *replies):
    d = Dave(JOB, Script(*replies), 1)
    d.said = set(said)
    return d


def _say(d, text):
    return " ".join(l.text for l in talk(d, text))


def test_the_model_never_sees_a_wrong_house_number_it_could_agree_to():                 # call 3: "Yeah nah, mate, I reckon so."
    d = _dave(set(), "Yeah nah, mate, I reckon so.")
    said = _say(d, "Hi Dave, my tap is leaking badly, and I'm at number 24.")
    assert d.model.asked == [] and "address" in facts_in(said, JOB)


@pytest.mark.parametrize("text", ["My kitchen tap has been leaking since Tuesday.", "Hello, the tap in unit twelve has been leaking since Tuesday.",
                                  "Hi Dave, tap in unit twelve leaking for six days, and I have three taps."])
def test_an_opening_story_still_gets_small_talk(text):
    d = _dave(set(), "Yeah, them taps, mate.")
    assert _say(d, text).startswith("Yeah, them taps, mate.")


def test_insisting_on_a_wrong_address_gets_one_correction_then_the_sheet_and_the_call_moves_on():
    d = _dave(SAID)
    first, second, third = _say(d, INSIST), _say(d, INSIST), _say(d, INSIST)
    assert facts_in(first, JOB) == {"address"}
    assert second.startswith("That's what I've got on the sheet, mate. Sort it out with Maya.") and facts_in(second, JOB) == {"task"}
    assert "address" not in facts_in(third, JOB) and d.over
    assert d.model.asked == []


def test_insisting_on_several_wrong_facts_is_not_a_loop_either():                       # call 3, about fifteen times
    d = _dave({"day", "time", "price"})
    wrong = "So that's Wednesday at quarter to four, and it'll cost $80, right?"
    assert facts_in(_say(d, wrong), JOB) == {"day", "time", "price"}
    again = _say(d, wrong)
    assert again.startswith("That's what I've got on the sheet") and facts_in(again, JOB) == {"address"}


def test_a_correction_cut_off_before_the_fact_got_out_is_made_again():
    d = _dave(SAID)
    talk(d, INSIST, cut="Number")
    assert "address" in facts_in(_say(d, INSIST), JOB)


@pytest.mark.parametrize("text", ["What's the address?", "Did you say fourteen or forty?"])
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


def test_unit_twelve_is_a_wrong_address_put_right_by_code():                             # call 17
    text = "No, Dave, the address is unit twelve, and I have two kids."
    assert asked_for(text, set(FACTS), JOB) == ["address"]
    d = _dave(set(FACTS), "Yeah nah, mate, I'm flat out onsite.")
    assert "address" in facts_in(_say(d, text), JOB) and d.model.asked == []


@pytest.mark.parametrize("text", ["Hi, my kitchen tap broke on Monday.", "Hello, my tap started leaking on Saturday night.",
                                  "It's been dripping since about nine this morning.", "The last plumber charged me two hundred dollars."])
def test_an_opening_story_with_its_own_day_or_price_gets_small_talk_not_a_correction(text):
    """Reviewing the fix: "my tap broke on Monday" got "Thursday. Thursday afternoon." as the first reply."""
    d = dave("Ah, bugger, mate.")
    assert talk(d, text)[0].text == "Ah, bugger, mate."


def test_but_where_they_say_they_live_is_put_right_at_once():
    d = dave("Yeah, I reckon so.")
    assert "fourteen" in talk(d, "Hi Dave, my tap is leaking badly, and I'm at number 24.")[0].text.lower()
