"""Faults found by reading the twelfth 50-call run by hand (results/fact_check.json, scripted Dave, 11 Dec 2026).
The caller's sentences are the real ones, moved onto the test job (Thursday afternoon, 4:15, $180, 0491 570 156, clear under the sink)."""
import pytest

from line.job import facts_in
from line.maya import mark
from tests.test_dave import JOB, Script, dave, talk


def _say(d, text):
    return " ".join(l.text for l in talk(d, text))


@pytest.mark.xfail(strict=True, reason="run 12 calls 1, 3, 4, 5, 8, 12, 14, 15, 19, 26, 30: the job told in a turn code answers with a fact is never "
                                       "kept, so he asks 'What's the problem, mate?' after being told, or says 'I'll come have a look anyway'")
def test_the_job_told_with_a_question_is_remembered():
    d = dave()
    talk(d, "Hi Dave, my kitchen tap is leaking badly, can you come today?")
    assert d.problem


@pytest.mark.xfail(strict=True, reason="run 12 call 47 (and 36): 'the dog out front' gets only the sheet line, the wrong task is never put right")
def test_a_wrong_task_read_back_with_wrong_numbers_still_gets_the_task_put_right():
    d = dave()
    d.said = {"day", "time", "price", "address", "task"}
    talk(d, "So you'll come Wednesday at 3:30 for $120, right?")                # day, time and price put right once
    talk(d, "So you'll come Wednesday at 3:30 for $120, right?")                # now stuck: the sheet line
    reply = _say(d, "Okay, I'll clear everything out from the cupboard before you arrive on Wednesday at 3:30 for $120.")
    assert "task" in facts_in(reply, JOB)


@pytest.mark.xfail(strict=True, reason="run 12 calls 15, 24, 32, 43, 46, 47: a right read-back of his mobile gets the number read twice again, "
                                       "up to three times in a row (call 24), instead of 'Yeah, that's it.'")
@pytest.mark.parametrize("text", ["I've got your number as 0491 570 156, and I'll text you when I'm in.",
                                  "I'll text you when I'm home; your number is 0491 570 156."])
def test_a_right_read_back_of_the_mobile_is_a_yes(text):
    d = dave()
    d.said = {"day", "time", "price", "address"}
    assert "address" not in facts_in(_say(d, text), JOB)


@pytest.mark.xfail(strict=True, reason="run 12 calls 2, 15, 17, 19, 27, 28, 35: a right read-back gets the day and time read again, unasked. "
                                       "asked_for() reads 'text you when I'm in' as 'when?', and calls a 'good, but...' an ask")
@pytest.mark.parametrize("text", ["I'll text you on oh-four-nine-one, five-seven-oh, one-five-six when I'm coming.",
                                  "Dave said to text him when you are home at 0491 570 156.",
                                  "No worries, Dave, Thursday afternoon at quarter past four is good, but please don't make a hole in wrong wall."])
def test_a_right_read_back_is_not_answered_with_the_day_and_time_again(text):
    d = dave("Yeah mate, no worries.")
    d.said = {"day", "time", "price", "address"}
    d.problem = "tap leaking"
    assert not {"day", "time"} & facts_in(_say(d, text), JOB)


@pytest.mark.xfail(strict=True, reason="run 12 calls 8, 19, 30, 41: 'do I need to pay a deposit?' / 'be home?' gets the task (or day and time) "
                                       "and is never answered; call 30 said the task ten times")
@pytest.mark.parametrize("text", ["Do I need to pay a deposit before you come?", "Do I need to be home when you arrive?"])
def test_a_should_i_question_off_the_sheet_is_answered_not_met_with_the_task(text):
    d = dave("Nah mate, pay on the day.", "Yeah, someone needs to be home.")
    d.said = {"task"}
    d.problem = "tap leaking"
    assert "task" not in facts_in(_say(d, text), JOB)


@pytest.mark.xfail(strict=True, reason="run 12 call 16: the caller can't say what's wrong, so he asks 'what's gone wrong?' seven times and "
                                       "the mobile never comes out (25-turn limit)")
def test_a_caller_who_cant_say_whats_wrong_still_gets_every_fact():
    d = dave(*["No worries, what's gone wrong?"] * 20)
    talk(d, "I don't know what you want me to do next.")
    for _ in range(12):
        if d.over or not ({"day", "time", "price", "address"} - d.said):
            break
        talk(d, "I don't know what has gone wrong; you only said to clear everything out from under the sink.")
        talk(d, "Okay, I'll do that.")
    assert {"day", "time", "price", "address"} <= d.said


@pytest.mark.xfail(strict=True, reason="run 12 calls 10, 20, 23, 34, 38, 41, 42, 45: 'see you' before the facts are out makes him read every "
                                       "fact left in one breath and leave, with no 'That it, mate?' ('That it' was said in 0 of 50 calls)")
def test_see_you_early_does_not_dump_every_fact_at_once():
    d = dave()
    d.said = {"day", "time"}
    reply = _say(d, "Thanks, Dave, I'll see you Thursday at quarter past four.")
    assert len(facts_in(reply, JOB) - {"day", "time"}) <= 1 and not d.over


@pytest.mark.xfail(strict=True, reason="run 12 call 31: 'Dave first said 0491 570 156, but you told me the correct number is 0412 345 678.' "
                                       "is marked right")
def test_maya_does_not_mark_a_mobile_right_when_the_caller_settles_on_another():
    assert mark("address", "Dave first said 0491 570 156, but you told me the correct number is 0412 345 678.", JOB) != "right"


@pytest.mark.xfail(strict=True, reason="run 12 call 7, the one fault by the main count: 'Sorry, what move?' went to the model, which said "
                                       "'Yeah nah, just the stuff around the tap.' (a task that isn't the job's) and the check let it through")
def test_what_to_do_is_never_left_to_the_model():
    d = dave("Yeah nah, just the stuff around the tap.", "Yeah mate.")
    d.said, d.problem = {"day", "time", "price", "address"}, "kitchen tap"
    talk(d, "Okay, 0491 570 156.", cut="No worries. Oh, and one more thing! Before I get there, I need you to clear")
    talk(d, "Clear what?", cut="Before I")
    reply = _say(d, "Sorry, what clear?")
    assert "stuff around the tap" not in reply and "task" in facts_in(reply, JOB)
