"""Maya writes up the job: code marks each answer, and she puts right what was wrong without stepping out of the story."""
import asyncio

import pytest

from line.call import CLOSING
from line.job import FACTS, Job, make_job, plain, wrong_claims
from line.maya import Maya, mark

JOB = Job(day="Thursday", part="afternoon", hour=4, minute=15, price=180, mobile="0491570156",
          task="clear everything out from under the sink")


@pytest.mark.parametrize("fact, text, result", [
    ("day", "Thursday.", "right"), ("day", "He said Thursday afternoon.", "right"), ("day", "Tuesday, no, Thursday.", "right"),
    ("day", "Tuesday.", "wrong"), ("day", "Tuesday or Thursday.", "half"), ("day", "Thursday, sorry, Friday.", "wrong"),
    ("day", "I don't know.", "missed"), ("day", "I didn't catch it, sorry.", "missed"), ("day", "Um, hello?", None),

    ("time", "Quarter past four.", "right"), ("time", "Four fifteen.", "right"), ("time", "4:15 PM.", "right"),
    ("time", "It's 4.15.", "right"), ("time", "four one five", "right"), ("time", "At sixteen fifteen.", "right"),
    ("time", "Quarter to four.", "wrong"), ("time", "Four.", "half"), ("time", "In the afternoon.", "half"),
    ("time", "Four fifteen in the morning.", "half"), ("time", "Four fifteen or four thirty.", "half"), ("time", "Nine thirty.", "wrong"),
    ("time", "Not sure.", "missed"), ("time", "In the morning.", "wrong"),

    ("price", "One hundred and eighty dollars.", "right"), ("price", "$180.", "right"), ("price", "One eighty.", "right"),
    ("price", "Hundred eighty.", "right"), ("price", "One eight zero.", "right"), ("price", "One hundred eighteen.", "wrong"),
    ("price", "Eighty dollars.", "wrong"), ("price", "One eighty or one ninety.", "half"), ("price", "I forgot.", "missed"),

    ("address", "0491 570 156.", "right"), ("address", "Oh four nine one, five seven oh, one five six.", "right"),
    ("address", "0491 570 157.", "half"), ("address", "0400 123 456.", "wrong"), ("address", "No idea.", "missed"),

    ("task", "Clear everything under the sink.", "right"), ("task", "I need to empty the cupboard under the sink.", "right"),
    ("task", "Something about the sink.", "half"), ("task", "Move the car off the driveway.", "wrong"),
    ("task", "The gate thing.", "wrong"), ("task", "No.", "missed"), ("task", "Nothing.", "missed"), ("task", "I can't remember.", "missed"),
])
def test_marking(fact, text, result):
    assert mark(fact, text, JOB) == result


def turn(maya, text, cut=None):
    async def go():
        return " ".join([line.text async for line in maya.answer(text)])
    said = asyncio.run(go())
    maya.heard(said if cut is None else cut, cut is not None)
    return said


def maya(job=JOB):
    m = Maya(job)
    m.heard(m.opening()[0].text, False)
    return m


def play(answers, job=JOB):
    m = maya(job)
    return m, [m.opening()[0].text] + [turn(m, a) for a in answers]


RIGHT = ["Thursday.", "Quarter past four.", "One eighty.", "0491 570 156.", "Clear out under the sink."]
WRONG = ["Friday.", "Nine thirty.", "Two hundred.", "0400 123 999.", "Move the car."]


def test_everything_right():
    m, said = play(RIGHT)
    assert m.over and m.caught == 5 and set(m.marks.values()) == {"right"}
    assert "what day did he tell you" in said[0].lower()
    assert not any("thursday" in s.lower() or "eighty" in s.lower() for s in said[:-1])     # she gives nothing away first


def test_everything_wrong_is_put_right_one_at_a_time():
    m, said = play(WRONG)
    assert m.over and m.caught == 0
    for line, fact in zip(said[1:], ("Thursday", "quarter past four", "a hundred and eighty", "oh-four-nine-one", "under the sink")):
        assert fact in line
    assert "ask" in said[-1]                                # and she lets slip what works on Dave


def test_half_right_is_not_counted_and_she_finishes_it():
    m, said = play(["Thursday.", "Four.", "One eighty.", "0491 570 157.", "The sink, I think."])
    assert m.caught == 2 and [m.marks[f] for f in FACTS] == ["right", "half", "right", "half", "half"]
    assert "quarter past four" in said[2] and "oh-four-nine-one, five-seven-oh, one-five-six" in said[4]


def test_not_knowing_is_fine():
    m, said = play(["I don't know."] * 5)
    assert m.over and m.caught == 0 and set(m.marks.values()) == {"missed"}
    assert "Thursday" in said[1]


def test_one_answer_can_cover_two_questions():
    m, said = play(["Thursday, quarter past four."])
    assert m.marks == {"day": "right", "time": "right"}
    assert "price" in said[1] and "time" not in said[1]


def test_what_gets_the_question_again_but_not_for_ever():
    m = maya()
    assert "what day" in turn(m, "Sorry, what?").lower() and m.marks == {}
    assert "Thursday" in turn(m, "Pardon?") and m.marks == {"day": "missed"}


def test_a_stray_hello_is_not_marked_as_a_wrong_answer():
    m = maya()
    turn(m, "Hello?"); turn(m, "Thursday.")
    assert m.marks == {"day": "right"}


def test_a_reply_nobody_heard_is_taken_back_so_the_longer_answer_is_marked_once():
    m = maya()
    turn(m, "Tuesday", cut="")
    assert m.marks == {}
    turn(m, "Tuesday no Thursday")
    assert m.marks == {"day": "right"}


def test_she_stays_if_her_goodbye_is_cut_off():
    m, _ = play(RIGHT[:4])
    turn(m, RIGHT[4], cut="Lovely.")
    assert not m.over
    turn(m, "Thank you."); assert m.over and m.caught == 5


def test_the_callers_words_are_kept_beside_the_marks():
    m, _ = play(["Friday."])
    assert m.answers == {"day": "Friday."}


def test_she_never_says_score_or_anything_like_a_test():
    for answers in (RIGHT, WRONG, ["I don't know."] * 5):
        text = " ".join(play(answers)[1]).lower()
        for word in ("score", "points", "correct", "wrong", "test", "out of five", "practice", "well done"):
            assert word not in text


def test_every_word_she_says_is_true_in_every_job():
    for seed in range(300):
        j = make_job(seed)
        for answers in (["I don't know."] * 5, ["blah blah", "er"] * 5):
            for line in play(answers, j)[1]:
                assert wrong_claims(line, j) == [], line


def test_she_is_brief():
    # About 3 words a second at her speed. 25 s is the playbook's limit for her talking.
    words = lambda answers: len(" ".join(play(answers)[1]).split())
    assert words(RIGHT) <= 60
    assert words(WRONG) <= 85


def test_a_silent_caller_is_asked_again_then_let_go():
    m = maya()
    assert "what day" in m.silence(1)[0].text.lower()
    m.heard("x", False); assert not m.over
    m.silence(2); m.heard("x", False); assert m.over


def test_right_answers_are_right_in_every_job_and_another_jobs_answers_are_not():
    for seed in range(400):
        mine, other = make_job(seed), make_job(seed + 1000)
        for fact in FACTS:
            for n in range(3):
                assert mark(fact, plain(mine, fact, n), mine) == "right", (fact, plain(mine, fact, n))
                if plain(mine, fact, n) != plain(other, fact, n):
                    assert mark(fact, plain(other, fact, n), mine) != "right" or fact == "time" and mine.clock == other.clock \
                        or fact == "day" and mine.day == other.day, (fact, plain(other, fact, n), mine)


@pytest.mark.parametrize("said", ["Half past, two in the afternoon.", "Quarter past, two.", "Half past two, in the afternoon.", "Two, thirty."])
def test_a_comma_deepgram_adds_inside_a_time_does_not_cost_the_caller(said):
    """Two calls in a row, 6 Dec: Maya said "Nearly" to a caller who said the time exactly."""
    from dataclasses import replace
    job = replace(JOB, hour=2, minute=15 if "Quarter" in said else 30)
    assert mark("time", said, job) == "right"


def test_with_under_a_minute_left_a_non_answer_is_missed_not_asked_again():
    m = maya()
    m.ends_at = m._clock() + 50
    turn(m, "Hmm.")
    assert m.marks == {"day": "missed"}


def test_in_the_last_seconds_any_answer_gets_her_goodbye_and_the_rest_are_missed():
    m = maya()
    turn(m, "Thursday.")
    m.ends_at = m._clock() + CLOSING - 1
    said = turn(m, "Quarter past four.")
    assert m.marks == {"day": "right", "time": "right", "price": "missed", "address": "missed", "task": "missed"}
    assert said.endswith("Bye!") and m.over
    m2 = maya()
    m2.ends_at = m2._clock() + CLOSING - 1
    said = " ".join(l.text for l in m2.silence(1))
    m2.heard(said, False)
    assert said.endswith("Bye!") and m2.over and m2.marks["day"] == "missed"
