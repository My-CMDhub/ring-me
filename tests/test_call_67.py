"""Real call 67 (Heroku v19, Dhruv's second call, so a caller back again). Caller lines as Deepgram wrote them; the job was Monday 7:45 am,
$180, "clear everything out from under the sink". Dhruv: "overly strict, like counting how many words remain in a dish or treating
words as money". Code still owns every fact and mark; these are about the fixed lines around them.

1. A right read-back of his mobile got the number again, twice in one line, then again to "I got it, you don't need to repeat".
2. "Quarter two eight means?" and "in digits" got the same formula back, not what it means.
3. The task never had a turn of its own: it came glued to his goodbye.
4. "Wait. Wait." at his goodbye didn't hold him.
5. The opening told him off for last time.
6. Maya said "Lovely." to a complaint, and her goodbye (what they caught, one tip) was cut after "Lovely." and never said.
"""
import pytest

from line.call import Played
from line.dave import BE_QUICK, GOODBYES, THATS_IT, TIME_ON_THE_PHONE, Dave
from line.free_dave import FreeDave
from line.free_maya import PERSONA as MAYA_PERSONA, FreeMaya
from line.free_dave import PERSONA as FREE_PERSONA
from line.dave import PERSONA as DAVE_PERSONA
from line.job import TASKS, Job, facts_in, says_task, spoken
from tests.test_dave import Script, Slots
from tests.test_free_maya import Down, free, turn, words
from tests.test_playback import answer

JOB = Job("Monday", "morning", 7, 45, 180, "0491570156", TASKS[0])
NUMBER = spoken(JOB.mobile)
LEAK = "Uh, this time, I have one water pipe leakage, which is the main water pipe."
CHAT = ["Yeah, no worries, mate."] * 12


def dave(cls=Dave, said=("day", "time", "price"), clock=None, **kw):
    d = cls(JOB, Script(*CHAT), 2, **({"clock": clock} if clock else {}), **kw)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = LEAK, set(said)
    return d


def text(lines):
    return " ".join(l.text for l in lines)


# 1. A right read-back gets a short yes, never the number again

@pytest.mark.parametrize("cls", [Dave, FreeDave])
def test_a_right_read_back_of_his_mobile_gets_a_short_yes_not_the_number(cls):
    d = dave(cls, said=("day", "time", "price", "address"))
    said = text(answer(d, "Yeah. Perfect. So it's 0491 570 156"))
    assert len(said.split(".")[0].split()) <= 4                 # "Yeah, spot on." / "No worries.", then on to what's next
    assert "address" not in facts_in(said, JOB) and "oh-four" not in said.lower()


@pytest.mark.parametrize("cls", [Dave, FreeDave])
@pytest.mark.parametrize("turn_", ["Yeah. I got it, mate. You don't need to repeat four to five times your number.",
                                   "you can see just... yep. That's perfect when I repeat the number. Correct. What else you need from me?"])
def test_i_got_it_with_the_number_named_doesnt_get_the_number_again(cls, turn_):
    d = dave(cls, said=("day", "time", "price", "address"))
    answer(d, "Yeah. Perfect. So it's 0491 570 156")
    if cls is FreeDave:                                         # the model's turn now; it may only name the number by slot
        d.model.replies.insert(0, "Yep. Last thing, I need you to {TASK}.")
    said = text(answer(d, turn_))
    assert "address" not in facts_in(said, JOB) and "oh-four" not in said.lower()
    if "What else" in turn_:
        assert says_task(said, JOB.task)                          # what else he needs is the task


def test_a_free_dave_sentence_saying_a_read_back_fact_again_is_caught():
    d = dave(FreeDave, said=("day", "time", "price", "address"))
    answer(d, "Yeah. Perfect. So it's 0491 570 156")
    assert d._slot_wrong("Yeah, text me on {MOBILE}.")


def test_a_number_asked_for_again_after_a_read_back_is_still_given():
    d = dave(Dave, said=("day", "time", "price", "address"))
    answer(d, "So it's 0491 570 156")
    assert "address" in facts_in(text(answer(d, "Sorry, what's your number again?")), JOB)


# 2. What it means, not the same formula

@pytest.mark.parametrize("cls", [Dave, FreeDave])
def test_quarter_to_eight_means_gets_seven_forty_five(cls):
    d = dave(cls, said=("day", "time"))
    if cls is FreeDave:                                         # the model's words, the clock slot's numbers
        d.model.replies[:0] = ["{TIME} means {CLOCK}, mate.", "In digits, {CLOCK}, in the morning.", "Yeah, {CLOCK}. Same as {TIME}."]
    first = text(answer(d, "Quarter two eight means?"))
    assert "seven forty-five" in first.lower() and facts_in(first, JOB) == {"time"}
    second = text(answer(d, "Can you tell it in digits"))
    assert "seven forty-five" in second.lower() and second != first
    third = text(answer(d, "Sorry. I mean, can you tell the time in digits?"))
    assert "seven forty-five" in third.lower() and third not in (first, second)


def test_a_right_check_of_what_it_means_gets_a_yes():
    d = dave(Dave, said=("day", "time"))
    assert answer(d, "So quarter to eight means seven forty-five?")[0].text in THATS_IT


def test_one_eighty_means_gets_the_price_in_full():
    d = dave(Dave)
    said = text(answer(d, "One eighty means?"))
    assert "a hundred and eighty dollars" in said.lower() and facts_in(said, JOB) == {"price"}


def test_i_mean_alone_is_not_a_meaning_question():
    d = dave(Dave)
    assert "seven forty-five" not in text(answer(d, "I mean the main pipe, mate.")).lower()


# 3. No formula twice; the task gets its own turn

def test_the_same_fact_asked_three_times_never_gets_the_same_words():
    d = dave(Dave, said=("day", "time", "price", "address", "task"))
    said = [text(answer(d, "How much?")) for _ in range(3)]
    assert len(set(said)) == 3, said


def test_the_task_comes_before_any_goodbye_when_they_keep_asking():
    d = dave(Dave, said=("day", "time", "price", "address"))
    said = [text(answer(d, q)) for q in ("And how much it will cost?", "How much?", "How much?")]
    assert any(says_task(s, JOB.task) for s in said), said
    assert not any(g in s for s in said for g in GOODBYES)


# 4. "Wait" at his goodbye holds him

def test_wait_after_his_time_is_up_holds_him():
    now = [0.0]
    d = dave(Dave, said=("day", "time", "price", "address", "task"), clock=lambda: now[0])
    now[0] = TIME_ON_THE_PHONE + 5
    lines = answer(d, "Okay. Okay. Wait. Wait.")
    assert text(lines) in BE_QUICK and not d.over


def test_his_time_up_goodbye_can_be_cut_and_he_answers_first():
    now = [0.0]
    d = dave(Dave, said=("day", "time", "price", "address", "task"), clock=lambda: now[0])
    now[0] = TIME_ON_THE_PHONE + 5
    lines = answer(d, "Okay, thanks.")
    assert lines[-1].text in GOODBYES and not lines[-1].keep_going
    answer(d, "Okay, thanks.", cut=2)
    assert not d.over
    said = text(answer(d, "Wait, how much?"))
    assert "price" in facts_in(said, JOB)


def test_long_past_his_time_he_goes_whatever_they_say():
    now = [0.0]
    d = dave(Dave, said=("day", "time", "price", "address", "task"), clock=lambda: now[0])
    now[0] = TIME_ON_THE_PHONE + 60
    lines = answer(d, "Wait. Wait.")
    assert lines[-1].text in GOODBYES and lines[-1].keep_going and d.over


# 5. A warm hello back

def test_a_caller_back_again_is_welcomed_not_told_off():
    before = {"day": "right", "time": "right", "price": "right", "address": "wrong", "task": "wrong"}
    for n in range(3):
        d = Dave(JOB, Script(), 2, before=before, past=[{}] * (n + 1))
        hello = d.opening()[0].text
        assert "last time" in hello.lower() and "my mobile" in hello
        assert not any(w in hello for w in ("Ears on", "Listen", "wrong", "Maya says"))


# 6. Maya: a complaint is heard, and her goodbye always says what they caught

SINK = "Just want to all clear up under the sink."
COMPLAINT = "But he got it wrong. I didn't say it about the same problem. I just said my main, uh, pipeline is, uh, leaking."


def at_the_task(model, clock=None):
    m = free(model=model, job=JOB, clock=clock)
    m.marks = {"day": "right", "time": "wrong", "price": "right", "address": "right"}
    m.answers = dict.fromkeys(m.marks, "")
    return m


@pytest.mark.parametrize("model", [Down, lambda: Script("Lovely, got that.")])
def test_a_complaint_gets_an_acknowledgement_not_lovely(model):
    m = at_the_task(model())
    said = words(turn(m, f"{SINK} {COMPLAINT}"))
    assert m.marks["task"] == "right"
    assert "Dave" in said and not said.startswith(("Lovely", "Perfect", "Beautiful", "Great"))
    assert "You got" in said                                    # and her goodbye still comes


def test_a_complaint_after_the_sheet_is_passed_on():
    m = at_the_task(Down())
    turn(m, SINK)
    said = words(turn(m, COMPLAINT))
    assert said.lower().startswith(("oh, sorry", "ah, sorry", "sorry")) and "Dave" in said and "check" not in said


def test_her_goodbye_cut_after_lovely_is_said_on_her_next_turn():
    now = [0.0]
    m = at_the_task(Down(), clock=lambda: now[0])
    m.ends_at = 300
    now[0] = 248                                               # under a minute left, as at 248 s in call 67
    lines = turn(m, SINK, cut="Lovely.")
    assert "You got" in words(lines) and not m._ended
    said = words(turn(m, "which is actually going from the roof to top of the floor."))
    assert "You got" in said and "Next time" in said


def test_her_goodbye_heard_in_full_is_not_said_again():
    m = at_the_task(Down())
    lines = turn(m, SINK)
    assert "You got" in words(lines) and m._ended


def test_maya_says_what_quarter_to_eight_means():
    m = at_the_task(Down())
    m._told.add("time")
    said = words(turn(m, "Quarter to eight means fourteen digits?"))
    assert "seven forty-five" in said.lower() and "task" not in m.marks and said.endswith("?")


# 7. The prompts give character, not word counts

def test_the_prompts_carry_no_word_counts():
    for persona in (DAVE_PERSONA, FREE_PERSONA, MAYA_PERSONA):
        assert not any(w in persona for w in ("3 to 10 words", "six words or fewer", "under 30 words", "at most one more sentence",
                                               "one to three short sentences"))
    assert "means" in FREE_PERSONA and "means" in MAYA_PERSONA


# Leftovers from the real-model run of call 67's lines

@pytest.mark.parametrize("extra", ["Yeah, that's the number, mate.", "Spot on.", "Yep, you got it.", "That's it, mate."])
def test_a_right_read_back_gets_one_yes_codes_and_the_models_goes(extra):     # round 7: one yes, never two
    d = FreeDave(JOB, Slots(JOB, f"{extra} Flat out here, mate."), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = LEAK, {"day", "time", "price", "address"}
    lines = [l.text for l in answer(d, "So it's 0491 570 156")]
    assert lines[0] in THATS_IT and lines[1:] == ["Flat out here, mate."]
    assert "short yes, without the value again" in d.model.asked[0][-2]["content"]


def at_the_mobile(*replies, model=None):
    m = free(*replies, model=model, job=JOB)
    m.marks = {"day": "right", "time": "right", "price": "right"}
    m.answers = dict.fromkeys(m.marks, "")
    return m


def test_maya_doesnt_say_a_right_mobile_back():
    m = at_the_mobile(f"Lovely, that's Dave's mobile: {NUMBER}. And what does he need from you?", "Lovely. And what does he need from you?")
    said = words(turn(m, "0491 570 156"))
    assert m.marks["address"] == "right" and "oh-four" not in said.lower() and said.endswith("?")


def test_maya_without_a_model_doesnt_say_a_right_mobile_back():
    m = at_the_mobile(model=Down())
    said = words(turn(m, "0491 570 156"))
    assert m.marks["address"] == "right" and "oh-four" not in said.lower()


def test_maya_still_gives_the_right_mobile_after_a_wrong_one():
    m = at_the_mobile(model=Down())
    said = words(turn(m, "0491 570 999"))
    assert m.marks["address"] != "right" and NUMBER in said
