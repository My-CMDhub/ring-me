"""The first real browser call (14 Dec, Heroku call 37). The caller lines are as Deepgram wrote them.

A burst pipe got "hang up and ring emergency services", Maya asked "what's your job" (heard as the plumbing problem), and she
reassured twice in one turn. The saved words had no timing for Dave's voice, so the call's response time couldn't be read back.
"""
import asyncio
import io
import re
from contextlib import redirect_stdout

import pytest

from line import dave as scripted, free_dave, free_maya
from line.free_maya import ASK, CALM_LEAD
from line.help import IN_DANGER, help_for
from line.job import FACTS, TASKS, Job, facts_in, not_small_talk, wrong_claims
from line.memory import Memory
from line.world import WORLD, true_to_world
from scripts import real_latency
from tests.test_dave import JOB as SINK_JOB, dave, talk
from tests.test_free_dave import free as free_dave_on
from tests.test_free_maya import JOB as MAINS_JOB, Down, free as free_maya_on, turn, words

BURST = "Okay. But I have a bigger burst in my house, and it's flooding out."
FLOOD = "Water's everywhere, it's flooding the kitchen."
TO_000 = "Hang up and ring emergency services, mate."
ADVICE = "Turn the water off at the mains straight away, mate, and keep clear of the power points."


# 1. A burst or a flood is Dave's job

@pytest.mark.parametrize("text", [BURST, FLOOD, "The pipe exploded under the house.", "The leak's getting worse."])
def test_a_burst_or_a_flood_is_not_trouble_for_the_help_line(text):
    assert help_for(text) is None


def test_a_smell_of_gas_still_gets_the_help_line():
    assert help_for("I can smell gas.").text == IN_DANGER


def test_the_model_is_told_that_a_burst_is_a_plumbers_job_and_the_world_says_what_he_says():
    for persona in (scripted.PERSONA, free_dave.PERSONA, free_maya.PERSONA):
        assert "If someone is in danger" not in persona and "burst" in persona.lower()
    assert "mains or the meter" in WORLD and "power points" in WORLD


@pytest.mark.parametrize("task", TASKS)
def test_the_worlds_advice_for_a_burst_is_never_a_fact_or_a_wrong_one(task):
    job = Job("Thursday", "afternoon", 4, 15, 180, "0491570156", task)
    for line in (ADVICE, "Shut the water off at the meter right now.", "Turn off the water at the mains, keep away from power points."):
        assert not not_small_talk(line, job) and not wrong_claims(true_to_world(line), job) and not facts_in(true_to_world(line), job)


def test_the_task_itself_is_still_the_task():
    job = Job("Thursday", "afternoon", 4, 15, 180, "0491570156", TASKS[1])
    assert facts_in("Turn the water off at the mains before I get there.", job) == {"task"}
    assert not_small_talk("Turn the water off at the mains before I get there.", job)


@pytest.mark.parametrize("line", ["Don't turn the water off at the mains.", "Never shut the water off.", "You needn't bother, do not turn off the water."])
def test_telling_them_not_to_turn_the_water_off_is_still_caught_on_the_mains_job(line):
    assert wrong_claims(true_to_world(line), Job("Thursday", "afternoon", 4, 15, 180, "0491570156", TASKS[1]))


def test_free_dave_answers_the_burst_of_call_37_as_a_plumber():
    d = free_dave_on(TO_000, ADVICE)                           # on a job whose task is the mains: the advice isn't it
    said = " ".join(l.text for l in talk(d, BURST))
    assert "emergency" not in said.lower() and "Turn the water off at the mains" in said
    assert "task" not in d.said and any(TO_000 == s for s, *_ in d.caught)


def test_free_dave_carries_on_to_the_booking_after_calling_a_flood_an_emergency():
    d = free_dave_on("Bugger, that's an emergency, mate. " + ADVICE)
    said = " ".join(l.text for l in talk(d, FLOOD))
    assert "Turn the water off" in said and not d.caught


def test_scripted_dave_answers_a_flood_and_still_gives_the_booking():
    d = dave("That's an emergency, mate, turn the water off at the mains straight away.")
    said = " ".join(l.text for l in talk(d, FLOOD))
    assert "turn the water off" in said and {"day", "time"} <= facts_in(said, SINK_JOB)


def test_scripted_dave_does_not_send_a_burst_to_emergency_services():
    d = dave(TO_000, "Bugger, turn the water off at the mains straight away.")
    said = " ".join(l.text for l in talk(d, BURST))
    assert "emergency" not in said.lower() and {"day", "time"} <= facts_in(said, SINK_JOB)


def test_a_real_danger_the_help_line_missed_still_gets_emergency_services_and_no_facts():
    d = dave(TO_000)
    said = " ".join(l.text for l in talk(d, "The pipe burst and it's pouring onto the power board, there's sparks."))
    assert "triple zero" in said or "emergency services" in said
    assert not facts_in(said, SINK_JOB)


def test_maya_saying_the_burst_advice_has_not_told_them_the_task():
    m = free_maya_on()
    assert not m._tells(ADVICE) and not m._wrong("Turn the water off at the mains straight away, love.", True)
    assert m._tells("He needs you to turn the water off at the mains before he gets there.") == {"task"}


# 2. Maya asks what Dave asked them to do, never "your job"

def test_her_own_questions_for_the_task_never_say_job():
    assert not any(re.search(r"\bjob\b", q, re.I) for q in ASK["task"])


def test_her_model_cannot_ask_what_their_job_is_for_the_task():
    m = free_maya_on()
    m.marks = {f: "right" for f in FACTS[:4]}
    assert m._wrong("All good. And what's your job before he comes?", True)
    assert not m._wrong("And what did Dave ask you to do before he comes?", True)


def test_her_card_says_to_ask_what_dave_asked_them_to_do():
    m = free_maya_on()
    m.marks = {f: "right" for f in FACTS[:4]}
    assert "what Dave asked them to do" in m._card([], []) and "'job'" in m._card([], [])


# 3. One reassurance a turn

def calm_count(lines):
    return sum(bool(CALM_LEAD.match(s) or free_maya.CALM.match(s.lower()))
               for s in re.findall(r"[^.!?]+[.!?]*", words(lines)) for s in [s.strip()])


def at_the_mobile(m):
    m.marks = {f: "right" for f in FACTS[:3]}
    return m


def test_code_alone_reassures_once_when_she_tells_a_missed_mobile():
    m = at_the_mobile(free_maya_on(model=Down()))
    turn(m, "Sorry, I didn't write it down.")
    lines = turn(m, "Sorry, I didn't write it down.")
    assert "oh-four-nine-one" in words(lines) and calm_count(lines) == 1, words(lines)


def test_the_models_that_s_all_right_with_the_mobile_is_her_one_reassurance():
    m = at_the_mobile(free_maya_on(
        "No stress at all. Did you catch any of his mobile?",
        "That's all right, his mobile's oh-four-nine-one, five-seven-oh, one-five-six. And what did Dave ask you to do?"))
    turn(m, "Sorry, I didn't write it down.")
    lines = turn(m, "Sorry, I didn't write it down.")
    assert "oh-four-nine-one" in words(lines) and calm_count(lines) == 1, words(lines)


def test_a_second_calm_lead_on_a_told_fact_is_taken_off_not_the_fact():
    m = at_the_mobile(free_maya_on(
        "No stress at all. Did you catch any of his mobile?",
        "No worries, love. That's all right, his mobile's oh-four-nine-one, five-seven-oh, one-five-six. And what did Dave ask you to do?"))
    turn(m, "Sorry, I didn't write it down.")
    lines = turn(m, "Sorry, I didn't write it down.")
    assert "His mobile's oh-four-nine-one" in words(lines) and calm_count(lines) == 1, words(lines)


# 4. Response time on real calls, from the saved words

def test_the_saved_words_keep_when_the_voice_started_and_the_script_reads_gaps_without_words(tmp_path):
    memory = Memory(tmp_path / "calls.db", "s")
    events = [[0.5, "voice starts", ""], [1.0, "said", "Dave here!"], [3.0, "caller", "my secret leak, ring 0400 000 001"],
              [3.8, "voice starts", ""], [4.0, "said", "Righto."], [6.0, "caller", "what?"], [7.2, "voice starts", ""],
              [9.0, "caller", "bye"]]
    memory.finish(memory.begin("+61400000001"), "done", {}, {}, events)
    memory.finish(memory.begin("+61400000002"), "done", {}, {}, [[1.0, "caller", "hi"], [1.4, "voice starts", ""]])
    assert ["3.8", "voice starts", ""] == [str(memory.words(1)[3][0]), *memory.words(1)[3][1:]]
    assert real_latency.gaps(memory.words(1)) == pytest.approx([0.8, 1.2])
    out = io.StringIO()
    with redirect_stdout(out):
        real_latency.main(str(tmp_path / "calls.db"))
    printed = out.getvalue()
    assert "call 1: 2 turns, median 1.00 s" in printed and "call 2: 1 turns, median 0.40 s" in printed
    assert "all: 3 turns in 2 calls, median 0.80 s" in printed
    assert "secret" not in printed and "0400" not in printed and "bye" not in printed
