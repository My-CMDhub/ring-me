"""Dhruv, 11 Dec: a caller knows their own address, so the fourth fact is Dave's mobile number. The key stays "address" inside the code.

The numbers are from ACMA's list for TV, film and creative works (acma.gov.au, read 11 Dec): nobody can be rung by mistake.
"""
from dataclasses import replace
from pathlib import Path

import pytest

from line.dave import asked_for
from line.job import FACTS, MOBILES, facts_in, make_job, plain, rough, wrong_claims
from line.maya import mark
from line.memory import Memory
from tests.test_dave import JOB, dave, talk

ACMA = {"0491570006", "0491570110", "0491570156", "0491570157", "0491570158", "0491570159", "0491570313", "0491570737", "0491571266",
        "0491571491", "0491571804", "0491572549", "0491572665", "0491572983", "0491573087", "0491573770", "0491574118", "0491574632",
        "0491575254", "0491575789", "0491576398", "0491576801", "0491577426", "0491577644", "0491578148", "0491578888", "0491578957",
        "0491579212", "0491579455", "0491579760"}
SAID = "oh-four-nine-one, five-seven-oh, one-five-six"


def test_every_mobile_is_one_kept_for_fiction_and_none_is_ours():
    assert set(MOBILES) <= ACMA and len(MOBILES) >= 4
    assert {make_job(seed).mobile for seed in range(200)} == set(MOBILES[:6])          # a first call; later ones use the rest
    assert not any("442255" in m or "553283" in m for m in MOBILES)


def test_dave_says_every_digit_the_way_a_tradie_does():
    job = replace(JOB, mobile="0491570156")
    assert "Text me when you're home, mate: oh-four-nine-one, five-seven-oh, one-five-six." in [rough(job, ("address",), n) for n in range(3)]


def test_every_wording_of_the_mobile_is_right_and_holds_no_digit_in_every_job():
    for seed in range(300):
        j = make_job(seed)
        for n in range(3):
            for line in (rough(j, ("address",), n), plain(j, "address", n)):
                assert facts_in(line, j) == {"address"} and wrong_claims(line, j) == [] and not any(c.isdigit() for c in line), line


@pytest.mark.parametrize("line", ["Text me on 0491 570 165, mate.", "My mobile's oh four nine one, five seven oh, one six five."])
def test_another_number_is_a_wrong_claim(line):
    job = replace(JOB, mobile="0491570156")
    assert "address" not in facts_in(line, job) and wrong_claims(line, job)


@pytest.mark.parametrize("text, result", [
    ("0491 570 156", "right"), ("Oh four nine one, five seven oh, one five six.", "right"), ("zero four nine one five seven zero one five six", "right"),
    ("It's 0491570156.", "right"), ("0491 570 157", "half"), ("491 570 156", "right"),       # the leading oh dropped, as people do: right (round 3) ("Something one five six.", "half"),
    ("0400 000 001", "wrong"), ("I don't know.", "missed"), ("Um, hello?", None)])
def test_maya_marks_the_digits(text, result):
    assert mark("address", text, replace(JOB, mobile="0491570156")) == result


def test_double_and_triple_are_digits_too():
    assert mark("address", "Oh four nine one, five seven two, double six five.", replace(JOB, mobile="0491572665")) == "right"
    assert mark("address", "0491 578, triple eight.", replace(JOB, mobile="0491578888")) == "right"


@pytest.mark.parametrize("text", ["What's your number?", "Sorry, what's your mobile?", "What number was it?", "Your phone number again?"])
def test_asking_for_his_number_gets_it(text):
    assert asked_for(text, set(FACTS)) == ["address"]
    d = dave()
    d.said, d.problem = set(FACTS), "leak"
    assert "address" in facts_in(" ".join(l.text for l in talk(d, text)), JOB)


def test_his_number_is_not_kept_in_the_saved_words(tmp_path):
    memory = Memory(tmp_path / "calls.db", "s")
    memory.finish(memory.begin("+61400000001"), "hung up", {}, {}, [[1.0, "said", rough(JOB, ("address",))]])
    assert b"nine-one" not in (tmp_path / "calls.db").read_bytes()


def test_the_page_lists_his_mobile():
    page = (Path(__file__).parent.parent / "line/web/try.html").read_text()
    assert "His mobile number" in page and "address" not in page.lower()
