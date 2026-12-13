"""Defects found by trying to break the call on 5 Dec 2026, at commit b44ab5f, and fixed the same night. "Was" is the cause.

Text and pretend-phone runs only: no real model, voice or caller. The model's lines here are ones it might write, not ones it wrote.
"""
import asyncio
from dataclasses import replace

import pytest

from line.call import Call, Line
from line.dave import Dave, asked_for
from line.job import FACTS, TASKS, wrong_claims
from line.maya import Maya, mark
from tests.test_call import HUMAN, Actor, Scene
from tests.test_dave import FIRST, JOB, Script, dave, talk
from tests.test_maya import RIGHT, maya, turn



# How you ask

# Was: "the" and "time" are both in VAGUE, so asking for the time gets the whole line shouted again
@pytest.mark.parametrize("text", ["Sorry, the time?", "What was the time?", "I didn't catch the time.", "Can you repeat the time?",
                                  "Could you say the time slowly please?"])
def test_asking_for_the_time_is_an_exact_question(text):
    assert asked_for(text, set(FACTS)) == ["time"]


# Was: short or second-language wordings of an exact question aren't in ASKS, so the model answers with the next fact
@pytest.mark.parametrize("text, fact", [
    ("Time?", "time"), ("What is the day?", "day"), ("I didn't catch the day.", "day"), ("Can you repeat the day please?", "day"),
    ("How many dollars?", "price"), ("What do you charge?", "price"), ("What was the number?", "address"), ("Number what?", "address"),
    ("What I need to do?", "task"), ("Do I need to prepare something?", "task"), ("From under what?", "task")])
def test_natural_exact_questions(text, fact):
    assert asked_for(text, set(FACTS)) == [fact]


NOT_FOLLOWING = ["You are speaking too fast.", "I'm not understanding.", "Sorry, I cannot hear you.", "It's too noisy, I can't hear you.",
                 "Once more please.", "I didn't get you.", "I cannot understand."]


# Was: one word outside VAGUE and it isn't a vague question any more
@pytest.mark.parametrize("text", NOT_FOLLOWING)
def test_natural_ways_of_not_following_are_vague(text):
    assert asked_for(text, set(FACTS)) == "vague"


# Was: once all five are said, anything without a question mark that asked_for doesn't know makes him hang up
@pytest.mark.parametrize("text", NOT_FOLLOWING + ["I didn't catch the day.", "One moment, I need a pen."])
def test_he_does_not_leave_a_caller_who_says_they_are_lost(text):
    d = dave("Yeah, all good mate.")
    d.said = set(FACTS)
    talk(d, text)
    assert not d.over


# Was: ASKS matches a bare noun or `time is`, so agreeing with a fact is treated as asking for it
@pytest.mark.parametrize("text", ["That time is good for me.", "The price is fine.", "The number is correct.", "The whole day is free."])
def test_agreeing_is_not_asking(text):
    assert asked_for(text, set(FACTS)) is None


# How he ends

# Was: the 130 seconds are only checked when the question is neither vague nor exact, so Maya never gets her turn
@pytest.mark.parametrize("text", ["What?", "What time?"])
def test_a_caller_who_keeps_asking_still_gets_to_maya(text):
    now = [0]
    d = dave(FIRST, clock=lambda: now[0])
    talk(d, "My tap is leaking.")
    now[0] = 200
    for _ in range(5):
        talk(d, text)
    assert d.over


# Facts he's credited with, and wrong ones that get past the check

# Was: says_task matches key words anywhere in the line, so small talk marks the task as said and he never says it
@pytest.mark.parametrize("task, line", [
    (0, "No worries, kitchen sink. I'll move a few things and get to you Thursday arvo, quarter past four."),
    (1, "Water everywhere, hey? I'll knock off early for ya."),
    (2, "Shane, get that dog out of here!"),
    (3, "Shane, open the gate!")])
def test_small_talk_does_not_count_as_telling_them_the_task(task, line):
    d = Dave(replace(JOB, task=TASKS[task]), Script(line), 2)
    d.heard(d.opening()[0].text, False)
    talk(d, "My tap is leaking.")
    assert "task" not in d.said


# Was: a number is allowed if it's any of the job's numbers, whatever the line uses it for
def test_the_price_said_as_a_time_is_caught():
    assert wrong_claims("I'll be there Thursday arvo, one thirty.", replace(JOB, price=130))


# Was: no pattern for these
@pytest.mark.parametrize("line", [
    "I'll be there this arvo, quarter past four.", "I'll be there in an hour.", "I'll be straight over.", "Nah, can't do Thursday, mate.",
    "It's one eighty plus parts.", "It's a hundred and eighty an hour.", "I'll do ya a discount.", "A couple hundred bucks.",
    "Yeah, text me on oh four one two.", "Make sure someone's home, yeah?", "Just leave the key under the mat."])
def test_wrong_lines_with_no_wrong_number_are_caught(line):
    assert wrong_claims(line, JOB)


# Maya's marks

# Was: DONT_KNOW wins over an answer given in the same breath, which lowers the one number we report
@pytest.mark.parametrize("fact, text", [
    ("day", "I think Thursday, but I'm not sure."), ("day", "I'm not sure, Thursday?"), ("time", "Four fifteen, I'm not sure."),
    ("day", "Thursday, sorry, I forgot the time."), ("day", "He didn't say Friday, he said Thursday.")])
def test_a_right_answer_said_without_confidence_is_right(fact, text):
    assert mark(fact, text, JOB) == "right"


# Was: only `quarter past`, `half past` and `quarter to` are read as times
@pytest.mark.parametrize("text, hour, minute", [
    ("Fifteen past four.", 4, 15), ("Quarter after four.", 4, 15), ("Four and fifteen.", 4, 15), ("Four. Four fifteen.", 4, 15),
    ("Oh four fifteen.", 4, 15), ("Fifteen to four.", 3, 45), ("Quarter before four.", 3, 45), ("Thirty past two.", 2, 30)])
def test_other_ways_to_say_the_right_time(text, hour, minute):
    assert mark("time", text, replace(JOB, hour=hour, minute=minute)) == "right"


# Was: the opposite of the task has the same key words
@pytest.mark.parametrize("task, text", [(3, "Lock the gate."), (4, "Park the car on the driveway."), (0, "Everything is fine with the sink."),
                                        (1, "Don't shut the water off."), (0, "Don't clear under the sink.")])
def test_the_opposite_of_the_task_is_not_right(task, text):
    assert mark("task", text, replace(JOB, task=TASKS[task])) != "right"


# Was: the key words miss these
@pytest.mark.parametrize("task, text", [
    (1, "Water should be closed at the main before he comes."), (4, "Keep the driveway free."), (4, "Don't park on the driveway."),
    (4, "Take the car away."), (2, "Lock the dog behind the house.")])
def test_other_ways_to_say_the_right_task(task, text):
    assert mark("task", text, replace(JOB, task=TASKS[task])) == "right"


# Was: for the task, any three words that aren't the answer are a wrong answer, so she gives it away and says bye
@pytest.mark.parametrize("text", ["Let me think.", "What do you mean?", "Can you say the question again?"])
def test_thinking_aloud_is_not_a_wrong_task(text):
    m = maya()
    for answer in RIGHT[:4]:
        turn(m, answer)
    turn(m, text)
    assert "task" not in m.marks


# Was: DONT_KNOW only has the short forms: don't, didn't, couldn't
@pytest.mark.parametrize("text", ["I do not know.", "I do not remember.", "I did not hear it.", "I have no clue."])
def test_not_knowing_in_full_words(text):
    assert mark("day", text, JOB) == "missed"


# Was: once she has said one word, the first half of an answer is final and the second half answers the next question
def test_an_answer_with_a_pause_in_it_is_one_answer():
    m = maya()
    for answer in RIGHT[:3]:
        turn(m, answer)
    turn(m, "It's oh four nine one.", cut="Nearly.")            # before she has given anything away
    turn(m, "Five seven oh, one five six.")
    assert m.marks["address"] == "right"


# Was: an answer to one question is marked against every later one, even when it was wrong for the one she asked
def test_a_wrong_time_is_not_a_right_price():
    m = maya(replace(JOB, price=240, hour=2, minute=30))
    turn(m, "Thursday.")
    turn(m, "Two forty.")
    assert "price" not in m.marks


# The call loop, through the pretend phone

# Was: the caller's goodbye to Dave lands on Maya's first words, stops her, and she never says who she is
def test_saying_bye_to_dave_does_not_stop_maya_introducing_herself(tmp_path):
    d = Dave(JOB, Script(), 2)
    d.said = set(FACTS)
    m = Maya(JOB)

    async def scene(s):
        def said():
            return [words for _, kind, words in s.call.events if kind == "said"]
        await s.until(lambda: hasattr(s, "call") and len(said()) == 1)
        await s.dg.turn("Okay, thank you.")
        await s.until(lambda: len(said()) == 2)
        await asyncio.sleep(0.3)
        await s.dg.turn("Okay, bye bye!")
        await s.until(lambda: len(said()) == 3)
    s = Scene(tmp_path, [d, m]).play(scene)
    assert any("Maya from the office. I'm" in words for _, _, words in s.call.events)


# Was: mm-hm is only ignored while sound is queued; between two sentences it cancels the rest of the reply
def test_mm_hm_between_two_sentences_does_not_end_his_reply(tmp_path):
    class Slow(Actor):
        async def answer(self, text):
            async for line in super().answer(text):
                yield line
                await asyncio.sleep(0.8)                        # the model is still writing the next one
    actor = Slow(["yeah no worries", "thursday arvo"], "bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("my tap leaks")
        await s.until(s.voice_now)
        await s.until(lambda: not s.voice_now())
        await s.dg.turn("Mm-hmm.")
        await s.until(lambda: len(actor.history) > 1)
    Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1] == ("yeah no worries thursday arvo", False)


# Was: two updates that arrive together each ask for a cut-in, so he uses both back to back
def test_he_cuts_in_once_at_a_time(tmp_path):
    actor, used = Actor("righto", "bye"), []

    def cut_in(seconds):
        if seconds > 0.2 and len(used) < 2:
            used.append(1)
            return Line(f"cut {len(used)}", keep_going=True)
    actor.cut_in = cut_in

    async def scene(s):
        await s.said("hello there")
        await s.dg.tell("StartOfTurn", "well")
        await asyncio.sleep(0.4)
        await s.dg.tell("Update", "well the tap")
        await s.dg.tell("Update", "well the tap is")
        await s.said("cut 1")
        await asyncio.sleep(0.5)
    Scene(tmp_path, [actor]).play(scene)
    assert len(used) == 1


# Was: test_he_cuts_in_once_at_a_time failed about 1 run in 15. When the caller's next words came before his cut-in had begun,
# nothing was playing yet, so it counted as a line that can be stopped: the caller's words cancelled it and he never cut in.
def test_his_cut_in_is_not_cancelled_by_words_that_come_before_it_has_begun(tmp_path, monkeypatch):
    actor, used = Actor("righto", "bye"), []

    def cut_in(seconds):
        if seconds > 0.2 and not used:
            used.append(1)
            return Line("cut 1", keep_going=True)
    actor.cut_in = cut_in
    say_lines = Call._say_lines

    async def slow_to_begin(self, lines):
        await asyncio.sleep(0.3 if lines and lines[0].text == "cut 1" else 0)
        return await say_lines(self, lines)
    monkeypatch.setattr(Call, "_say_lines", slow_to_begin)

    async def scene(s):
        await s.said("hello there")
        await s.dg.tell("StartOfTurn", "well")
        await asyncio.sleep(0.4)
        await s.dg.tell("Update", "well the tap")
        await asyncio.sleep(0.1)
        await s.dg.tell("Update", "well the tap is leaking")
        await s.said("cut 1")
    Scene(tmp_path, [actor]).play(scene)
    assert ("cut 1", False) in actor.history


# Was: the hold is timed by counting the caller's slices, so if those stop he is silent until the call limit
def test_he_carries_on_if_the_callers_sound_stops_while_he_is_holding(tmp_path):
    actor = Actor(" ".join(f"w{i}" for i in range(20)), "bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("go on")
        await s.until(s.voice_now)
        s.phone.say(HUMAN)
        await s.until(lambda: any(kind == "holds" for _, kind, _ in s.call.events))
        s.phone._tasks[0].cancel()                              # the network stops delivering the caller, and the line stays open
        await asyncio.sleep(4)
    s = Scene(tmp_path, [actor]).play(scene)
    assert any(kind == "carries on" for _, kind, _ in s.call.events)
