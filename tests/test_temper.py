"""Dhruv, 5 Dec: the same shout about the ladder three times over killed the realism, and Dave should get fed up the way a person does."""
import pytest

from line.call import Line
from line.dave import STORIES
from line.job import facts_in, make_job, not_small_talk
from line.mixer import Leveller
from tests.test_dave import FIRST, JOB, dave, talk


def words(lines):
    return " ".join(l.text for l in lines)


def lost(d, times):
    return [talk(d, "What?") for _ in range(times)]


# Side talk

def test_a_shout_to_mick_is_never_repeated_and_neither_is_the_small_talk():
    d = dave(FIRST)
    first = talk(d, "My tap is leaking.")
    assert any(l.away for l in first)
    for again in lost(d, 4):
        assert not any(l.away for l in again) and FIRST not in words(again)


def test_the_story_moves_on_during_the_call():
    d = dave(FIRST)
    said = [l for text in ("My tap is leaking.", "Okay.", "Okay.", "Okay.") for l in talk(d, text)]
    away = [l.text for l in said if l.away]
    assert away in [[beat[0] for beat in story] for story in STORIES]


def test_different_jobs_get_different_stories():
    from line.dave import Dave
    assert len({Dave(make_job(seed), None, 2).story for seed in range(60)}) == len(STORIES)


@pytest.mark.parametrize("text", [t for story in STORIES for beat in story for t in beat])
def test_side_talk_cannot_be_taken_for_a_fact_or_an_order(text):
    for seed in range(200):
        assert not not_small_talk(text, make_job(seed)), text


def test_turned_away_from_the_phone_sounds_duller_and_quieter():
    import math, struct
    def level(hz, **kw):
        v = [int(6000 * math.sin(2 * math.pi * hz * i / 8000)) for i in range(8000)]
        out = struct.unpack("<8000h", Leveller(**kw)(struct.pack("<8000h", *v)))[4000:]
        return math.sqrt(sum(x * x for x in out) / len(out))
    assert level(300, away=True) < level(300)
    assert level(3000, away=True) / level(3000) < 0.6 * level(300, away=True) / level(300)


# Getting fed up

def test_he_gets_louder_then_fed_up_then_asks_which_bit():
    d = dave(FIRST)
    first = talk(d, "My tap is leaking.")
    fact = next(l for l in first if facts_in(l.text, JOB))
    one, two, three = lost(d, 3)
    assert [l.text for l in one] == [fact.text] and one[0].volume > 1 and one[0].emotion is None
    assert two[-1].text == fact.text and len(two) == 2 and two[-1].volume > one[0].volume
    assert all(l.emotion == "frustrated" for l in two)
    assert "Which bit" in words(three) and "day or the time" in words(three) and not facts_in(words(three), JOB)


@pytest.mark.parametrize("text, facts", [("The time.", {"time"}), ("Time, please.", {"time"}), ("The day", {"day"}), ("Both.", {"day", "time"}),
                                         ("All of it, sorry.", {"day", "time"}), ("The day and the time.", {"day", "time"})])
def test_answering_which_bit_gets_that_bit_plainly(text, facts):
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    lost(d, 3)
    lines = talk(d, text)
    assert facts_in(words(lines), JOB) == facts
    assert all(l.emotion is None for l in lines)


def test_only_the_next_answer_is_read_that_way():
    d = dave(FIRST, "Beauty, mate.")
    talk(d, "My tap is leaking.")
    lost(d, 3)
    talk(d, "Okay.")
    assert facts_in(words(talk(d, "Both.")), JOB) != {"day", "time"}


def test_with_one_fact_he_says_what_it_is_instead_of_asking_which():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    talk(d, "Okay.")
    third = lost(d, 3)[-1]
    assert "price" in third[0].text and facts_in(words(third), JOB) == {"price"}


def test_he_never_runs_out_and_never_stops_giving_it():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    later = lost(d, 8)[3:]
    assert all(facts_in(words(l), JOB) == {"day", "time"} or words(l).endswith("The day or the time?") for l in later)
    assert all(words(a) != words(b) for a, b in zip(later, later[1:]))


def test_an_exact_question_calms_him_down():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    lost(d, 2)
    assert all(l.emotion is None for l in talk(d, "Sorry, what time?"))
    assert [l.emotion for l in talk(d, "What?")] == [None]


def test_what_to_his_hello_is_never_met_with_a_question_about_facts():
    d = dave()
    for again in lost(d, 5):
        assert "Which bit" not in words(again) and "What's" in words(again)      # a short re-ask, not the hello again (v20 dry run)


def test_he_is_fed_up_with_the_line_and_never_with_their_english():
    from line import dave as module
    said = " ".join(module.FED_UP).lower()
    assert not any(w in said for w in ("english", "understand", "listen", "deaf", "stupid", "slow", "told you", "bloody"))


# Found in the first whole call with real voices

def test_a_sentence_heard_in_two_pieces_costs_him_patience_once():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    talk(d, "What?")
    talk(d, "Sorry.", cut="")                                   # they were still talking: none of this went out
    assert words(talk(d, "Sorry. I cannot hear you.")).startswith("Mate, I'm yelling")


@pytest.mark.parametrize("text, fact", [("The time.", "time"), ("The day", "day"), ("Sorry, the price?", "price"), ("And your number, please.", "address")])
def test_naming_just_the_fact_is_asking_for_it(text, fact):
    assert facts_in(words(talk(dave(FIRST), text)), JOB) == {fact}


def test_the_second_half_of_the_story_waits_until_they_have_heard_the_first():
    d = dave(FIRST, FIRST)
    talk(d, "My tap is leaking.", cut=FIRST)
    said = [l for text in ("My tap is leaking.", "Okay.", "Okay.", "Okay.") for l in talk(d, text)]
    assert [l.text for l in said if l.away][0] == d.story[0][0]
