"""Free Maya (MAYA_MODE=free): the model runs her side from a card code writes each turn; code keeps the marks and checks every sentence.

The caller lines in the first test are from the real call of 13 Dec (call 34), as Deepgram wrote them. Dhruv: Maya "sounds too strict,
robotic… doesn't genuinely care about the person." She ignored "say the mobile number again slowly" twice, marked a right price half
because the time's numbers were in the same turn, and asked for the mobile again to "I didn't write it down".
"""
import asyncio
import re

import pytest

from line.app import make_cast
from line.call import CHECK_IN, CLOSING, HOLD_ON
from line.dave import AFTER_A_QUESTION, PLAIN_SPEED
from line.free_maya import FreeMaya, about
from line.job import FACTS, Job, digits, make_job, wrong_claims
from line.maya import Maya
from tests.test_dave import Script, Slots

JOB = Job(day="Monday", part="afternoon", hour=2, minute=45, price=130, mobile="0491570156",
          task="turn the water off at the mains before he gets there")
SCORE = ("score", "points", "out of five", "test", "correct", "well done")


class Down:
    """A model that's down."""
    def __init__(self):
        self.asked = []

    async def write(self, messages):
        self.asked.append(messages)
        raise TimeoutError
        yield


def free(*replies, job=JOB, model=None, clock=None):
    m = FreeMaya(job, model or Slots(job, *replies), **({"clock": clock} if clock else {}))
    m.heard(m.opening()[0].text, False)
    return m


def turn(m, text, cut=None):
    """One turn: the lines she said. `cut` is how much the caller let her say."""
    async def go():
        return [line async for line in m.answer(text)]
    lines = asyncio.run(go())
    m.heard(" ".join(line.text for line in lines) if cut is None else cut, cut is not None)
    return lines


def words(lines):
    return " ".join(line.text for line in lines)


def card(m, n=-1):
    return m.model.asked[n][-2]["content"]


def questions(lines):
    return [l.text for l in lines if l.text.rstrip().endswith("?")]


# The real call, turn by turn

def test_the_real_call_of_13_december_turn_by_turn():
    m = free("Monday, lovely. And what time did he give you?",
             "Ah, not quite. It's quarter to three, in the arvo. What did he say it'd cost?",
             "Quarter to three, yep. And a hundred and thirty, lovely. Did you get his mobile?",
             "No stress, it's a noisy line and Dave talks fast. Did you catch any of his mobile number?",
             "That's all right, it happens. His mobile's oh-four-nine-one, five-seven-oh, one-five-six. And what does he need you to do?",
             "Spot on, that's the one.")
    said = words(turn(m, "Yeah. He paid me a Monday, r o three."))
    assert m.marks == {"day": "right"} and said.endswith("?") and "time" in said

    said = words(turn(m, "r o three."))
    assert m.marks["time"] == "wrong" and "quarter to three" in said

    lines = turn(m, "Oh, sorry. quarter to three. Okay. And price, it's hundred and thirty.")
    assert m.marks["price"] == "right"                      # the time's numbers don't make it half
    assert m.marks["time"] == "wrong"                       # saying back what she told them isn't catching it
    assert "said the time back" in card(m) and "mobile" in questions(lines)[0]

    said = words(turn(m, "I'm I'm sorry. I didn't write it down."))
    assert "address" not in m.marks and said.startswith("No stress")
    assert "didn't write it down" in card(m)

    lines = turn(m, "No. I'm sorry. I didn't write it down.")
    assert m.marks["address"] == "missed"
    assert JOB.mobile in digits(words(lines)) and "need you to do" in words(lines)

    first = questions(lines)
    for asked, reply in (("Sorry. Can you say the mobile number again slowly?", "Course. His mobile's {MOBILE}. What did Dave ask you to do?"),
                         ("I'm I'm asking you the number, please. Stay... tell me the number again, please.",
                          "Oh, sorry, love, of course. It's {MOBILE}. And what does he want you to do before he comes?")):
        m.model.replies.insert(0, reply)
        n = len(m.model.asked)
        lines = turn(m, asked)
        slow = [l for l in lines if JOB.mobile in digits(l.text)]
        assert slow and slow[0].speed == PLAIN_SPEED and len(slow[0].pieces) >= 3    # the model's turn; code paces the number
        assert len(m.model.asked) == n + 1
        assert questions(lines) and questions(lines)[0] not in first
        first += questions(lines)
    assert "sorry" in lines[0].text.lower()                 # the second time they were getting cross

    lines = turn(m, "Turn the water off at the mains.")
    assert m.marks == {"day": "right", "time": "wrong", "price": "right", "address": "missed", "task": "right"}
    ending = lines[-1].text
    assert "the day" in ending and "the price" in ending and "number" in ending and "ring" in ending.lower()
    assert not any(w in ending.lower() for w in SCORE)
    assert not m.over and ending.endswith("?") and m.caught == 3       # she stays for questions (real-model run, 13 Dec)


# Code owns the marks and the facts

def test_the_model_cannot_change_a_mark_or_praise_a_wrong_answer():
    m = free("Monday, lovely. What time?", "Perfect, spot on! What did he say it'd cost?", "Lovely, that's right. What did he say it'd cost?")
    turn(m, "Monday.")
    said = words(turn(m, "Half past four."))
    assert m.marks["time"] == "wrong"
    assert "perfect" not in said.lower() and "that's right" not in said.lower()
    assert "quarter to three" in said and said.endswith("?")


def test_a_wrong_sentence_is_never_spoken_and_code_tells_the_fact_itself():
    m = free("Monday, lovely. What time?", "Ah, close. It's quarter past three. What did he say it'd cost?",
             "It's Tuesday arvo then, quarter past three.", "And how much was it?")
    turn(m, "Monday.")
    lines = turn(m, "Three o'clock.")
    for line in lines:
        assert wrong_claims(line.text, JOB) == [], line.text
    assert "quarter to three" in words(lines) and questions(lines)
    assert words(lines).index("quarter to three") < words(lines).index(questions(lines)[0])


def test_she_never_gives_away_a_fact_they_have_not_answered_yet():
    m = free("Lovely, Monday. And it's a hundred and thirty dollars, by the way.", "Monday, lovely.")
    said = words(turn(m, "Monday."))
    assert "hundred" not in said and "Monday" in said and said.endswith("?")


def test_the_card_holds_the_marks_the_next_question_and_only_facts_already_marked():
    m = free("Monday, lovely. What time?", "Not quite. It's quarter to three, in the arvo. And the price?")
    turn(m, "Monday.")
    turn(m, "Four o'clock.")
    now = card(m)
    assert "the day: right" in now and "the time: wrong" in now and "the price" in now
    assert "he said {TIME}" in now
    assert "hundred" not in now and "oh-four" not in now and "water" not in now


def test_with_the_model_down_she_still_reacts_tells_and_asks():
    m = free(model=Down())
    said = words(turn(m, "Tuesday."))
    assert m.marks == {"day": "wrong"} and "Monday" in said and said.endswith("?") and "time" in said.lower()


@pytest.mark.parametrize("seed", range(150))
def test_every_word_she_says_is_true_in_every_job(seed):
    j = make_job(seed)
    m = free(model=Down(), job=j)
    for text in ["Er, hello?", "I don't know.", "Blah.", "Can you say that again slowly?", "No idea.", "What was the number again?",
                 "Nothing.", "Dunno.", "No."] + ["No idea."] * 5:
        for line in turn(m, text):
            if j.mobile not in digits(line.text):          # the slow mobile is in groups the checker doesn't read as one number
                assert wrong_claims(line.text, j) == [], line.text
        if m.over:
            break
    assert len(m.marks) == 5


# Listening

def test_say_it_again_slowly_is_never_ignored_three_times_in_a_row():
    m = free("Monday, lovely. What time?", "Ah, it's quarter to three, in the arvo. And the price?",
             "Sure. It's {TIME}. And how much did he say?", "Course. It's {TIME}. What did he say it'd cost?",
             "Yep, nice and slow. It's {TIME}. And the price he gave you?")
    turn(m, "Monday.")
    turn(m, "Three.")
    asked = []
    for text in ("Sorry, can you say that again slowly?", "Again please?", "What was it again? Slower?"):
        lines = turn(m, text)
        assert "quarter to three" in lines[1].text and lines[1].speed == PLAIN_SPEED
        assert questions(lines)[0] not in asked
        asked += questions(lines)
    assert m.marks["time"] == "wrong" and "price" not in m.marks


def test_asking_again_for_the_fact_she_is_asking_about_means_they_missed_it_and_she_tells_them():
    m = free("Monday, lovely. What time?", "Sure, it's {TIME}. And how much did he say?")
    turn(m, "Monday.")
    lines = turn(m, "Can you say the time again?")
    assert m.marks["time"] == "missed" and "quarter to three" in words(lines)
    assert any(w in questions(lines)[0].lower() for w in ("price", "cost", "much"))


def test_a_late_correction_before_she_told_them_remarks_the_fact():
    m = free("Ah, not quite. It's Monday, in the arvo. And the time?", "Monday, good. And quarter to three, lovely. And the price?")
    turn(m, "Tuesday.", cut="Ah, not quite.")              # they talked over her before the day went out
    assert m.marks == {"day": "wrong"}
    turn(m, "Sorry, no, Monday. Quarter to three.")
    assert m.marks == {"day": "right", "time": "right"}


def test_a_later_different_value_wins_and_she_puts_it_right():
    m = free("Monday, lovely. What time?", "Not Tuesday, love: it's Monday, in the arvo. Quarter to three, yep. And the price?")
    turn(m, "Monday.")
    said = words(turn(m, "Actually it was Tuesday. Quarter to three."))
    assert m.marks == {"day": "wrong", "time": "right"} and "Monday" in said


def test_saying_back_what_she_told_them_is_acknowledged_but_not_marked_right():
    m = free("Monday, lovely. What time?", "Ah, it's quarter to three, in the arvo. And the price?", "Yep, quarter to three. And the price?")
    turn(m, "Monday."); turn(m, "Three.")
    turn(m, "Oh, quarter to three. Okay.")
    assert m.marks == {"day": "right", "time": "wrong"} and "said the time back" in card(m)


@pytest.mark.parametrize("text, fact, part", [
    ("Oh, sorry. quarter to three. Okay. And price, it's hundred and thirty.", "price", "it's hundred and thirty"),
    ("Oh, sorry. quarter to three. Okay. And price, it's hundred and thirty.", "time", "quarter to three"),
    ("Monday, quarter to three.", "time", "monday, quarter to three"),
    ("It's 4.15 I think.", "time", "it's 4.15 i think"),
    ("Quarter to three and the price is a hundred and thirty", "price", "the price is a hundred and thirty"),
])
def test_each_fact_is_marked_only_from_the_words_about_it(text, fact, part):
    assert part in about(fact, text)
    assert all(other not in about(fact, text) for other in ("hundred and thirty", "quarter to three") if other not in part)


def test_a_merged_turn_marks_each_fact_right():
    m = free("Monday, lovely. What time?", "Quarter to three, and a hundred and thirty, lovely. And his mobile?")
    turn(m, "Monday.")
    turn(m, "Quarter to three. And the price is a hundred and thirty.")
    assert m.marks == {"day": "right", "time": "right", "price": "right"}


def test_frustration_and_apologies_get_reassurance_first_even_if_the_model_forgets():
    m = free("What day did Dave say?")
    lines = turn(m, "Sorry, sorry. I'm really bad at this!")
    from line.free_maya import REASSURE
    assert lines[0].text in REASSURE
    assert "flustered" in card(m)


def test_a_question_to_her_goes_to_the_model_with_a_note_and_is_not_marked():
    m = free("Monday, lovely. What time?", "Ah, it's quarter to three, in the arvo. And the price?",
             "Two forty-five in the arvo, love. So what did he say it'd cost?")
    turn(m, "Monday."); turn(m, "Three.")
    said = words(turn(m, "Quarter to three means?"))
    assert "price" not in m.marks and "wasn't an answer" in card(m) and said.endswith("?")


def test_three_non_answers_and_she_tells_them_and_moves_on():
    m = free(model=Down())
    for _ in range(2):
        turn(m, "Hello?")
    assert m.marks == {}
    said = words(turn(m, "Hello?"))
    assert m.marks == {"day": "missed"} and "Monday" in said


def test_she_never_asks_the_same_way_twice_in_a_call():
    m = free(model=Down())
    asked = [questions([l])[0] for l in m.opening() if questions([l])]
    for text in ["Hello?", "Er?", "No idea.", "Hmm?", "What?", "Dunno.", "Nothing.", "No.", "Nope."]:
        asked += questions(turn(m, text))
        if m.over:
            break
    assert len(asked) == len(set(asked))


def test_the_model_cannot_ask_the_same_way_twice():
    m = free(*["No rush. What day did he give you?"] * 6)
    asked = questions(m.opening()) + questions(turn(m, "Hello?")) + questions(turn(m, "Er?"))
    asked = [re.findall(r"[^.!?]+\?", q)[-1].strip() for q in asked]
    assert len(asked) == 3 == len(set(asked)) and all("day" in q.lower() for q in asked)


def test_her_help_line_comes_before_anything_else():
    m = free()
    said = words(turn(m, "I can smell gas in the kitchen"))
    assert "practice line" in said and m.marks == {} and m.model.asked == []


def test_a_bye_to_dave_at_the_start_is_not_an_answer():
    m = free()
    assert turn(m, "Okay, thanks, bye.") == [] and m.marks == {}


def test_when_her_time_is_short_code_answers_without_the_model():
    now = [0.0]
    m = free("Monday, lovely. What time?", clock=lambda: now[0])
    turn(m, "Monday.")
    now[0] = 60
    said = words(turn(m, "Quarter to three."))
    assert len(m.model.asked) == 1 and m.marks["time"] == "right" and said.endswith("?")


# The ending

@pytest.mark.parametrize("answers, caught, tip", [
    (["Monday.", "Quarter to three.", "A hundred and thirty.", "0491 570 156.", "Turn the water off at the mains."], "every one", None),
    (["Monday.", "Three.", "A hundred and thirty.", "No idea.", "Turn the water off at the mains."], "the day", "number"),
    (["Tuesday.", "Nine.", "Fifty.", "No idea.", "Move the car."], "tough line", "number"),
    (["Tuesday.", "Quarter to three.", "Fifty.", "0491 570 156.", "Move the car."], "the time and his mobile", "much"),
])
def test_the_ending_is_warm_specific_short_and_never_a_score(answers, caught, tip):
    m = free(model=Down())
    for a in answers:
        lines = turn(m, a)
    ending = lines[-1].text
    assert caught in ending and (tip is None or tip in ending) and "ring" in ending.lower()
    assert not any(w in ending.lower() for w in SCORE) and len(ending.split()) <= 40
    assert not m.over and ending.endswith("?") and "Bye" not in ending        # she stays for questions, then goes on a short bye
    bye = m.silence(1)[0]
    m.heard(bye.text, False)
    assert "Bye" in bye.text and m.over


def test_seven_calls_in_a_row_never_repeat_her_reasks_or_ending():
    seen = []
    for _ in range(7):
        m = free(model=Down())
        said = [(text, [l.text for l in turn(m, text)]) for text in ("Hello?", "Tuesday.", "Hmm?", "Nine.", "Fifty.", "No idea.", "Move the car.")]
        mine = {t for text, lines in said if text.endswith("?") for t in lines} | {said[-1][1][-1]}      # re-asks, and the ending
        assert not mine & set(seen)
        seen += mine


# The silence ladder and the switch

def test_silence_checks_in_twice_then_she_goes_politely():
    m = free()
    for times in (1, 2):
        m.silence(times); m.heard("x", False)
        assert not m.over
    assert "Bye" in m.silence(3)[0].text
    m.heard("x", False)
    assert m.over


def test_she_waits_longer_after_a_question_and_much_longer_after_hang_on():
    m = free(model=Down())
    turn(m, "Monday.")
    assert m.wait_longer == AFTER_A_QUESTION
    turn(m, "Hang on, let me write it down.")
    assert m.wait_longer == HOLD_ON - CHECK_IN


def test_maya_mode_picks_her():
    assert type(make_cast(JOB, Script(), 2, None)[2]) is FreeMaya
    assert type(make_cast(JOB, Script(), 2, None, maya_mode="free")[2]) is FreeMaya
    assert type(make_cast(JOB, Script(), 2, None, maya_mode="scripted")[2]) is Maya


# Four fixes from the real-model text run (gpt-5.6-luna) of call 34's lines and a frustrated caller

SINK = Job(day="Thursday", part="morning", hour=9, minute=30, price=180, mobile="0491570156",
           task="clear everything out from under the sink")
NOT_WRITTEN = ("I'm I'm sorry. I didn't write it down.", "No. I'm sorry. I didn't write it down.")


def test_reassurance_is_never_the_same_twice_in_a_call_and_moves_on_across_calls():
    from line.free_maya import REASSURE
    assert len(REASSURE) >= 6
    firsts = []
    for _ in range(7):
        m = free(model=Down())
        calm = [turn(m, t)[0].text for t in ("Sorry, sorry.", "Oh, sorry. Monday.", "I'm sorry, I'm hopeless at this!", "Sorry. Quarter to three.")]
        assert all(c in REASSURE for c in calm) and len(set(calm)) == 4
        firsts.append(calm[0])
    assert len(set(firsts)) == 7


def test_when_the_model_reassures_first_code_adds_nothing_and_its_repeat_is_not_spoken():
    m = free("Monday, lovely. What time?", "Ah, it's quarter to three, in the arvo. And the price?", "Lovely. Did you get his mobile?",
             "No worries, it's a noisy line and Dave talks fast. Did you catch any of the mobile?",
             "No worries, it's a noisy line and Dave talks fast. That's okay, it happens to everyone. And his mobile's oh-four-nine-one, five-seven-oh, one-five-six. What does he need from you?",
             "Oh, that's fine.")
    turn(m, "Monday."); turn(m, "Three."); turn(m, "A hundred and thirty.")
    first = [l.text for l in turn(m, NOT_WRITTEN[0])]
    assert first[0] == "No worries, it's a noisy line and Dave talks fast." and len(first) == 2
    second = [l.text for l in turn(m, NOT_WRITTEN[1])]
    assert first[0] not in second
    assert sum(1 for t in second if CALM_LINE(t)) == 1


def CALM_LINE(text):
    from line.free_maya import CALM
    return bool(CALM.search(text.lower())) and not text.endswith("?") and JOB.mobile not in digits(text)


def test_an_answer_to_a_later_fact_is_marked_now_and_not_asked_again():
    m = free("Thursday, lovely. What time?", "Half past nine, great. And the price?", "Lovely. What mobile number did Dave give you?",
             "Ah, not the gate one. He needs you to clear everything out from under the sink. And his mobile?", "Lovely.", job=SINK)
    turn(m, "Thursday."); turn(m, "Half past nine."); turn(m, "One eighty.")
    lines = turn(m, "Okay okay, the gate thing")
    assert m.marks["task"] == "wrong" and "address" not in m.marks
    assert "under the sink" in words(lines) and "mobile" in questions(lines)[-1].lower()
    lines = turn(m, "0491 570 156.")
    assert m.marks["address"] == "right" and questions(lines) == [lines[-1].text] and "You got" in lines[-1].text and not m.over


def test_a_callers_goodbye_ends_it_warmly_and_reads_out_nothing_more():
    m = free("Monday, lovely. What time?", "Quarter to three, lovely. And the price?", "Lovely. And his mobile?")
    turn(m, "Monday."); turn(m, "Quarter to three."); turn(m, "A hundred and thirty.")
    lines = turn(m, "Okay, I have to go, bye.")
    assert m.marks == {"day": "right", "time": "right", "price": "right", "address": "missed", "task": "missed"}
    assert len(lines) == 1 and "the day" in lines[0].text and "Bye" in lines[0].text
    assert JOB.mobile not in digits(lines[0].text) and "water" not in lines[0].text and m.over
    assert len(m.model.asked) == 3


def test_an_answer_and_a_bye_together_keeps_the_answer():
    m = free("Monday, lovely. What time?")
    turn(m, "Monday.")
    lines = turn(m, "Quarter to three. Gotta go, see ya.")
    assert m.marks["time"] == "right" and m.marks["task"] == "missed" and m.over and "the time" in lines[-1].text


def test_code_tells_a_fact_after_a_non_answer_in_one_natural_sentence():
    m = free(model=Down())
    for _ in range(3):
        lines = turn(m, "Hello?")
    assert "he said Monday, in the arvo." in words(lines)
    assert not any(re.search(r"[^.!?] It's\b", l.text) for l in lines)


def test_the_model_cannot_put_a_capital_its_mid_sentence_and_the_card_gives_values_not_lines():
    m = free("Monday, lovely. What time?", "No worries, Dave said, It's quarter to three, in the arvo. And the price?")
    turn(m, "Monday.")
    said = words(turn(m, "I don't know."))
    assert "Dave said, it's quarter to three" in said and not re.search(r"[^.!?] It's\b", said)
    assert "It's" not in card(m)


# Time running out (real calls ran 192-238 s and call 37 ended "time up" before she finished): she asks straight, then always says goodbye

def short_of_time(left, *replies):
    now = [0.0]
    m = free(*replies, model=Down() if not replies else None, clock=lambda: now[0])
    m.ends_at = left
    return m, now


def test_with_under_a_minute_left_she_asks_straight_with_no_model_reaction_or_reassurance():
    m, now = short_of_time(50)
    turn(m, "Monday.")
    lines = turn(m, "Sorry sorry, quarter to three.")
    assert m.marks["time"] == "right" and len(lines) == 1 and lines[0].text.endswith("?") and len(m.model.asked) == 0


def test_with_under_a_minute_left_a_non_answer_twice_is_missed_and_she_moves_on():
    m, now = short_of_time(50)
    turn(m, "Hmm.")
    turn(m, "Hmm.")
    assert m.marks == {"day": "missed"}


def test_in_the_last_seconds_any_answer_gets_her_goodbye_and_the_rest_are_missed():
    m, now = short_of_time(300)
    turn(m, "Monday.")
    now[0] = 300 - CLOSING + 1
    ending = words(turn(m, "Quarter to three."))
    assert m.marks == {"day": "right", "time": "right", "price": "missed", "address": "missed", "task": "missed"}
    assert "the day and the time" in ending and ending.endswith("Bye!") and m.over


def test_in_the_last_seconds_silence_gets_her_goodbye_too():
    m, now = short_of_time(300)
    turn(m, "Monday.")
    now[0] = 300 - CLOSING + 1
    ending = words(m.silence(1))
    m.heard(ending, False)
    assert "the day" in ending and ending.endswith("Bye!") and m.over and m.marks["task"] == "missed"


def test_with_little_time_left_she_does_not_stay_for_questions_after_the_sheet():
    m, now = short_of_time(100)
    for a in ["Monday.", "Quarter to three.", "A hundred and thirty."]:
        turn(m, a)
    now[0] = 45
    assert len(turn(m, "0491 570 156.")) == 1                  # just the last question
    ending = words(turn(m, "Turn the water off at the mains."))
    assert ending.endswith("!") and "every one" in ending and m.over


def test_after_her_goodbye_a_question_with_little_time_left_gets_a_short_bye():
    m, now = short_of_time(1000)
    for a in ["Monday.", "Quarter to three.", "A hundred and thirty.", "0491 570 156.", "Turn the water off at the mains."]:
        turn(m, a)
    assert not m.over                                           # plenty of time: she stays
    now[0] = 1000 - 50
    turn(m, "Does he take cards?")
    assert m.over
