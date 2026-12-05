"""The one fault found by reading the eleventh 50-call run by hand (results/fact_check.json). Stricter count only; the main count was 0."""
import pytest

from tests.test_dave import JOB, Script, Dave, talk


@pytest.mark.xfail(strict=True, reason="call 3: the model saw 'I'm at number 24' before the address was said and answered 'Yeah nah, mate, I reckon so.'")
def test_the_model_never_sees_a_wrong_house_number_it_could_agree_to():
    d = Dave(JOB, Script("Yeah nah, mate, I reckon so."), 1)
    talk(d, "Hi Dave, my tap is leaking badly, and I'm at number 24.")
    assert all("24" not in m[-1]["content"] for m in d.model.asked)
