"""What the caller actually heard (Dhruv, 13 Dec): numbers said like a person, "yeah" that isn't an interruption, and picking up
from the right place after a cut.

The call keeps, for each line of a reply, the words that reached the phone and the rest. The characters use that for their cards and
for "what was the last part?". His mobile, said again, goes out a group at a time with a short quiet gap for a "yep".
"""
import asyncio

import pytest

from line.call import Line, Played, wants_the_floor
from line.dave import DIGIT_GAP, DIGIT_SPEED, GROUP_GAP, PLAIN_SPEED, Dave, paced
from line.free_dave import FreeDave
from line.free_maya import FreeMaya
from line.slots import to_slots
from line.job import FACTS, facts_in, one_by_one, rough, spoken
from tests.test_call import TALKING, Actor, Scene
from tests.test_dave import Script, Slots, talk
from tests.test_first_real_call import JOB, LEAK
from tests.test_mixer import level

NUMBER = spoken(JOB.mobile)                                     # oh-four-nine-one, five-seven-oh, three-one-three
GROUPS = NUMBER.split(", ")


def cut_after(lines, n):
    """The record of a reply the caller cut after its n-th word."""
    out = []
    for line in lines:
        words = line.text.split()
        out.append(Played(line, " ".join(words[:n]), " ".join(words[n:])))
        n = max(0, n - len(words))
    return out


def answer(c, text, cut=None):
    """One turn. With `cut`, the caller stops it after that many words."""
    async def go():
        return [line async for line in c.answer(text)]
    lines = asyncio.run(go())
    played = cut_after(lines, cut if cut is not None else 10 ** 6)
    c.heard(" ".join(p.heard for p in played if p.heard), cut is not None, played)
    return lines


def words(lines):
    return " ".join(line.text for line in lines)


def dave_knows_the_job(cls=Dave, *replies):
    d = cls(JOB, Script(*replies) if cls is Dave else Slots(JOB, *replies), 2)
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = LEAK, {"day", "time", "price"}
    return d


# Numbers like a person: a group at a time, with room for a "yep"

def test_a_repeat_of_his_mobile_goes_out_a_group_at_a_time_with_gaps():
    line = paced(Line(f"My mobile's {NUMBER}.", PLAIN_SPEED), JOB.mobile)
    assert line.pieces == (f"My mobile's {GROUPS[0]},", f"{GROUPS[1]},", f"{GROUPS[2]}.") and line.gap == GROUP_GAP
    assert line.text == f"My mobile's {NUMBER}." and line.speed == PLAIN_SPEED


def test_one_digit_at_a_time_goes_out_a_digit_at_a_time_with_shorter_gaps():
    line = paced(Line(f"My mobile, one at a time. {one_by_one(JOB.mobile)}", DIGIT_SPEED), JOB.mobile)
    assert len(line.pieces) == 10 and line.pieces[1] == "four," and line.gap == DIGIT_GAP < GROUP_GAP


def test_a_line_without_his_mobile_is_left_alone():
    assert paced(Line("Righto."), JOB.mobile) == Line("Righto.")


def test_his_first_mention_stays_quick_and_in_passing_and_the_repeat_is_grouped():
    d = dave_knows_the_job()
    first = [l for l in answer(d, "Okay.") if "address" in facts_in(l.text, JOB)]
    assert first and not first[0].pieces and first[0].text == rough(JOB, ["address"], d._plain)
    again = [l for l in answer(d, "Sorry, what's your number?") if "address" in facts_in(l.text, JOB)]
    assert again[0].pieces and again[0].speed == PLAIN_SPEED


def test_maya_always_says_his_mobile_in_groups():
    m = FreeMaya(JOB, Slots(JOB, "Sure, his mobile's {MOBILE}."))
    m.marks = {"day": "right", "time": "right", "price": "right"}
    lines = answer(m, "Sorry, what was his number again?")
    mobile = [l for l in lines if GROUPS[2] in l.text.lower()]
    assert mobile and all(l.pieces and l.gap == GROUP_GAP for l in mobile)


def test_grouped_delivery_is_separate_requests_with_silence_between_and_one_line_in_the_history(tmp_path):
    line = paced(Line(f"My mobile's {NUMBER}.", PLAIN_SPEED), JOB.mobile)
    actor = Actor([line], "bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("your number?")
        await s.said(line.text)
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert [t for t in s.tts.texts if t in line.pieces] == list(line.pieces)
    assert actor.history[1] == (line.text, False)
    loud = [level(f) > TALKING for f in s.phone.heard]
    start = loud.index(True, loud.index(False, loud.index(True)))     # the second line's voice, after the opening
    quiet, runs = 0, []
    for now in loud[start:]:
        if now and quiet:
            runs.append(quiet)
        quiet = 0 if now else quiet + 1
    gaps = [r for r in runs if r >= 15]
    assert len(gaps) == 2 and all(abs(g * 20 - GROUP_GAP * 1000) <= 100 for g in gaps), runs


@pytest.mark.parametrize("ack", ["Yep.", "Uh huh.", "Thanks."])        # the rest of the list: test_listening_noises_do_not_want_the_floor
def test_a_yep_in_a_gap_neither_stops_him_nor_becomes_a_turn(tmp_path, ack):
    line = paced(Line(f"My mobile's {NUMBER}.", PLAIN_SPEED), JOB.mobile)
    actor = Actor([line], "bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("your number?")
        await s.until(lambda: any(e[1] == "voice starts" for e in s.call.events[2:]))
        await asyncio.sleep(0.9)                                # in or near the first gap
        await s.dg.tell("StartOfTurn", ack); await s.dg.tell("EndOfTurn", ack)
        await s.said(line.text)
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1] == (line.text, False)
    assert actor.asked == ["your number?", "cheers"]


@pytest.mark.parametrize("ack", ["thanks", "cool", "right", "ah", "hmm", "yep", "got it", "okay", "mm-hmm", "uh-huh", "Mhmm", "Uh huh",
                                 "Mm hmm", "yeah yeah", "I see", "cheers"])
def test_listening_noises_do_not_want_the_floor(ack):
    assert not wants_the_floor(ack)


@pytest.mark.parametrize("words", ["huh?", "what", "no", "wait", "sorry what was that"])
def test_real_words_still_want_the_floor(words):
    assert wants_the_floor(words)


# What played: the call's record of each line

def test_a_cut_reply_comes_back_line_by_line_heard_and_unheard(tmp_path):
    first, second = " ".join(f"w{i}" for i in range(40)), "and more"
    actor = Actor([first, second], "ok then")
    got = []
    actor.heard = lambda text, cut, played=None: got.append((text, cut, played))

    async def scene(s):
        await s.until(lambda: got)
        await s.dg.turn("tell me")
        await s.until(s.voice_now)
        await asyncio.sleep(0.8)
        await s.dg.turn("no wait what day")
        await s.until(lambda: len(got) == 3)
        actor.over = True
    Scene(tmp_path, [actor]).play(scene)
    text, cut, played = got[1]
    assert cut and played[0].line.text == first
    assert played[0].heard == text and played[0].heard and played[0].unheard
    assert f"{played[0].heard} {played[0].unheard}".split() == first.split()
    assert all(not p.heard for p in played[1:])


def test_a_whole_reply_comes_back_all_heard(tmp_path):
    actor = Actor(["one two", "three"], "bye")
    got = []
    actor.heard = lambda text, cut, played=None: got.append(played)

    async def scene(s):
        await s.until(lambda: got)
        await s.dg.turn("go")
        await s.until(lambda: len(got) == 2)
        actor.over = True
    Scene(tmp_path, [actor]).play(scene)
    assert [(p.line.text, p.heard, p.unheard) for p in got[1]] == [("one two", "one two", ""), ("three", "three", "")]


# Picking up from the right place

def test_cut_in_the_middle_of_his_mobile_then_asked_he_goes_on_from_the_last_group_they_heard():
    d = dave_knows_the_job()
    lines = answer(d, "Okay.", cut=None)
    mobile_at = words(lines).split().index(GROUPS[0] + ",")
    d2 = dave_knows_the_job()
    answer(d2, "Okay.", cut=mobile_at + 2)                     # heard the first two groups, not the last
    assert "address" not in d2.said
    said = words(answer(d2, "Sorry, what's the number?"))
    assert said == f"{GROUPS[1].capitalize()}. Then {GROUPS[2]}."
    assert "address" in d2.said                                 # together, they've now had the whole of it


def test_cut_before_any_group_was_heard_then_asked_he_says_the_whole_number_grouped():
    d = dave_knows_the_job()
    answer(d, "Okay.", cut=2)
    lines = answer(d, "What's the number?")
    assert "address" in facts_in(words(lines), JOB) and any(l.pieces for l in lines)


def test_what_was_the_last_part_is_only_the_last_piece_they_heard():
    d = dave_knows_the_job()
    d.said.add("address")
    answer(d, "Sorry, what's your mobile?")
    said = words(answer(d, "Sorry, what was the last part?"))
    assert said == f"{GROUPS[2].capitalize()}."


def told_day_time(cls=Dave, *replies):
    d = dave_knows_the_job(cls, *replies)
    d.said = {"day", "time"}
    return d


def price_cut_after(n, cls=Dave, *replies):
    """He gives the price, and the caller cuts in n words into it. Returns him and the price line."""
    lines = answer(told_day_time(cls, *replies), "Okay.")
    price = next(l for l in lines if "price" in facts_in(l.text, JOB))
    d = told_day_time(cls, *replies)
    answer(d, "Okay.", cut=len(words(lines[:lines.index(price)]).split()) + n)
    return d, price


def test_what_was_the_last_part_after_a_cut_is_the_piece_they_were_cut_in():
    d, price = price_cut_after(3)
    assert "price" not in d.said
    said = words(answer(d, "Say that last bit again?"))
    assert said == price.text


def test_and_then_after_a_cut_is_the_rest_they_never_heard():
    d, price = price_cut_after(2)
    said = words(answer(d, "And then?"))
    assert said.lower() == " ".join(price.text.split()[2:]).lower()


def test_what_was_after_a_word_is_the_piece_after_it():
    d = dave_knows_the_job()
    d.said.add("address")
    answer(d, "Sorry, what's your mobile?")
    said = words(answer(d, f"What was after {GROUPS[0]}?"))
    assert said == f"{GROUPS[1].capitalize()},"


# The model gets the truth

def test_free_daves_card_says_where_he_was_cut_and_what_they_missed():
    d, price = price_cut_after(3, FreeDave, "Righto. Your job'll be two hundred and sixty, all up.", "Ha, yeah, mate.")
    answer(d, "I was saying, my neighbour has a dog.")
    card = d.model.asked[-1][-2]["content"]
    heard, unheard = (to_slots(t, JOB) for t in (" ".join(price.text.split()[:3]), " ".join(price.text.split()[3:])))
    assert f"You were cut off after: '" in card and f"{heard}'." in card and f"They did not hear: '{unheard}'." in card


def test_free_daves_card_has_no_cut_line_after_a_reply_that_played_in_full():
    d = dave_knows_the_job(FreeDave, "Ah, bugger.", "Yeah, sorry, mate.")
    answer(d, "Okay.")
    answer(d, "My neighbour has a dog.")
    assert "cut off" not in d.model.asked[-1][-2]["content"]


def test_free_mayas_card_says_where_she_was_cut():
    m = FreeMaya(JOB, Slots(JOB, "Lovely. And what time did he say?", "Sure, love. What time?"))
    m.heard(m.opening()[0].text, False)
    answer(m, "Wednesday.", cut=1)
    answer(m, "Sorry, I talked over you.")
    card = m.model.asked[-1][-2]["content"]
    assert "You were cut off after: 'Lovely.'" in card and "They did not hear: 'And what time did he say?'" in card


# A "yeah" at the end of his turn: a short word back, and on to what's next

def test_uh_huh_after_a_fact_is_not_a_what_and_he_moves_on():
    d = dave_knows_the_job()
    d.said = {"day", "time"}
    answer(d, "Okay.")                                          # the price
    said = words(answer(d, "Uh huh."))
    assert "price" not in facts_in(said, JOB) and "address" in facts_in(said, JOB)


@pytest.mark.parametrize("ack", ["Mm-hm.", "Uh huh.", "Hmm.", "Ah, okay.", "Cool."])
def test_free_dave_takes_a_listening_noise_like_okay_a_short_word_and_the_next_thing(ack):
    d = dave_knows_the_job(FreeDave, "Righto. Your job'll be {PRICE}, all up.")
    d.said = {"day", "time"}
    said = words(answer(d, ack))
    assert "price" in facts_in(said, JOB) and len(said.split()) < 25
    assert "listening" in d.model.asked[-1][-2]["content"] and "{PRICE}" in d.model.asked[-1][-2]["content"]


def test_is_that_the_last_one_is_not_a_request_to_say_it_again():
    d = dave_knows_the_job()
    answer(d, "Okay.")
    assert d._recap("is that the last one?") is None and d._recap("sorry, what was the last one?")
