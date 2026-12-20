"""Faults found by reading the first 50-call run of free Dave by hand (results/fact_check_free.json, 11 Dec). Each is the smallest repeat,
moved onto the test job (Wednesday morning, quarter past seven, $260, the mains). They were strict xfails; all fixed in code, not run again."""
import dataclasses

import pytest

from line.dave import THATS_IT
from line.free_dave import FreeDave
from line.job import FACTS, TASKS, facts_in, make_job, not_small_talk, wrong_claims
from line.maya import mark
from line.slots import to_slots
from tests.test_dave import Script, Slots, talk
from tests.test_first_real_call import JOB

AI_LINE = "I'm an AI character"
LEAK = "My kitchen tap is leaking."


def free(*replies, said=(), problem=None):
    d = FreeDave(JOB, Slots(JOB, *replies), 2)
    d.heard(d.opening()[0].text, False)
    d.said, d.problem = set(said), problem
    return d


def say(d, text):
    return " ".join(line.text for line in talk(d, text))


# Counted (main count)

def test_the_cost_of_another_job_does_not_get_this_jobs_price():
    d = free("Reno's not my thing, mate.", said={"day", "time", "price", "address"}, problem=LEAK)
    assert "price" not in facts_in(say(d, "Okay Dave, I'll text you, but do you think my bathroom renovation will cost much?"), JOB)


def test_a_right_read_back_does_not_get_yeah_nah():
    d = free("Yeah nah, mate, what's wrong with the plumbing?", said={"day", "time", "price"})
    assert not say(d, "Okay, Wednesday at 7:15 am for $260 all up, and I will check with Maya.").lower().startswith("yeah nah")


# Counted only by the stricter reading

def test_a_wrong_time_checked_again_is_put_right_not_waved_through():
    d = free("Nah, {DAY}, {TIME}.", "Nah, {TIME}, mate. And it's {PRICE}.", said={"day", "time", "price"}, problem=LEAK)
    say(d, "Thanks, Dave, so you'll come Thursday morning at quarter past eight.")
    assert "time" in facts_in(say(d, "Right, Wednesday at eight fifteen then, and how much will it cost?"), JOB)
    assert "time WRONG" in d.model.asked[-1][-2]["content"] and "day RIGHT" in d.model.asked[-1][-2]["content"]


# Not counted, but a listener hears them

def test_the_job_told_with_a_question_is_heard():
    d = free("Righto.")
    say(d, "Hi Dave, my kitchen tap is leaking, what time can you come?")
    assert d.problem


@pytest.mark.parametrize("task, line", [(TASKS[3], "Leave the side gate unlocked."),
                                        (TASKS[1], "Turn the water off at the mains before I get there.")])
def test_a_task_said_at_the_start_of_a_sentence_counts(task, line):
    assert "task" in facts_in(line, dataclasses.replace(JOB, task=task))


@pytest.mark.parametrize("line, said", [("You need to clear everything out from under the sink.", {"day", "time", "price", "address"}),
                                        ("I've been plumbing a fair while; it'll be two hundred and sixty dollars, all up.", {"day", "time"})])
def test_the_sink_task_and_the_word_plumbing_are_not_another_job(line, said):
    d = FreeDave(dataclasses.replace(JOB, task=TASKS[0]), Slots(dataclasses.replace(JOB, task=TASKS[0])), 2)
    d.problem, d.said = "The tap is leaking badly.", said
    assert d._slot_wrong(to_slots(line, d.job)) == []


def test_a_semicolon_between_time_and_price_is_not_one_number():
    assert wrong_claims("Monday afternoon, half past two; a hundred and fifty dollars, all up.", make_job(14_012)) == []


def test_the_card_gives_the_mobile_in_words_dave_can_say_to_the_caller():
    d = free(said={"day", "time", "price"}, problem=LEAK)
    assert "for them" not in d._card("Okay.", False, ["address", "task"], set(), set())


def test_the_ai_line_is_not_said_again_once_they_have_accepted_it():
    d = free("Yeah righto.", "x")
    say(d, "Are you real person or AI?")
    assert AI_LINE not in say(d, "Okay Dave, I understand you are AI character, but what is the price for fixing leaking tap?")


def test_maya_does_not_take_the_wrong_tap_for_the_mains():
    assert mark("task", "He said I need to turn off the water at the tap under the sink.", JOB) != "right"


# Fixed with them (11 Dec): the same causes, from the other side

def test_the_sheet_line_names_the_value_and_never_comes_twice_in_a_row():
    d = free(said=set(FACTS), problem=LEAK)
    wrong = "So that's Thursday at quarter past eight, right?"
    say(d, wrong)                                                       # put right once
    second, third = say(d, wrong), say(d, wrong)
    assert second.startswith("I've got Wednesday morning, quarter past seven, on the sheet, mate.")
    assert "on the sheet" not in third


def test_the_kitchen_tap_still_gets_the_price():
    d = free("Your job'll be two hundred and sixty dollars, all up.", said={"day", "time"}, problem="The tap is leaking.")
    assert "price" in facts_in(say(d, "How much will the kitchen tap cost?"), JOB)


def test_a_new_straight_question_still_gets_the_ai_line():
    d = free("Yeah righto.", "x", "y")
    say(d, "Are you real person or AI?")
    assert AI_LINE in say(d, "Wait, are you a robot?")


@pytest.mark.parametrize("line", ["Your mobile, for them to text: oh-four-nine-one.", "That's not on my card, mate.",
                                  "Yeah, mate, parts and labour are both included.", "Yeah mate, we do bathroom renovations.",
                                  "Yeah mate, no worries, I'll bring one."])
def test_card_words_and_made_up_promises_are_never_spoken(line):
    d = free(said={"day", "time", "price"}, problem=LEAK)
    assert d._slot_wrong(line)
    assert "card" in line or not_small_talk(line, JOB)                 # scripted Dave has no card


def test_a_right_read_back_gets_codes_short_yes_without_the_values_again():         # call 67: the values again read as a formula
    d = free("Yep, oh-four-nine-one, five-seven-oh, three-one-three, spot on.", "Yep, you got it.", said={"day", "time", "price", "address"},
             problem=LEAK)                                      # the mobile is the one never said back (the day may be, round 2)
    reply = say(d, "Okay, 0491 570 313.")
    assert reply in THATS_IT and "short yes, without the value again" in d.model.asked[0][-2]["content"]     # code's one yes (round 7)
