"""Facts only as slots (plan/REDESIGN.md, 19 Dec): the model writes {DAY}, {TIME}, {PRICE}, {MOBILE}, {MOBILE_PART:...}, {TASK} and the
whole reply around them; code fills each slot with the exact words, and the guard rejects any value written without one.

The model here is a Script: these tests show what code does with what a model writes, not what a real model will write. That's the
bench's job (scripts/bench.py), once the account has credit.
"""
import asyncio

from line.dave import AI, DIGIT_GAP, DIGIT_SPEED, GROUP_GAP, PLAIN_SPEED, clean
from line.free_dave import FreeDave
from line.job import facts_in
from line.slots import fill, misused, to_slots, unslotted
from tests.test_dave import Script, talk
from tests.test_first_real_call import JOB, LEAK

VALUES = ("Wednesday", "quarter past seven", "two hundred and sixty", "oh-four-nine-one", "water off")


def free(*replies, model=None):
    d = FreeDave(JOB, model or Script(*replies), 2)
    d.heard(d.opening()[0].text, False)
    return d


def said(d, text, cut=None):
    lines = talk(d, text, cut)
    return " ".join(line.text for line in lines), lines


def card(d, n=-1):
    return d.model.asked[n][-2]["content"]


def knows_the_job(*replies):
    d = free("Ah, bathroom leak, bugger.", *replies)
    said(d, LEAK)
    return d


def told_day_time(*replies):
    d = free("Ah, bathroom leak, bugger. I'll swing by {DAY}, {TIME}.", *replies)
    said(d, LEAK)
    assert d.said == {"day", "time"}
    return d


# The slots themselves

def test_each_slot_is_filled_with_the_exact_words():
    text, facts, _, bad = fill("I'll swing by {DAY}, {TIME}. That's {PRICE}. Text me on {MOBILE}. I need you to {TASK}.", JOB)
    assert text == ("I'll swing by Wednesday, quarter past seven in the morning. That's two hundred and sixty dollars. Text me on "
                    "oh-four-nine-one, five-seven-oh, three-one-three. I need you to turn the water off at the mains before I get there.")
    assert facts == {"day", "time", "price", "address", "task"} and not bad
    assert facts_in(text, JOB) == facts


def test_part_of_the_mobile_is_digits_one_at_a_time():
    for slot, words in (("{MOBILE_PART:first4}", "oh, four, nine, one"), ("{MOBILE_PART:last3}", "three, one, three"),
                        ("{MOBILE_PART:group2}", "five, seven, oh")):
        text, facts, parts, bad = fill(f"It's {slot}.", JOB)
        assert text == f"It's {words}." and parts == [words] and not bad and facts == set()


def test_a_slot_that_does_not_exist_is_wrong():
    for slot in ("{ADDRESS}", "{MOBILE_PART:middle2}", "{MOBILE_PART:last12}", "{DAY:2}"):
        assert fill(f"It's {slot}.", JOB)[3], slot


def test_cleaning_keeps_slots_whole():
    assert clean("Yeah *laughs* it's {MOBILE_PART:last3} and {DAY}.") == "Yeah it's {MOBILE_PART:last3} and {DAY}."


def test_a_value_written_without_its_slot_is_caught():
    assert unslotted("I'll swing by Wednesday, mate.", JOB) == ["the day written without its slot"]
    assert unslotted("That's two sixty.", JOB) == ["the price written without its slot"]
    assert unslotted("Just turn the water off at the mains, yeah.", JOB) == []      # the world's advice for a burst, not the task
    assert unslotted("Water off at the mains before I get there.", JOB) == ["the task written without its slot"]
    assert unslotted("I'll swing by {DAY}, {TIME}. Twenty years I've done this.", JOB) == []


def test_a_slot_bent_into_something_else_is_caught():
    for bent in ("{PRICE} extra on weekends.", "About {TIME}.", "Not {DAY}, mate.", "{DAY} or Friday.", "{TIME}-ish.", "{PRICE} or so."):
        assert misused(bent), bent
    for fine in ("It's {DAY}, {TIME}.", "Your job'll be {PRICE}, all up.", "My mobile's {MOBILE}, text me.", "I need you to {TASK}."):
        assert not misused(fine), fine


def test_history_goes_back_to_the_model_as_slots():
    text = fill("I'll swing by {DAY}, {TIME}. That's {PRICE}. My mobile's {MOBILE}.", JOB)[0]
    assert to_slots(text, JOB) == "I'll swing by {DAY}, {TIME}. That's {PRICE}. My mobile's {MOBILE}."


# Dave: the model owns the turn

def test_another_day_is_answered_by_the_model_and_code_adds_no_fact():
    d = told_day_time("Ah, can't move it from the site, mate. Maya in the office will note it and ring you back.")
    words, _ = said(d, "Can you do me another day? I'm busy on that day.")
    assert words == "Ah, can't move it from the site, mate. Maya in the office will note it and ring you back."
    assert "Wednesday" not in words


def test_an_exact_question_is_answered_with_the_slot_slower_when_said_before():
    d = told_day_time("Yeah, {TIME}, mate.")
    words, lines = said(d, "Sorry, what time?")
    assert words == "Yeah, quarter past seven in the morning, mate." and lines[0].speed == PLAIN_SPEED


def test_a_written_value_is_rewritten_once_with_the_reason():
    d = told_day_time("Nah, Thursday's no good, mate.", "Nah, {DAY}, mate.")
    words, _ = said(d, "So Thursday, yeah?")
    assert words == "Nah, Wednesday, mate."
    rewrite = d.model.asked[-1][-1]["content"]
    assert "thursday" in rewrite.lower() and "{DAY}" in d.model.asked[-1][0]["content"]
    assert d.checks[-1] == {"rewritten": 1, "dropped": 0}


def test_a_line_that_fails_twice_is_dropped_and_code_says_something_short():
    d = told_day_time("It's Thursday, mate.", "Still Thursday, mate.")
    words, _ = said(d, "Is it Thursday?")
    assert "Thursday" not in words and words
    assert d.checks[-1] == {"rewritten": 0, "dropped": 1}


def test_the_card_says_what_was_read_back_right_and_wrong():
    d = told_day_time("Nah, it's {DAY}, mate.")
    said(d, "So Friday at quarter past seven?")
    now = card(d)
    assert "day" in now and "WRONG" in now and "time" in now and "RIGHT" in now
    assert not any(v.lower() in now.lower() for v in VALUES)


def test_the_card_says_what_is_told_and_how_often_and_what_is_not():
    d = told_day_time("Yep, {DAY}, {TIME}.", "Yeah, no worries.")
    said(d, "What day again?")
    said(d, "Okay.")
    now = card(d)
    assert "day (said 2 times)" in now and "time (said 2 times)" in now and "Not told yet: price, mobile, task" in now


def test_no_next_fact_on_the_card_while_their_question_is_open():
    d = knows_the_job("Ha, flat out all week, mate.", "Yeah, righto.")
    said(d, "How long have you been working today?")
    assert "Answer what they just" in card(d) and "{DAY}" not in card(d)
    said(d, "Okay, cool, sounds good.")
    assert "{DAY}" in card(d) and "Answer what they just" not in card(d)


def test_a_bare_what_is_still_code_and_gets_louder():
    d = told_day_time()
    words, lines = said(d, "What?")
    assert "Wednesday" in words and lines[-1].volume > 1
    assert len(d.model.asked) == 1                              # the turn before only: no model for a bare "what?"


def test_the_ai_line_is_still_code():
    d = told_day_time("Ha, yeah. Anyway.")
    words, lines = said(d, "Are you a real person?")
    assert lines[0].text == AI and words.endswith("Ha, yeah. Anyway.")


def test_the_mobile_said_again_goes_out_in_groups_with_gaps():
    d = told_day_time("Too easy. Your job'll be {PRICE}, all up. My mobile's {MOBILE}.", "Yeah, it's {MOBILE}.", "Righto, {MOBILE}.",
                      "Yep, {MOBILE}.")
    _, lines = said(d, "Okay.")
    assert "address" in d.said and not lines[-1].pieces                  # the first time: quick, in passing
    for ask in ("Sorry, the number again?", "The number again, please?"):
        _, lines = said(d, ask)
        number = next(l for l in lines if "five-seven-oh" in l.text)
        assert len(number.pieces) == 3 and number.gap == GROUP_GAP and number.speed == PLAIN_SPEED
    _, lines = said(d, "And the number one more time?")
    number = next(l for l in lines if "seven, oh" in l.text)
    assert len(number.pieces) == 10 and number.gap == DIGIT_GAP          # the third time: a digit at a time


def test_one_by_one_gets_the_mobile_a_digit_at_a_time_at_once():
    d = told_day_time("Too easy. My mobile's {MOBILE}.", "Righto, {MOBILE}.")
    said(d, "Okay.")
    _, lines = said(d, "Can you say the number one by one?")
    assert len(lines[-1].pieces) == 10 and lines[-1].speed == DIGIT_SPEED


def test_part_of_the_mobile_goes_out_a_digit_at_a_time():
    d = told_day_time("Too easy. My mobile's {MOBILE}.", "Last three, {MOBILE_PART:last3}.")
    said(d, "Okay.")
    _, lines = said(d, "What were the last three numbers?")
    part = lines[-1]
    assert part.text == "Last three, three, one, three." and part.gap == DIGIT_GAP and part.speed == DIGIT_SPEED and len(part.pieces) == 3


def test_the_model_sees_its_own_slots_in_the_history_and_never_the_values():
    d = told_day_time("Yeah, no worries.")
    said(d, "Okay, great.")
    sent = d.model.asked[-1]
    assert any("{DAY}, {TIME}" in m["content"] for m in sent if m["role"] == "assistant")
    assert not any(v.lower() in m["content"].lower() for m in sent[1:] if m["role"] != "user" for v in VALUES)


class Slow:
    def __init__(self, reply, wait):
        self.reply, self.wait, self.asked = reply, wait, []

    async def write(self, messages):
        self.asked.append(messages)
        await asyncio.sleep(self.wait)
        yield self.reply


def test_a_slow_model_gets_a_holding_line_first():
    d = FreeDave(JOB, Slow("Yeah, nah, all good.", 1.5), 2)
    d.heard(d.opening()[0].text, False)
    words, lines = said(d, "How's the site going?")
    assert len(lines) == 2 and lines[1].text == "Yeah, nah, all good." and lines[0].text != lines[1].text


class Dead:
    def __init__(self):
        self.asked = []

    async def write(self, messages):
        self.asked.append(messages)
        raise ConnectionError
        yield


def test_with_the_model_down_the_router_still_answers_and_failures_are_counted():
    d = FreeDave(JOB, Dead(), 2)
    d.heard(d.opening()[0].text, False)
    said(d, LEAK)
    words, _ = said(d, "What time?")
    assert "quarter past seven" in words                       # today's router, so the line still works
    assert d.model_failures >= 2


def test_once_the_model_is_down_a_turn_does_not_wait_on_it_twice():
    d = FreeDave(JOB, Dead(), 2)
    d.heard(d.opening()[0].text, False)
    said(d, LEAK)
    said(d, "How's the site going?")
    asked = len(d.model.asked)
    said(d, "Is it hot out there?")
    assert len(d.model.asked) == asked + 1                     # the router's small talk only, not a slot turn first


def test_a_turn_with_a_model_reply_counts_no_failure():
    d = told_day_time("Yeah, no worries.")
    said(d, "Okay, great.")
    assert d.model_failures == 0


# Maya: the same slots; code keeps the marks

def maya(*replies, model=None):
    from line.free_maya import FreeMaya
    m = FreeMaya(JOB, model or Script(*replies))
    m.heard(m.opening()[0].text, False)
    return m


def maya_said(m, text):
    async def go():
        return [line async for line in m.answer(text)]
    lines = asyncio.run(go())
    m.heard(" ".join(line.text for line in lines), False)
    return " ".join(line.text for line in lines), lines


def maya_at_the_mobile():
    m = maya("Lovely. And the time?", "Great. And the price?", "That's all right. Did you catch his mobile?")
    for text in ("Wednesday.", "Quarter past seven.", "I don't know."):
        maya_said(m, text)
    assert m._next() == "address"
    return m


def test_maya_says_the_mobile_again_from_its_slot_and_it_counts_as_missed():
    m = maya_at_the_mobile()
    m.model.replies.append("Course, his mobile's {MOBILE}.")
    words, lines = maya_said(m, "Sorry, can you say that one again?")
    number = next(l for l in lines if "five-seven-oh" in l.text)
    assert len(number.pieces) == 3 and number.speed == PLAIN_SPEED
    assert m.marks["address"] == "missed" and words.rstrip().endswith("?")        # then her next question, from code
    assert "{MOBILE}" in card(m) and "oh-four-nine-one" not in card(m)


def test_maya_cannot_give_away_a_fact_she_has_not_asked_yet():
    m = maya("Lovely. It's {PRICE}, by the way.", "Lovely.")
    words, _ = maya_said(m, "Wednesday.")
    assert "sixty" not in words and m.checks[-1] == {"rewritten": 1, "dropped": 0}


def test_maya_with_the_model_down_repeats_the_fact_she_asked_not_the_last_she_told():
    from tests.test_free_maya import Down
    m = maya_at_the_mobile()
    m.model.model = Down()
    m.failing = 2
    words, _ = maya_said(m, "Can you repeat it again?")
    assert "Five-seven-oh" in words and "sixty" not in words and m.marks["address"] == "missed"
