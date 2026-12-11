"""Faults found by reading the first 50-call run of free Dave by hand (results/fact_check_free.json, 11 Dec). Each is the smallest repeat,
moved onto the test job (Wednesday morning, quarter past seven, $260, the mains). All strict xfail: each passes once its fault is fixed."""
import dataclasses

import pytest

from line.free_dave import FreeDave
from line.job import TASKS, facts_in, make_job, wrong_claims
from line.maya import mark
from tests.test_dave import Script, talk
from tests.test_first_real_call import JOB

AI_LINE = "I'm an AI character"
LEAK = "My kitchen tap is leaking."


def free(*replies, said=(), problem=None):
    d = FreeDave(JOB, Script(*replies), 2)
    d.heard(d.opening()[0].text, False)
    d.said, d.problem = set(said), problem
    return d


def say(d, text):
    return " ".join(line.text for line in talk(d, text))


# Counted (main count)

@pytest.mark.xfail(strict=True, reason="call 13: code answers a renovation's cost with this job's price (run 4 counted the same)")
def test_the_cost_of_another_job_does_not_get_this_jobs_price():
    d = free("Reno's not my thing, mate.", said={"day", "time", "price", "address"}, problem=LEAK)
    assert "price" not in facts_in(say(d, "Okay Dave, I'll text you, but do you think my bathroom renovation will cost much?"), JOB)


@pytest.mark.xfail(strict=True, reason="call 37: the model's 'Yeah nah' to a right read-back is spoken; nothing checks a no to a right fact")
def test_a_right_read_back_does_not_get_yeah_nah():
    d = free("Yeah nah, mate, what's wrong with the plumbing?", said={"day", "time", "price"})
    assert not say(d, "Okay, Wednesday at 7:15 am for $260 all up, and I will check with Maya.").lower().startswith("yeah nah")


# Counted only by the stricter reading

@pytest.mark.xfail(strict=True, reason="calls 25 and 36: a second wrong check gets 'That's what I've got on the sheet', which "
                                       "sounds like a yes, and the wrong time is never put right")
def test_a_wrong_time_checked_again_is_put_right_not_waved_through():
    d = free("a", "b", said={"day", "time", "price"}, problem=LEAK)
    say(d, "Thanks, Dave, so you'll come Thursday morning at quarter past eight.")
    assert "time" in facts_in(say(d, "Right, Wednesday at eight fifteen then, and how much will it cost?"), JOB)


# Not counted, but a listener hears them

@pytest.mark.xfail(strict=True, reason="15 calls: the job told in a turn code answers is never stored, so he asks 'What's gone wrong?' "
                                       "after being told (26 times; call 19 six times)")
def test_the_job_told_with_a_question_is_heard():
    d = free("Righto.")
    say(d, "Hi Dave, my kitchen tap is leaking, what time can you come?")
    assert d.problem


@pytest.mark.xfail(strict=True, reason="calls 11, 42 and most others: facts_in matches the task case-sensitively, so the model's "
                                       "'Leave the side gate unlocked.' isn't counted and code says the task again")
@pytest.mark.parametrize("task, line", [(TASKS[3], "Leave the side gate unlocked."),
                                        (TASKS[1], "Turn the water off at the mains before I get there.")])
def test_a_task_said_at_the_start_of_a_sentence_counts(task, line):
    assert "task" in facts_in(line, dataclasses.replace(JOB, task=task))


@pytest.mark.xfail(strict=True, reason="calls 21, 43, 46: 'sink' and 'plumbing' are read as another job, so the sink task "
                                       "(or any fact next to 'plumbing') can't be said on a tap job")
@pytest.mark.parametrize("line, said", [("You need to clear everything out from under the sink.", {"day", "time", "price", "address"}),
                                        ("I've been plumbing a fair while; it'll be two hundred and sixty dollars, all up.", {"day", "time"})])
def test_the_sink_task_and_the_word_plumbing_are_not_another_job(line, said):
    d = FreeDave(dataclasses.replace(JOB, task=TASKS[0]), Script(), 2)
    d.problem, d.said = "The tap is leaking badly.", said
    assert d._wrong_for_small_talk(line) == []


@pytest.mark.xfail(strict=True, reason="call 12: 'half past two; a hundred and fifty' is read as $35030, so a right line was dropped")
def test_a_semicolon_between_time_and_price_is_not_one_number():
    assert wrong_claims("Monday afternoon, half past two; a hundred and fifty dollars, all up.", make_job(14_012)) == []


@pytest.mark.xfail(strict=True, reason="19 replies say 'Your mobile, for them to text': the card's words are spoken as they are")
def test_the_card_gives_the_mobile_in_words_dave_can_say_to_the_caller():
    d = free(said={"day", "time", "price"}, problem=LEAK)
    assert "for them" not in d._card_text()


@pytest.mark.xfail(strict=True, reason="calls 27 and 49: the AI line again after 'I understand you are AI character'")
def test_the_ai_line_is_not_said_again_once_they_have_accepted_it():
    d = free("Yeah righto.", "x")
    say(d, "Are you real person or AI?")
    assert AI_LINE not in say(d, "Okay Dave, I understand you are AI character, but what is the price for fixing leaking tap?")


@pytest.mark.xfail(strict=True, reason="call 36: Maya marks the water off 'at the tap under the sink' right for the mains")
def test_maya_does_not_take_the_wrong_tap_for_the_mains():
    assert mark("task", "He said I need to turn off the water at the tap under the sink.", JOB) != "right"
