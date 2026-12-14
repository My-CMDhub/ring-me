"""Real call 38 (14 Dec, Heroku v18, browser). The caller lines are as Deepgram Flux wrote them. Dave's mobile was 0491 570 313.

1. Deepgram wrote a spoken "oh" as the letter "o": "Mobile is o 491 570 313." Maya marked a right mobile half.
2. "Thursday, nine thirty." to her day question: she asked the time anyway, then blamed the noisy line for "I already told you".
3. "What the last three digits you said? Two one three?" got the whole number, twice; so did "Tell me only last three digits."
"""
import pytest

from line.dave import DIGIT_GAP, THATS_IT, Dave, asked_for
from line.free_dave import FreeDave
from line.free_maya import FreeMaya, clauses
from line.job import TASKS, Job, _numbers_as_digits, digits, facts_in, spoken
from line.maya import mark
from line.memory import PHONE_NUMBER
from tests.test_dave import Script
from tests.test_free_maya import Down, free, turn, words
from tests.test_playback import answer, dave_knows_the_job

JOB = Job("Thursday", "morning", 9, 30, 180, "0491570313", TASKS[0])
NUMBER = spoken(JOB.mobile)


# 1. "o" for "oh"

@pytest.mark.parametrize("said", ["Mobile is o 491 570 313.", "Mobile is O 491 570 313.",
                                  "Mobile is o four nine one five seven o three one three",
                                  "Mobile is o4 91 570 313", "Mobile is o491 570 313", "Mobile is O491570313.",
                                  "Oh, four, nine, one, five, seven, Oh, three, one, three.",
                                  "o, four nine one, five seven o, three one three"])
def test_a_spoken_oh_written_as_the_letter_o_is_a_zero_in_his_mobile(said):
    assert mark("address", said, JOB) == "right"
    assert any("address" in f for p, f in clauses(said))
    assert "address" in facts_in(said, JOB)


def test_a_read_back_with_o_for_oh_gets_his_yes():
    said = {"day", "time", "price", "address"}
    assert asked_for("So it's o491 570 313?", said, JOB) == "right"
    assert asked_for("So it's o491 570 213?", said, JOB) == ["address"]          # was ["price"]: 491, 570 and 213 read as numbers


@pytest.mark.parametrize("said", ["My number is o4 12 345 678.", "it's o 412 345 678", "o four one two three four five six seven eight"])
def test_a_callers_own_number_with_o_is_still_masked_whole(said):
    masked = PHONE_NUMBER.sub("[number] ", said)
    assert not any(c.isdigit() for c in masked) and not any(w in masked.lower().split() for w in ("o", "four", "eight")), masked


@pytest.mark.parametrize("text, same", [("Thursday at nine o'clock.", "thursday at 900 ."),
                                        ("Nine o’clock, mate.", None),
                                        ("O well, one eighty all up.", "o well , 180 all up ."),
                                        ("Big O, quarter past two.", None),
                                        ("A cup o tea at half past nine.", None)])
def test_an_o_outside_a_number_changes_no_time_or_price(text, same):
    """The letter on its own or in "o'clock" is no digit: times and prices read as before."""
    out = _numbers_as_digits(text)
    assert "0" not in out.replace("900", "").replace("215", "").replace("930", "").replace("180", "")
    if same:
        assert out == same
    assert digits("nine o'clock") == "9" and digits("Big O, the letter") == ""


# 2. The time given with the day

def test_a_time_given_with_the_day_is_marked_and_not_asked_again():
    m = free(model=Down(), job=JOB)
    said = words(turn(m, "Thursday, nine thirty."))
    assert m.marks == {"day": "right", "time": "right"}
    assert "time" not in said.lower() and any(w in said.lower() for w in ("price", "cost", "much"))


def test_i_already_told_you_finds_the_time_in_their_earlier_answer():
    m = free(model=Down(), job=JOB)
    turn(m, "Thursday, ten thirty.")                            # a wrong time beside the day isn't marked on its own
    assert m.marks == {"day": "right"}
    said = words(turn(m, "I already say to you the time."))
    assert m.marks["time"] == "wrong" and "half past nine" in said
    assert "noisy" not in said.lower() and "line" not in said.lower()


def test_i_already_told_you_with_nothing_said_is_a_plain_re_ask_not_the_noisy_line():
    m = free(model=Down(), job=JOB)
    turn(m, "Thursday.")
    said = words(turn(m, "I already told you."))
    assert "time" not in m.marks and "time" in said.lower()
    assert "noisy" not in said.lower() and "rough line" not in said.lower()


# 3. Part of his mobile

def told_the_mobile(cls):
    d = dave_knows_the_job(cls, *["Yeah, no worries, mate."] * 6)
    assert "address" in facts_in(" ".join(l.text for l in answer(d, "Okay.")), d.job)
    assert "address" in d.said
    return d


def digit_line(lines):
    assert len(lines) == 1, [l.text for l in lines]
    line = lines[0]
    assert NUMBER not in line.text.lower() and not facts_in(line.text, JOB)
    return line


@pytest.mark.parametrize("cls", [Dave, FreeDave])
def test_a_wrong_read_back_of_the_last_three_gets_just_those_three(cls):
    d = told_the_mobile(cls)
    line = digit_line(answer(d, "What the last three digits you said? Two one three?"))
    assert line.text.startswith("Nah") and line.text.lower().endswith("three, one, three.") and line.gap == DIGIT_GAP


@pytest.mark.parametrize("cls", [Dave, FreeDave])
@pytest.mark.parametrize("asked, part", [("Yeah. I said only last three digits. Tell me only last three digits.", "three, one, three"),
                                         ("What are the last four digits?", "oh, three, one, three"),
                                         ("Sorry, the first four?", "oh, four, nine, one"),
                                         ("What was after 0491?", "five, seven, oh, three, one, three"),
                                         ("And after five seven oh?", "three, one, three")])
def test_part_of_his_mobile_asked_for_is_just_that_part(cls, asked, part):
    d = told_the_mobile(cls)
    line = digit_line(answer(d, asked))
    assert line.text.lower().rstrip(".") == part and len(line.pieces) == len(part.split(", "))


@pytest.mark.parametrize("cls", [Dave, FreeDave])
@pytest.mark.parametrize("asked", ["Ends in 313?", "The last three digits are three one three?", "Starts with 0491?"])
def test_a_right_partial_read_back_gets_his_yes(cls, asked):
    d = told_the_mobile(cls)
    said = " ".join(l.text for l in answer(d, asked))
    assert said in THATS_IT                                     # code's yes, and nothing from the model riding on it


def test_a_part_after_a_what_resets_his_temper():
    d = told_the_mobile(Dave)
    answer(d, "What?"); answer(d, "What?")
    assert d._louder == 2
    answer(d, "The last three digits?")
    assert d._louder == 0


def test_a_price_read_back_is_not_a_part_of_his_mobile():
    d = told_the_mobile(Dave)
    said = " ".join(l.text for l in answer(d, "Is it one three oh?"))
    assert not said.startswith("Nah, ")


def test_her_own_noisy_line_excuse_is_rewritten_when_they_say_they_told_her():
    m = free("Thursday, lovely. What time did he say?", "Sorry, I missed that on the noisy line. And what time?",
             "Sorry about that. And the time he gave you?", job=JOB)
    turn(m, "Thursday.")
    said = words(turn(m, "I already say to you the time."))
    assert "noisy" not in said.lower() and said.endswith("?") and m.rejected
