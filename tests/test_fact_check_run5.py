"""Faults found by reading the fifth 50-call run by hand (results/fact_check_run5.json). The lines are the real ones."""
import pytest

from line.job import FACTS, GROUPS, rough
from tests.test_dave import FIRST, JOB, dave, talk


@pytest.mark.parametrize("text", ["Dave said to clear everything out from under the sink.", "Okay, Thursday at quarter past four for a hundred and eighty dollars.",
                                  "I remember the address is fourteen Banksia Court."])
def test_repeating_a_fact_right_is_agreed_with_by_code_not_by_the_model(text):
    d = dave()
    d.said = set(FACTS) - {"address"} if "Banksia" not in text else set(FACTS) - {"price"}
    said = [line.text for line in talk(d, text)]
    assert d.model.asked == [] and not any("Maya" in s for s in said[:1])


def test_checking_the_task_gets_a_yes():
    d = dave()
    d.said = set(FACTS)
    assert [line.text for line in talk(d, "Clear everything out from under the sink?")] == ["Yeah, that's it."]


def test_he_is_the_plumber_so_maya_is_only_for_questions():
    d = dave("Yeah, no worries mate, Maya in the office will sort that.", "No worries, mate.")
    assert talk(d, "My tap is leaking badly.")[0].text == "No worries, mate."
    d = dave("Maya in the office will know, mate.")
    assert talk(d, "Do you take card?")[0].text == "Maya in the office will know, mate."


def test_no_wording_leans_on_an_idiom_that_means_nothing_when_cut_short():
    assert not any("call it" in rough(JOB, g, n).lower() for g in GROUPS for n in range(4))
