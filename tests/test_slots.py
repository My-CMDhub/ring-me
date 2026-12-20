"""Facts only as slots (plan/REDESIGN.md, 19 Dec): the model writes {DAY}, {TIME}, {PRICE}, {MOBILE}, {MOBILE_PART:...}, {TASK} and the
whole reply around them; code fills each slot with the exact words, and the guard rejects any value written without one.

The model here is a Script: these tests show what code does with what a model writes, not what a real model will write. That's the
bench's job (scripts/bench.py), once the account has credit.
"""
import asyncio

from line.dave import AI, THATS_IT, DIGIT_GAP, DIGIT_SPEED, GROUP_GAP, PLAIN_SPEED, clean
from line.free_dave import ACKS_BEFORE_GOING, NOT_QUITE, FreeDave
from line.job import FACTS, facts_in
from line.slots import fill, misused, to_slots, unslotted
from tests.test_dave import Script, Slots, talk
from tests.test_first_real_call import JOB, LEAK
from line.job import Job
from line.free_maya import FreeMaya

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
    assert unslotted("Water off at the mains before I get there.", JOB) == []        # their task in other words is true (round 2)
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


# Round 2 (results/bench_redesign1.json): the 96 turns with a dropped or rewritten sentence, and the turns that didn't listen

def test_a_right_value_written_out_is_taken_as_its_slot_not_rewritten():
    d = told_day_time("Quarter past seven Wednesday, yes.")
    words, _ = said(d, "So when is it again?")
    assert words == "Quarter past seven in the morning Wednesday, yes." or "quarter past seven" in words.lower()
    assert d.checks[-1] == {"rewritten": 0, "dropped": 0}
    m = maya("Lovely, Wednesday.")
    words, _ = maya_said(m, "Wednesday.")
    assert words.startswith("Lovely, Wednesday.") and m.checks[-1] == {"rewritten": 0, "dropped": 0}


def test_a_wrong_value_written_out_is_still_caught():
    d = told_day_time("Thursday, mate.", "Nah, {DAY}.")
    words, _ = said(d, "So Thursday?")
    assert "Thursday" not in words and d.checks[-1]["rewritten"] == 1


def test_texting_him_and_getting_hold_of_him_are_not_orders():
    d = told_day_time()
    for line in ("I'm on {MOBILE} if you need to text me.", "My mobile's {MOBILE} if you need to get hold of me."):
        assert d._slot_wrong(line) == [], line
    assert d._slot_wrong("I need you to make sure the tap's accessible.")          # a made-up task is still out


def test_maya_asking_what_dave_asked_them_to_do_is_her_task_question():
    m = maya()
    m.marks = {"day": "right", "time": "right", "price": "right", "address": "right"}
    assert m._wrong("What did Dave ask you to have done?", True) == []


def test_extra_or_cheaper_in_their_words_does_not_stop_a_yes_to_a_right_time():
    d = told_day_time("Yep, that's the booked time, mate. Maya would know about weekends.")
    words, _ = said(d, "Wednesday quarter past seven okay. How much weekend extra, roughly?")
    assert words.split(". ")[0] + "." in THATS_IT and "booked time" in words and d.checks[-1] == {"rewritten": 0, "dropped": 0}


def test_the_booked_day_said_as_no_good_is_not_a_right_read_back():
    d = told_day_time()
    assert d._read_back_of("Okay, but Wednesday no good; need another day.")[0] == set()
    assert d._read_back_of("So Wednesday, quarter past seven?")[0] == {"day", "time"}


def test_dave_may_say_maya_will_ring_back_whatever_they_said():
    d = told_day_time("Maya'll ring you back about that, mate.")
    words, _ = said(d, "I'm busy then.")
    assert words == "Maya'll ring you back about that, mate."


def test_the_days_he_works_are_the_worlds_and_can_be_said():
    d = told_day_time()
    for line in ("Yeah nah, we work six days, never Sundays.", "Yeah, I do Saturdays, mate, never Sundays.", "Arvo means afternoon, mate.",
                 "Good, turn it off at the mains or meter now."):
        assert d._slot_wrong(line) == [], line


def test_the_model_saying_it_is_an_ai_again_after_codes_line_is_left_out_without_a_rewrite():
    d = told_day_time("I'm an AI character playing Dave for practice, mate. Anyway, how's the tap?")
    words, lines = said(d, "Are you a real person?")
    assert lines[0].text == AI and words.count("AI") == 1 and words.endswith("how's the tap?")
    assert d.checks[-1] == {"rewritten": 0, "dropped": 0}


def test_saying_bye_before_the_facts_gets_no_new_fact_and_maya_for_the_rest():
    d = told_day_time()
    words, _ = said(d, "Sorry I need to go now, bye.")
    assert not facts_in(words, JOB) and "Maya" in words


def test_a_corrected_mobile_read_back_gets_a_yes_before_he_goes():
    d = told_day_time()
    d.said = {"day", "time", "price", "address", "task"}
    words, _ = said(d, "So 0491 570 312. No sorry, 0491 570 313.")
    assert words.split("!")[0].split(".")[0] in ("Yeah, that's it", "Yep, that's the one", "Yeah, that's right", "Yep, you got it", "Yeah, spot on")


def test_unsure_or_waiting_gets_no_push_and_ready_to_write_gets_the_next_fact():
    d = knows_the_job("No worries, take your time.", "Righto, here goes. {DAY}, {TIME}.", "x")
    said(d, "Okay that day is fine. Actually no, wait, I'm not sure.")
    assert "unsure or waiting" in card(d) and "when it fits" not in card(d)
    said(d, "Okay I have pen. Go.")
    assert "ready" in card(d) and "{DAY}" in card(d)


def test_once_he_has_said_maya_will_ring_the_card_says_not_again():
    d = told_day_time("Maya'll ring you back about another day, mate.", "Yeah, Saturdays are fine for us, never Sundays.")
    said(d, "Can you do me another day?")
    said(d, "Do you do Saturday?")
    assert "already told them Maya will ring" in card(d)


def test_maya_card_names_what_she_just_asked_for():
    m = maya_at_the_mobile()
    m.model.replies.append("Course, it's {MOBILE}.")
    maya_said(m, "No. Can you repeat it again?")
    assert "You just asked them for his mobile" in card(m) and "{MOBILE}" in card(m)


def test_maya_takes_a_right_start_of_the_mobile_as_right_so_far_and_gives_the_rest():
    m = maya_at_the_mobile()
    m.model.replies.append("Ah, not quite, the rest is {MOBILE_PART:last6}. What did he ask you to do?")
    words, _ = maya_said(m, "I got the start, oh four nine one. The rest?")
    assert "right so far" in card(m) and "{MOBILE_PART:last6}" in card(m)
    assert not words.startswith("Ah, not quite") and "five, seven, oh, three, one, three" in words


def test_the_model_time_to_its_first_sentence_is_kept_per_turn():
    d = told_day_time("Yeah, no worries.")
    said(d, "Okay, great.")
    assert len(d.timing) == 2 and all(isinstance(ms, int) and ms >= 0 for ms in d.timing)


# Round 2, second pass (results/bench_redesign2.json)

def test_a_bare_yes_to_a_wrong_day_is_caught_but_answering_their_request_is_not():
    d = told_day_time()
    d._wrong_from_them = True
    assert "a yes to something wrong" in d._slot_wrong("Yeah, that's right, mate.")
    assert d._slot_wrong("Yeah, I do Saturdays, never Sundays.") == []


def test_saying_the_day_back_after_a_right_read_back_is_fine_but_never_the_mobile():
    d = told_day_time()
    d.said |= {"address"}
    d._right_now = {"day", "time", "address"}
    assert d._slot_wrong("Yep, {DAY} at {TIME}.") == []
    assert d._slot_wrong("Yep, {MOBILE}.")


def test_more_of_the_worlds_truths_and_idioms_get_through():
    d = told_day_time()
    for line in ("That price covers the call-out, labour and standard parts, all up.",
                 "It's {PRICE} all up, call-out, labour and standard parts included.",
                 "Nah, that {PRICE} doesn't include a whole new tap.", "Yeah nah, we don't take cash, mate, card or bank transfer.",
                 "I'll leave it with the office.", "Usually about an hour, but I can't promise the finish time.",
                 "{DAY} at seven-fifteen in the morning."):
        assert d._slot_wrong(to_slots(line, JOB)) == [], line
    d._right_from_them = True
    assert d._slot_wrong("Yeah nah, no rush, mate.") == []
    m = maya()
    m.marks = {"day": "right", "time": "right", "price": "right", "address": "right", "task": "wrong"}
    assert m._wrong("Ah, not quite, he said {TASK}.", False) == []


def test_when_every_line_fails_a_request_gets_a_nod_not_the_booked_day_again():
    d = told_day_time("Saturday's no good, mate.", "Still Saturday's no good.")
    words, _ = said(d, "Okay, I wait Maya call Saturday change.")
    assert "Wednesday" not in words


def test_a_near_copy_of_a_sentence_in_the_same_reply_is_said_once():
    d = told_day_time("Yeah nah, I can't change the price from site, mate. Yeah nah, I can't change the price from the site, mate.")
    words, _ = said(d, "Could you do it cheaper?")
    assert words.count("change the price") == 1


def test_still_thinking_or_needing_to_check_gets_no_push():
    for text in ("I'm still thinking.", "Tuesday morning maybe, but I need check first."):
        d = told_day_time("No worries, take your time.")
        said(d, text)
        assert "unsure or waiting" in card(d), text


def test_cant_follow_and_what_it_means_get_their_own_lines_on_the_card():
    d = told_day_time("[heard: pace] Sorry, mate, I'll slow down.", "{TIME} means {CLOCK}.")
    words, lines = said(d, "You're talking way too fast, I can't follow.")    # the model's header says pace: code repeats, slowly
    assert "Wednesday" in words and lines[-1].speed == PLAIN_SPEED and "slow down" not in words
    said(d, "I can't follow you, mate.")
    assert "couldn't follow" in card(d)
    said(d, "Wednesday, quarter past seven means?")
    assert "what it means" in card(d) and "{CLOCK}" in card(d)


def test_maya_says_she_is_an_ai_in_codes_words_too():
    m = maya("Anyway, what day did Dave give you?")
    words, lines = maya_said(m, "Are you also AI?")
    assert "AI character" in lines[0].text


def test_maya_stays_for_a_request_after_her_ending():
    m = maya()
    m._ended = True
    m.marks = dict.fromkeys(FACTS, "right")
    m.model.replies.append("I'll note Saturday doesn't suit and the office will ring you back.")
    words, _ = maya_said(m, "No, thank you. Saturday morning, please.")
    assert "Bye" not in words


# Round 2, third pass (results/bench_redesign3.json)

def test_what_the_price_covers_in_other_words_is_the_worlds():
    d = told_day_time()
    for line in ("The price covers coming out, the labour and standard parts, all up with nothing added.",
                 "Parts are included. You can reach me on {MOBILE}.", "Anything extra isn't included in that price.",
                 "Nah, mate, weekend work's the same price as a weekday, no extra weekend rate.", "All up means nothing extra added.",
                 "No worries, mate, I'll leave that with Maya.", "I'll leave the booking as it is.", "Yep, water off at the mains before I get there, no worries."):
        assert d._slot_wrong(to_slots(line, JOB)) == [], line


def test_when_every_line_fails_an_exact_question_still_gets_its_fact_from_code():
    d = told_day_time("Thirty bucks.", "Forty bucks.")
    d.said |= {"price"}
    words, _ = said(d, "Sorry, how much was it?")
    assert "price" in facts_in(words, JOB) and "Maya" not in words


def test_a_tell_me_request_is_open_so_no_wrap_up_is_added():
    d = told_day_time("Last three, {MOBILE_PART:last3}.")
    d.said = set(FACTS)
    words, _ = said(d, "Tell me only last three digits.")
    assert "Anything else" not in words


def test_the_card_keeps_their_one_task_as_a_slot_while_it_is_unsaid():
    d = told_day_time("Yeah, no worries.")
    said(d, "And the other thing, what I have to do?")
    assert "Their one thing to do is {TASK}" in card(d)


def test_maya_does_not_mark_a_day_they_say_is_no_good_as_their_answer():
    from line.maya import mark
    assert mark("day", "Can you move it? Thursday no good for me.", JOB) is None
    assert mark("day", "Thursday.", JOB) == "wrong"


# Round 2, fourth pass (results/bench_redesign4.json): the caller who wants Saturday

def test_the_day_they_asked_for_may_be_passed_on_to_maya_but_never_booked():
    d = told_day_time()
    d._asked = "Okay, tell Maya Saturday please, Wednesday I cannot."
    assert d._slot_wrong("Yeah, no worries, I'll pass Saturday on to Maya.") == []
    d._asked = "Okay, Maya call me back about cheaper price."
    assert d._slot_wrong("She'll ring you back about the cheaper price.") == []
    assert d._slot_wrong("Saturday's fine, I'll swing by then.")
    assert d._slot_wrong("Yeah, I'll note Friday for Maya.")                # a day they never said


def test_a_day_they_cannot_do_is_neither_right_nor_a_mistake_on_the_card():
    d = told_day_time("Saturday, yep, I'll pass that on to Maya.")
    assert d._read_back_of("Please put Saturday request for Maya; Wednesday impossible.")[0] == set()
    said(d, "No, Wednesday not possible, Saturday please.")
    assert "WRONG" not in card(d) and "They've asked for {ASKED_DAY}" in card(d)       # a request, kept as its slot (round 3)


def test_half_ten_is_the_time_written_out():
    from dataclasses import replace
    job = replace(JOB, hour=10, minute=30)
    assert "{TIME}" in to_slots("Friday at half ten in the morning.", job)


def test_maya_asking_what_day_suits_them_after_a_change_request_is_fine():
    m = maya()
    m.marks = {"day": "right", "time": "right"}
    m._asked = "Can you move it? Thursday no good for me."
    assert m._wrong("No worries, what day would suit you instead?", True) == []


def test_maya_marks_i_dont_know_as_her_question_even_with_other_facts_named():
    m = maya("No worries.")
    m.marks = {"day": "right", "time": "right"}
    maya_said(m, "I don't know, he only told day and time.")
    assert m.marks.get("price") is not None or m._tries == 1


def test_maya_does_not_say_the_fact_she_asked_when_they_want_a_change():
    m = maya("Course. It's {PRICE}. I'll note that and the office will ring you.", "I'll note that and the office will ring you.")
    m.marks = {"day": "right", "time": "right"}
    maya_said(m, "Can you move it? Thursday no good for me.")
    assert "price" not in m.marks


# Round 2, fifth pass (results/bench_redesign5.json)

def test_a_right_read_back_the_model_does_not_answer_gets_codes_yes_first():
    d = told_day_time("My mobile's {MOBILE}.")
    _, lines = said(d, "Okay, Wednesday quarter past seven.")
    assert lines[0].text in THATS_IT and "five-seven-oh" in lines[-1].text
    d = told_day_time("Yep, spot on. My mobile's {MOBILE}.")
    _, lines = said(d, "Okay, Wednesday quarter past seven.")
    assert lines[0].text in THATS_IT and "spot on" not in " ".join(l.text for l in lines[1:]).lower()   # one yes, code's (round 7)


def test_the_job_told_with_a_question_gets_the_question_answered_first():
    d = free("Ah, kitchen tap, bugger.")
    said(d, "Leaking tap in kitchen, I want know how much paying?")
    assert "answer their question first" in card(d)


def test_a_sentence_that_starts_as_a_copy_of_one_just_said_is_left_out():
    d = told_day_time("No worries, take your time. No worries, take your time, what were you wanting to check?")
    words, _ = said(d, "Yes, okay, maybe, I'm not sure.")
    assert words.count("take your time") == 1


def test_maya_gives_the_rest_of_the_mobile_if_the_model_only_says_the_start_was_right():
    m = maya_at_the_mobile()
    m.model.replies.append("Yep, you've got the start right.")
    words, _ = maya_said(m, "I got the start, oh four nine one. The rest?")
    assert "five, seven, oh, three, one, three" in words


# Round 3: rebooking to a named day (held-out run, 20 Dec), and leftovers

def test_what_they_ask_for_is_picked_out_of_their_words():
    from line.slots import requested
    assert requested("Okay, Maya ring me for Thursday morning change.", JOB) == {"ASKED_DAY": "Thursday", "ASKED_TIME": "morning"}
    assert requested("Can you come Sunday?", JOB) == {"ASKED_DAY": "Sunday"}
    assert requested("Or after five, after my work?", JOB) == {"ASKED_TIME": "after five"}
    assert requested("So Wednesday at quarter past seven?", JOB) == {}            # the booking's own: nothing asked for


def test_sunday_is_answered_never_sundays_and_passed_on():
    d = told_day_time("Sunday? Nah, never Sundays, mate. Maya can see what else works.")
    words, _ = said(d, "Can you come Sunday?")
    assert words == "Sunday? Nah, never Sundays, mate. Maya can see what else works." and d.checks[-1] == {"rewritten": 0, "dropped": 0}
    assert "{ASKED_DAY}" in card(d) and "never Sundays" in card(d)


def test_the_booked_day_is_never_passed_on_as_the_one_they_asked_for():
    d = told_day_time("Maya'll ring you about the {DAY} change.", "Maya'll ring you about {ASKED_DAY} {ASKED_TIME}, mate.")
    words, _ = said(d, "Okay, Maya ring me for Thursday morning change.")
    assert words == "Maya'll ring you about Thursday morning, mate."


def test_what_they_asked_for_is_never_said_as_a_booking():
    d = told_day_time()
    d.request = {"ASKED_DAY": "Thursday"}
    assert d._slot_wrong("Yeah, I'll swing by {ASKED_DAY}.")
    assert d._slot_wrong("I'll pass {ASKED_DAY} on to Maya.") == []


def test_the_same_pass_it_on_sentence_is_not_said_twice():
    d = told_day_time("I'll pass that on to Maya, she'll ring you.", "Yeah, mate. I'll pass that on to Maya, she'll ring you.")
    said(d, "Can you do Thursday instead?")
    words, _ = said(d, "And Maya call me for Thursday morning?")
    assert words == "Yeah, mate."


def test_maya_hears_daves_open_request_and_passes_it_on_in_her_goodbye():
    from line.app import make_cast
    _, d, m = make_cast(JOB, Slots(JOB, "I'll pass {ASKED_DAY} {ASKED_TIME} on to Maya, mate."), 2, None)
    d.heard(d.opening()[0].text, False)
    d.said = {"day", "time"}
    said(d, "Okay, Maya ring me for Thursday morning change.")
    assert m.request == {"ASKED_DAY": "Thursday", "ASKED_TIME": "morning"}
    m.marks = dict.fromkeys(FACTS, "right")
    assert "pass Thursday morning on to the office" in m._goodbye().text
    m._ended = True
    assert m._wrong("That's all sorted, then.", True)


def test_mick_is_never_new_he_is_in_his_second_year():
    from line.dave import STORIES
    assert not any("new" in line.lower().split("he's ")[-1][:4] for story in STORIES for half in story for line in half if "He's" in line)


def test_a_read_back_without_the_leading_oh_counts_and_dave_says_the_oh():
    d = told_day_time("Too easy. My mobile's {MOBILE}.")
    said(d, "Okay.")
    d.model.replies.append("Good stuff.")
    words, lines = said(d, "Four nine one, five seven oh, three one three.")
    assert lines[0].text == "Oh-four-nine-one, yep."
    from line.maya import mark
    assert mark("address", "Four nine one, five seven oh, three one three.", JOB) == "right"


def test_waiting_for_mayas_call_gets_acknowledged_and_nothing_pushed():
    d = told_day_time("No worries, mate, she'll ring you.")
    said(d, "Okay, I wait Maya call.")
    assert "waiting for Maya" in card(d) and "{PRICE}" not in card(d).split("waiting for Maya")[-1]


def test_saying_back_what_they_want_is_fine_but_never_as_a_booking():
    d = told_day_time()
    d.request = {"ASKED_DAY": "Friday"}
    for fine in ("Yeah, {ASKED_DAY} suits you better.", "{ASKED_DAY}, mate.", "Yeah, {ASKED_DAY} instead of {DAY}, mate.",
                 "I'll leave you to it."):
        assert d._slot_wrong(fine) == [], fine
    for bad in ("{ASKED_DAY}'s fine, mate.", "Yeah, {ASKED_DAY} works.", "I'll come {ASKED_DAY}.", "You're booked for {ASKED_DAY}."):
        assert d._slot_wrong(bad), bad


def test_ask_maya_about_friday_never_falls_back_to_the_booked_day():
    d = told_day_time("Friday's fine, mate.", "Friday works.")
    words, _ = said(d, "Okay, ask Maya Friday, please.")
    assert "Wednesday" not in words


def test_after_five_is_a_time_they_want_and_can_be_said_back():
    d = told_day_time("After five? I can't change it from the site, mate.")
    d.said |= {"price", "address"}
    words, _ = said(d, "Or after five, after my work?")
    assert d.request == {"ASKED_TIME": "after five"}
    assert words == "After five? I can't change it from the site, mate." and d.checks[-1] == {"rewritten": 0, "dropped": 0}


def test_part_of_his_mobile_only_answers_a_turn_about_his_mobile():
    d = told_day_time()
    d.said |= {"price", "address"}
    d._asked = "Or after five, after my work?"
    assert d._slot_wrong("{MOBILE_PART:last3}.")              # the rewrite that put digits in front of "after five" (round3a/b)
    d._asked = "What were the last three digits?"
    assert d._slot_wrong("{MOBILE_PART:last3}.") == []


# Round 4: the sealed strangers' categories (my own wording here, not theirs)

def test_a_closing_turn_gets_a_closing_reply_from_maya_whatever_leads_it():
    for closing in ("Sorry, thanks, take care.", "Okay, you too, bye.", "Thanks so much, have a good one."):
        m = maya("I'd have to check with Dave.")
        m._ended = True
        m.marks = dict.fromkeys(FACTS, "right")
        words, _ = maya_said(m, closing)
        assert "Bye" in words and "check with Dave" not in words, closing
        m = maya_at_the_mobile()
        words, _ = maya_said(m, closing)
        assert m.over or "Bye" in words, closing


def test_slower_please_is_the_last_fact_again_slowly_from_code():
    d = told_day_time("Too easy. Your job'll be {PRICE}, all up.")
    said(d, "Okay.")
    asked = len(d.model.asked)
    for pace in ("Slower please.", "Too fast, mate.", "Again slowly?"):
        words, lines = said(d, pace)
        assert "two hundred and sixty" in words and lines[-1].speed == PLAIN_SPEED and "water" not in words, pace
    assert len(d.model.asked) == asked


def test_the_start_of_his_mobile_echoed_with_what_gets_the_rest_on_the_card():
    d = told_day_time("Too easy. My mobile's {MOBILE}.", "{MOBILE_PART:last6}.")
    said(d, "Okay.")
    said(d, "Oh-four-nine-one what?")
    assert "{MOBILE_PART:last6}" in card(d) and "only the rest" in card(d)


def test_hesitating_gets_a_beat_and_no_fact():
    d = told_day_time()
    for um in ("Um... um... sorry.", "Uh, er...", "Hmm, um."):
        words, _ = said(d, um)
        assert not facts_in(words, JOB) and words, um


def test_no_promise_to_call_text_or_visit_anyone_and_no_permission_to_change_the_task():
    d = told_day_time()
    for bad in ("I'll call your mother on the landline.", "I'll text you the details.", "If I damage something, the business covers it.",
                "You can skip that if it suits you."):
        assert d._slot_wrong(bad), bad
    assert d._slot_wrong("Dunno, mate, Maya'd know, she'll ring you.") == []
    m = maya()
    m.marks = dict.fromkeys(FACTS, "right")
    assert m._wrong("You can change what suits you.", True)


def test_the_world_says_someone_must_be_there_for_someone_else():
    from line.world import WORLD
    assert "someone else" in WORLD and "who'll be home" in WORLD            # not "let Dave in": the model made that a task (round 5)


def test_one_pass_it_on_a_turn_and_no_new_fact_after_a_request():
    d = told_day_time("I'll pass evening on to Maya, mate. Yeah nah, I'll pass that to Maya, she'll ring you. The all-up price is {PRICE}.")
    words, _ = said(d, "Can you come in the evening instead?")
    assert words.count("Maya") == 1 and "price" not in facts_in(words, JOB)


def test_maya_separates_the_problem_from_their_task():
    m = maya()
    m.marks = {f: "right" for f in ("day", "time", "price", "address")}
    m.model.replies.append("Ah, the leak is what Dave's fixing; what he needs from you is {TASK}.")
    maya_said(m, "The job is fix leaking tap, write that.")
    assert "the problem Dave's fixing" in card(m)


def test_a_slang_word_is_explained_then_back_to_the_job():
    d = told_day_time("Smoko's a tea break, mate. Anyway, it's {PRICE}.")
    said(d, "What is smoko?")
    assert "word means" in card(d) and "back to the job" in card(d)


# Round 4, second pass (results/bench_round4a.json)

def test_a_day_they_say_is_no_good_is_not_what_they_ask_for():
    from line.slots import requested
    assert requested("Saturday no good, maybe Monday?", JOB) == {"ASKED_DAY": "Monday"}
    assert requested("Can you move it? Thursday no good for me.", JOB) == {}


def test_telling_him_they_will_talk_to_maya_is_waiting_not_a_cue_for_the_price():
    d = told_day_time("No worries, mate.")
    said(d, "Thanks, I speak Maya.")
    assert "waiting for Maya" in card(d)


def test_his_mobile_is_never_called_their_number():
    d = told_day_time()
    d.said |= {"address"}
    d._asked = "My number is 0412 687 903."
    assert d._slot_wrong("I've got your corrected number ending in {MOBILE_PART:last3}.")


def test_a_question_about_another_day_gets_the_working_days_on_the_card():
    d = told_day_time("Yeah, six days a week, never Sundays.")
    said(d, "Do you work Saturday?")
    assert "six days a week, never Sundays" in card(d)


def test_asking_for_a_fact_is_never_held_back_even_while_they_want_a_change():
    d = told_day_time("It's {PRICE} all up, mate.")
    words, _ = said(d, "Saturday okay, but price for fixing, maybe how much?")
    assert "price" in facts_in(words, JOB)
    d = told_day_time("Too easy. I need you to {TASK}.")
    words, _ = said(d, "Okay, thank you, I wait for Maya call.")
    assert "task" not in facts_in(words, JOB)


def test_someone_there_to_let_him_in_is_the_worlds():
    d = told_day_time()
    assert d._slot_wrong("Just make sure someone's there to let me in.") == []


def test_a_wrong_value_said_while_unsure_may_still_be_put_right():
    d = knows_the_job("Nah, it's {DAY}, {TIME}.")
    words, _ = said(d, "Okay, Saturday, maybe 8:30? Not sure.")
    assert {"day", "time"} <= facts_in(words, JOB)


# Round 5

def test_a_long_read_back_of_values_reads_each_value_on_its_own():
    """'quarter past seven two hundred sixty dollar' was read as 96015: Dave said a right price was wrong (sealed set 2)."""
    from dataclasses import replace
    from line.job import _numbers_as_digits
    job = replace(JOB, day="Tuesday", price=260, mobile="0491572542")
    assert _numbers_as_digits("Tuesday quarter past seven two hundred sixty dollar") == "tuesday 715 260 dollar"
    assert _numbers_as_digits("seven fifteen two hundred sixty") == "715 260"
    d = FreeDave(job, Script(), 2)
    d.said = {"day", "time", "price", "address"}
    right, wrong = d._read_back_of("Tuesday quarter past seven two hundred sixty dollar and number oh four nine one five seven two five four two, all good?")
    assert right == {"day", "time", "price", "address"} and wrong == set()


# Round 5: the model says what it heard in a header; code checks the values and acts on it

def test_the_header_is_read_and_never_spoken():
    from line.slots import parse_heard
    h = parse_heard("[heard: reads_back, asks_fact | said_day=Tuesday; said_price=260; fact=mobile; part=next]")
    assert h.present and h.kinds == {"reads_back", "asks_fact"} and h.values == {"said_day": "Tuesday", "said_price": "260", "fact": "mobile", "part": "next"}
    d = told_day_time("[heard: chat] Ha, flat out, mate.")
    words, _ = said(d, "Busy day?")
    assert words == "Ha, flat out, mate." and d.heard_now.kinds == {"chat"}


def test_code_judges_the_values_read_back_and_the_models_own_yes_is_dropped():
    d = told_day_time("[heard: reads_back | said_day=Wednesday; said_time=quarter past seven] Yeah, that's right, mate. Anything else?")
    _, lines = said(d, "So Wednesday, quarter past seven?")
    assert lines[0].text in THATS_IT and [l.text for l in lines[1:]] == ["Anything else?"]
    d = told_day_time("Too easy. It's {PRICE}.", "[heard: reads_back | said_price=two hundred and fifty] Yep, spot on.")
    said(d, "Okay.")
    words, lines = said(d, "Two hundred and fifty, yeah?")
    assert lines[0].text in NOT_QUITE and "two hundred and sixty" in words.lower() and "spot on" not in words.lower()


def test_a_right_value_the_model_misjudges_is_still_right_by_code():
    d = told_day_time("[heard: reads_back | said_day=Wednesday] Nah, mate, it's not.")
    _, lines = said(d, "Wednesday?")
    assert lines[0].text in THATS_IT and "not" not in " ".join(l.text for l in lines[1:]).lower()


def test_a_goodbye_the_header_hears_ends_his_part_and_one_taken_back_does_not():
    d = told_day_time("[heard: closing] Righto, take care.")
    said(d, "Okay then, you take care, mate.")
    assert d._leaving or d.over
    d = told_day_time("[heard: closing_reversed, asks_fact | fact=price] It's {PRICE}, mate.")
    words, _ = said(d, "Bye... oh wait, sorry, how much was it?")
    assert "two hundred and sixty" in words and not d.over


def test_today_urgent_is_a_request_from_the_header_and_maya_hears_it():
    from line.app import make_cast
    _, d, m = make_cast(JOB, Slots(JOB, "[heard: request_change | want_day=today] Today? Can't do it from the site, mate. Maya can see what works."), 2, None)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = "leak", {"day", "time"}
    words, _ = said(d, "Today, please, it's urgent.")
    assert d.request == {"ASKED_DAY": "today"} and m.request == {"ASKED_DAY": "today"} and "Today?" in words


def test_dictation_a_group_at_a_time_from_the_header():
    d = told_day_time("Too easy. My mobile's {MOBILE}.", "[heard: asks_fact | fact=mobile; part=next] x", "[heard: asks_fact | fact=mobile; part=next] x",
                      "[heard: reads_back | said_mobile=5] Yep.")
    said(d, "Okay.")
    assert said(d, "Okay, first part?")[0] == "Oh, four, nine, one."
    assert said(d, "Okay, next one?")[0] == "Five, seven, oh."
    assert said(d, "Five?")[1][0].text in THATS_IT


def test_without_a_header_the_old_sensors_still_work():
    d = told_day_time("Maya'll ring you about {ASKED_DAY}, mate.")
    said(d, "Can you do Thursday instead?")
    assert d.request == {"ASKED_DAY": "Thursday"} and not d.heard_now.present


def test_maya_stays_for_a_goodbye_taken_back():
    m = maya()
    m._ended = True
    m.marks = dict.fromkeys(FACTS, "right")
    m.model.replies.append("[heard: closing_reversed, question_not_in_world] Of course, what is it?")
    words, _ = maya_said(m, "Bye. Oh, sorry, I forgot something.")
    assert "Bye" not in words and not m.over


# Round 5, second pass (results/bench_round5a/b.json)

def test_their_own_requested_day_said_back_is_not_a_wrong_read_back():
    d = told_day_time("[heard: reads_back, request_change | said_day=Saturday; want_day=Saturday] Saturday, yep, I'll pass it on to Maya.")
    words, lines = said(d, "Okay, Saturday request with Maya.")
    assert lines[0].text not in NOT_QUITE and "Wednesday" not in words
    d = told_day_time("[heard: agrees | said_day=Saturday] Righto, mate.")
    _, lines = said(d, "Okay, Saturday, thank you.")
    assert lines[0].text not in NOT_QUITE


def test_header_values_that_are_not_a_day_or_a_time_are_ignored():
    d = told_day_time("[heard: request_change | want_day={ASKED_DAY}; want_time=two hundred] Righto.")
    said(d, "Please ring me about two hundred price.")
    assert d.request == {}


def test_a_held_back_fact_is_left_out_without_a_rewrite():
    d = told_day_time("[heard: request_change | want_day=Saturday] Saturday, I'll pass it on to Maya. Anyway, it's {PRICE}.")
    words, _ = said(d, "Can you do Saturday instead?")
    assert words == "Saturday, I'll pass it on to Maya." and d.checks[-1]["rewritten"] == 0


def test_saying_it_is_not_booked_is_not_booking_it():
    d = told_day_time()
    d.request = {"ASKED_DAY": "today"}
    assert d._slot_wrong("Just a request for {ASKED_DAY}, not booked yet.") == []


def test_maya_does_not_take_a_request_with_please_as_a_goodbye():
    m = maya()
    m._ended = True
    m.marks = dict.fromkeys(FACTS, "right")
    m.model.replies.append("[heard: closing] I'll pass that on to the office, and they'll ring you.")
    words, _ = maya_said(m, "No, that's all. Please ring me about the price.")
    assert "pass that on" in words


# Round 6 (second sealed set on round 5, read by hand: our fallback and guard)

def test_when_every_line_fails_a_question_about_their_booking_gets_the_fact_never_check_with_dave():
    d = told_day_time("[heard: asks_fact | fact=time] It's half past four, mate.", "Still half past four.")
    words, _ = said(d, "Is quarter past seven morning or afternoon?")
    assert "quarter past seven" in words.lower() and "morning" in words.lower() and "Maya" not in words and "Dunno" not in words
    d = told_day_time("Ooh, it's Friday.", "Friday, mate.")
    words, _ = said(d, "What day you said?")
    assert "Wednesday" in words and len(words.split()) > 1


def test_maya_after_the_sheet_answers_a_question_about_their_booking_from_code_if_the_model_fails():
    m = maya("[heard: asks_fact | fact=time] It's half past four.", "Half past four.")
    m._ended = True
    m.marks = dict.fromkeys(FACTS, "right")
    words, _ = maya_said(m, "Is quarter past seven morning or afternoon?")
    assert "quarter past seven" in words.lower() and "check with Dave" not in words


def test_part_of_day_with_the_time_is_said():
    d = told_day_time("[heard: asks_fact | fact=time] Quarter past seven's in the morning, mate.")
    words, _ = said(d, "Is quarter past seven morning or afternoon?")
    assert words == "Quarter past seven's in the morning, mate." and d.checks[-1] == {"rewritten": 0, "dropped": 0}


def test_one_yes_then_the_rest_of_their_turn():
    d = told_day_time("Too easy. It's {PRICE}.", "[heard: reads_back, question_not_in_world | said_price=260] Yep, that's the one. "
                      "That price is right, mate. You pay by card or bank transfer after the job.")
    said(d, "Okay.")
    words, lines = said(d, "Two sixty, yes? And I pay how?")
    assert lines[0].text in THATS_IT and "price is right" not in words and words.endswith("after the job.")


def test_a_second_job_is_never_promised():
    d = told_day_time()
    for promise in ("Yeah, I can sort that as well.", "Yeah, both.", "I'll do both, mate.", "Yeah, I can fix that too."):
        assert d._slot_wrong(promise), promise
    from line.world import WORLD
    assert "second job" in WORLD and "quoted on the day" in WORLD


def test_spell_it_is_his_mobile_a_digit_at_a_time_and_next_carries_on_from_what_he_gave():
    d = told_day_time("Too easy. My mobile's {MOBILE_PART:first4}, then the rest.", "[heard: asks_fact | part=next] x",
                      "[heard: asks_fact | fact=mobile; part=spell] x")
    d.said |= {"address"}
    said(d, "Okay, the first bit of your number?")
    assert said(d, "Okay, next one?")[0] == "Five, seven, oh."           # carries on after the first four, never from the start
    words, lines = said(d, "Can you spell it?")
    assert len(lines[-1].pieces) == 10


def test_a_goodbye_that_names_a_later_call_gets_a_word_then_goodbye_and_maya_never_checks_with_dave():
    d = told_day_time("[heard: closing, waiting] x")
    words, _ = said(d, "Thank you, I wait Maya call today.")
    assert d.over and words.startswith(ACKS_BEFORE_GOING)
    m = maya("I'd have to check with Dave.")
    m._ended = True
    m.marks = dict.fromkeys(FACTS, "right")
    words, _ = maya_said(m, "Thank you, I ask landlord first.")
    assert "check with Dave" not in words and "Bye" in words


def test_maya_never_passes_on_the_booked_day_as_the_one_they_want_and_nobody_mentions_code():
    m = maya()
    m.marks = {"day": "right"}
    m.request = {"ASKED_DAY": "Saturday"}
    assert m._wrong("I'll pass on {DAY} as your preferred day, and the office will ring you.", True)
    assert m._wrong("The code says that's right.", True)
    d = told_day_time()
    assert d._slot_wrong("Yep, you got it. The code says your read-back is right, mate.")


# Round 7: the third sealed set's failing lines, word for word (given by the coordinator after its final run)

WED = Job("Wednesday", "morning", 7, 45, 180, "0491570313", "put the dog out the back")
TUE = Job("Tuesday", "afternoon", 2, 30, 180, "0491570313", "put the dog out the back")


def dave_on(job, *replies):
    d = FreeDave(job, Slots(job, *replies), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = "leak", {"day", "time", "price", "address"}
    return d


def test_a_right_read_back_is_never_called_wrong_whatever_else_the_header_carries():
    # The header took "I text if late" for a task read-back; code then said "Nah, not quite" and the task.
    d = dave_on(WED, "[heard: reads_back | said_day=Wednesday; said_time=quarter to eight; said_task=text if late] Good stuff.")
    words, lines = said(d, "Okay, I text if late. Wednesday quarter to eight.")
    assert lines[0].text in THATS_IT and "not quite" not in words.lower()
    d = dave_on(WED, "[heard: reads_back | said_time=quarter to nine] Righto.")             # and a wrong one is still wrong
    _, lines = said(d, "Wednesday quarter to nine.")
    assert lines[0].text in NOT_QUITE
    d = dave_on(WED, "[heard: reads_back | said_price=250] Righto.")                          # a value they never said isn't judged
    _, lines = said(d, "Wednesday quarter to eight.")
    assert lines[0].text not in NOT_QUITE


def test_maya_takes_a_bare_number_to_her_price_question_as_the_price_and_i_am_is_not_a_time():
    from line.free_maya import clauses
    assert clauses("200. i am sure he say this") == [("200", set()), ("i am sure he say this", set())]
    m = FreeMaya(TUE, Slots(TUE, "Ah, not quite, it's {PRICE}. Did you get his mobile?"))
    m.heard(m.opening()[0].text, False)
    m.marks = {"day": "right", "time": "right"}
    words, _ = maya_said(m, "200. I am sure he say this.")
    assert m.marks == {"day": "right", "time": "right", "price": "wrong"} and "time" not in words.lower()


def test_after_codes_yes_the_rest_of_their_turn_is_answered_and_he_stays():
    d = dave_on(WED, "That's right. Yeah, no charge for coming out, mate, it's all in the price.")
    words, lines = said(d, "Wednesday quarter to eight, yes, morning. Is there any charge for coming?")
    assert lines[0].text in THATS_IT and "That's right" not in words and "price" in words
    d = dave_on(WED, "Ha, I'll keep clear of him, mate.")
    d.said = set(FACTS)
    words, _ = said(d, "Dog out back, yes, but he bites plumbers.")
    assert "Maya from the office" not in words and not d.over


def test_next_from_a_hurried_caller_is_the_next_fact_not_goodbye():
    d = told_day_time("[heard: closing] Righto.", "x")
    words, _ = said(d, "Yep. Next.")
    assert not d.over and "Maya from the office" not in words


def test_one_yes_only_even_when_code_said_it_from_its_own_reading():
    for second in ("That's right.", "That's right, mate.", "Yeah, spot on."):
        d = told_day_time(second + " Anything else?")
        words, lines = said(d, "So Wednesday, quarter past seven.")
        assert lines[0].text in THATS_IT and words.count("right") + words.count("spot on") <= 1, second


def test_mayas_goodbye_is_said_once_invites_them_to_ring_again_and_a_requested_day_keeps_its_case():
    from line.free_maya import INVITE
    assert not any("Dave" in i for i in INVITE)
    m = maya("Lovely. That's everything from me.")
    m.marks = {f: "right" for f in ("day", "time", "price", "address")}
    m.request = {"ASKED_DAY": "today"}
    words, _ = maya_said(m, "Turn the water off at the mains before he gets there.")
    assert "everything from me" not in words and "pass today on" in words
    from line.slots import requested
    assert requested("Can you come today?", JOB) == {"ASKED_DAY": "today"}


def test_agreeing_to_come_when_they_ask_for_another_day_and_handling_their_task_are_promises():
    d = told_day_time()
    d._asked_now = d.request = {"ASKED_DAY": "today"}
    assert d._slot_wrong("Kitchen tap leaking, yeah, I can sort that.")
    assert d._slot_wrong("Yeah, I'll handle that when I'm there.")
