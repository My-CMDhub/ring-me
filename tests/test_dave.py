"""Dave: how you ask decides what you get, and no line the model writes is spoken before code has checked it."""
import asyncio
import json
import re

import httpx
import pytest

from line.dave import LEVELS, Dave, Model, asked_for
from line.job import FACTS, Job, _numbers_as_digits, facts_in, wrong_claims
from line.spend import Meter, OverBudget

JOB = Job(day="Thursday", part="afternoon", hour=4, minute=15, price=180, mobile="0491570156",
          task="clear everything out from under the sink")


class Script:
    """Stands in for the model: gives back fixed text in small pieces and keeps what it was asked."""
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    async def write(self, messages):
        self.asked.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        for i in range(0, len(reply), 7):
            yield reply[i:i + 7]


class Slots(Script):
    """A model that keeps the slot rule (line/slots.py): each right value in its replies goes out as its slot, as a model following the
    rule would write it. Wrong values stay as written. What a real model writes is the bench's to measure, not this."""
    def __init__(self, job, *replies):
        super().__init__(*replies)
        self.job = job

    async def write(self, messages):
        from line.slots import to_slots
        self.asked.append(messages)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        reply = to_slots(reply, self.job)
        for i in range(0, len(reply), 7):
            yield reply[i:i + 7]


def talk(dave, text, cut=None):
    """One turn. Returns the lines he said. `cut` is how much of it the caller let him say."""
    async def go():
        return [line async for line in dave.answer(text)]
    lines = asyncio.run(go())
    whole = " ".join(line.text for line in lines)
    dave.heard(whole if cut is None else cut, cut is not None)
    return lines


def dave(*replies, level=2, **kw):
    d = Dave(JOB, Script(*replies), level, **kw)
    d.heard(d.opening()[0].text, False)
    return d


FIRST = "No worries mate, sounds like a washer."


# What counts as a vague question and what counts as an exact one

@pytest.mark.parametrize("text", ["What?", "Sorry?", "Pardon?", "Huh?", "Can you repeat that please?", "Sorry, I didn't catch that.",
                                  "Say that again?", "What did you say?", "Could you speak more slowly, please?", "One more time?",
                                  "I can't hear you.", "I don't understand.", "Sorry, what was that?", "Come again?"])
def test_vague(text):
    assert asked_for(text, set(FACTS)) == "vague"


@pytest.mark.parametrize("text, facts", [
    ("Sorry, what time on Thursday?", ["time"]),
    ("What day was that?", ["day"]),
    ("When are you coming?", ["day", "time"]),
    ("What day and what time?", ["day", "time"]),
    ("How much will it cost?", ["price"]),
    ("Sorry, what was the price again?", ["price"]),
    ("Which number did you say?", ["address"]),
    ("What's your mobile?", ["address"]),
    ("What number was it?", ["address"]),
    ("What do I need to do before you come?", ["task"]),
    ("Under the what?", ["task"]),
    ("What do you need me to do?", ["task"]),
    ("Did you say the number ends one five six or one six five?", ["address"]),
    ("Is it one hundred eighty or one hundred eighteen?", ["price"]),
    ("So that's Tuesday, right?", ["day"]),
    ("Quarter past four or quarter to four?", ["time"]),
    ("Morning or afternoon?", ["time"]),
    ("Two hundred is too much, can you do one fifty?", ["price"]),
    ("Can you do it for one hundred?", ["price"]),
])
def test_exact(text, facts):
    assert asked_for(text, set(FACTS)) == facts


@pytest.mark.parametrize("text", ["My kitchen tap has been leaking since Tuesday.", "Okay, thank you.", "Do you take card?",
                                  "Are you a robot?", "There are two taps.", "Hi, I need a plumber."])
def test_neither(text):
    assert asked_for(text, set()) is None


# How he repeats

def test_a_vague_question_gets_the_same_fact_louder_and_louder_still():
    d = dave(FIRST)
    first = next(l for l in talk(d, "My tap is leaking.") if facts_in(l.text, JOB))
    again = talk(d, "What?")[-1]
    third = talk(d, "Sorry?")[-1]
    assert first.text == again.text == third.text
    assert first.volume < again.volume < third.volume <= 2.0
    assert again.speed is None                             # not slower: that's what an exact question earns
    assert len(d.model.asked) == 1


def test_an_exact_question_gets_that_one_fact_slower_and_without_the_model():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    lines = talk(d, "Sorry, what time on Thursday?")
    text = " ".join(l.text for l in lines)
    assert facts_in(text, JOB) == {"time"}
    assert all(l.speed < LEVELS[2].speed and l.speed <= 0.9 for l in lines)
    assert len(d.model.asked) == 1


def test_what_after_an_exact_answer_repeats_that_answer():
    d = dave(FIRST)
    talk(d, "My tap is leaking."); exact = talk(d, "What time?")
    assert [l.text for l in talk(d, "What?")] == [l.text for l in exact]


def test_the_same_exact_question_again_is_not_answered_with_a_recording():
    d = dave(FIRST)
    assert talk(d, "What time?")[0].text != talk(d, "What time?")[0].text


def test_asking_what_day_before_he_has_said_it_still_gets_the_day():
    assert "Thursday" in talk(dave(), "What day can you come?")[0].text


# The facts come out in order, and each is only counted once the caller has been sent it

def test_he_gives_all_five_facts_over_the_call_then_goes_when_there_is_nothing_left_to_ask():
    d = dave(FIRST)
    for said in ("My tap is leaking.", "Okay.", "Okay, good.", "Yes that's right."):
        talk(d, said)
        assert not d.over
    assert d.said == set(FACTS)
    bye = talk(d, "Okay, thank you.")
    assert d.over and "Maya" in bye[-1].text
    assert len(d.model.asked) == 1                          # "okay" needs no small talk, so nobody waits for the model


def test_the_model_is_never_told_a_fact_he_has_not_said():
    d = dave(FIRST, "Dunno mate, Maya in the office will know.")
    talk(d, "My tap is leaking.")
    for fact in ("Thursday", "quarter past", "eighty", "nine-one", "sink"):
        assert fact not in json.dumps(d.model.asked[0])
    talk(d, "Do you take card?")
    assert "hundred and eighty" not in json.dumps(d.model.asked[1]) and "nine-one" not in json.dumps(d.model.asked[1])


def test_small_talk_first_then_the_facts_fast_and_in_his_own_words():
    lines = talk(dave(FIRST), "My tap is leaking.")
    assert lines[0].text == FIRST and {"day", "time"} <= facts_in(lines[1].text, JOB)
    assert all(line.speed is None for line in lines)
    assert "arvo" in lines[1].text


def test_rough_wordings_are_right_in_every_job():
    from line.job import GROUPS, make_job, rough
    for seed in range(300):
        j = make_job(seed)
        for group in GROUPS:
            for n in range(4):
                line = rough(j, group, n)
                assert wrong_claims(line, j) == [] and facts_in(line, j) == set(group), line
                assert not any(c.isdigit() for c in line)


def test_a_fact_the_caller_cut_off_is_still_to_be_said():
    d = dave(FIRST, "Ha, sounds like a big one.")
    talk(d, "My tap is leaking.", cut=f"{FIRST} I'll swing by Thursday")
    assert d.said == {"day"}
    lines = talk(d, "My dog is barking.")
    assert "Where was I" in lines[0].text and d.said == {"day", "time"}
    assert "quarter past four" not in json.dumps(d.model.asked[1])      # the history holds only what had been sent


def test_a_reply_nobody_heard_leaves_no_trace():
    d = dave(FIRST, FIRST)
    talk(d, "My tap", cut="")
    talk(d, "My tap is leaking.")
    assert [m["content"] for m in d.model.asked[1] if m["role"] == "user"] == ["My tap is leaking."]


def test_he_waits_if_his_goodbye_is_cut_off_with_a_question():
    d = dave()
    d.said = set(FACTS)
    talk(d, "Okay thanks.", cut="Righto, gotta")
    assert not d.over
    assert "Thursday" in talk(d, "Wait, what day?")[0].text and not d.over


def test_a_caller_who_says_goodbye_early_gets_the_next_fact_and_maya_has_the_rest():      # run 12: every fact left, in one breath
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    text = " ".join(l.text for l in talk(d, "Okay, bye!"))
    assert facts_in(text, JOB) == {"price"} and "Maya will give you the rest" in text and not d.over
    text = " ".join(l.text for l in talk(d, "Okay, bye!"))
    assert not facts_in(text, JOB) and d.over


def test_when_his_time_is_up_he_says_the_rest_and_goes():
    now = [0]
    d = dave(FIRST, clock=lambda: now[0])
    talk(d, "My tap is leaking.")
    now[0] = 1000
    assert {"price", "address", "task"} <= facts_in(" ".join(l.text for l in talk(d, "How old are you?")), JOB)
    assert d.over


# A bad line never reaches the voice

def test_a_line_with_a_fact_in_it_is_rewritten_once():
    d = dave("Yeah mate, Tuesday suits me.", "Yeah mate, no dramas.")
    lines = talk(d, "My tap is leaking.")
    assert lines[0].text == "Yeah mate, no dramas."
    assert d.caught == [("Yeah mate, Tuesday suits me.", ["tuesday"], "rewritten")]


def test_wrong_twice_is_replaced_by_a_line_code_writes():
    d = dave("I'll be there Tuesday, say half past nine.", "I'll be there Monday then.")
    text = " ".join(l.text for l in talk(d, "My tap is leaking."))
    assert wrong_claims(text, JOB) == [] and {"day", "time"} <= facts_in(text, JOB)
    assert d.caught[0][2] == "replaced"


def test_only_the_bad_sentence_is_dropped():
    d = dave(FIRST + " That'll be two hundred bucks.", "That'll be three hundred bucks.")
    text = " ".join(l.text for l in talk(d, "My tap is leaking."))
    assert FIRST in text and "hundred" not in text


@pytest.mark.parametrize("line", [
    "Yeah, Thursday's good.", "That's a hundred and eighty for bathroom renos.", "I've been plumbing since quarter past four.", "Banksia Court, hey?",
    "In the arvo, yeah.", "Yeah, that's right, mate.", "Spot on.", "Yep, I can do that.", "Nah, I'm real, mate.", "I'll turn it off for ya.",
    "Sure, I'll clear under the sink.", "Been at it thirty years.", "Yeah, correct.", "Deal, mate.", "Two secs, mate."])
def test_small_talk_may_not_hold_anything_like_a_fact_or_an_agreement_even_a_true_one(line):
    d = dave(line, line)
    assert line not in [l.text for l in talk(d, "My tap is leaking.")]


@pytest.mark.parametrize("line", ["Yeah, no worries, mate.", "Been plumbing donkey's years, mate.",
                                  "Oh, leaky taps are a pain.", "Weather's shocking here.", "Yeah, them washers go, mate.", "Yeah nah, flat out, mate."])
def test_ordinary_small_talk_gets_through(line):
    assert line in [l.text for l in talk(dave(line), "My tap is leaking.")]


def test_his_small_talk_stops_at_a_ceiling_of_three_sentences():                  # a ceiling for timing, not a count in the prompt
    lines = talk(dave("No worries. Oh mate, taps. They never end, hey. Same thing every week."), "My tap is leaking.")
    assert [bool(facts_in(l.text, JOB)) for l in lines][:4] == [False, False, False, True]


def test_stage_directions_and_quote_marks_are_not_read_out():
    d = dave('*shouts over the saw* "Yeah mate, no dramas at all." (laughs)')
    assert talk(d, "My tap is leaking.")[0].text == "Yeah mate, no dramas at all."


def test_shouting_is_not_spelled_out_letter_by_letter():
    d = dave("OI SHANE, HOLD THAT!")
    assert talk(d, "My tap is leaking.")[0].text == "Oi shane, hold that!"


def test_the_model_failing_means_code_says_it():
    text = " ".join(l.text for l in talk(dave(RuntimeError("down")), "My tap is leaking."))
    assert {"day", "time"} <= facts_in(text, JOB)


# The rest of him

def test_every_line_written_in_code_is_safe_in_every_job():
    from line.job import make_job
    for seed in range(200):
        for before in BEFORE:
            d = Dave(make_job(seed), Script(), 3, before=before)
            lines = d.opening() + [d.trouble(), d.deaf()] + [l for n in (1, 2, 3) for l in d.silence(n)]
            for line in lines + [d.cut_in(60)]:
                assert wrong_claims(line.text, d.job) == [], line


RIGHT = dict.fromkeys(FACTS, "right")
BEFORE = (None, RIGHT, RIGHT | {"price": "wrong"}, RIGHT | {"day": "missed", "time": "wrong"}, dict.fromkeys(FACTS, "missed"))


def test_he_remembers_you():
    texts = [Dave(JOB, Script(), 2, before=b).opening()[0].text for b in BEFORE]
    assert len(set(texts[:4])) == 4
    assert "got the lot" in texts[1] and "the price got away" in texts[2] and "the day and the time" in texts[3]


def test_what_he_remembers_never_holds_a_number_or_a_day():
    from itertools import combinations
    for n in range(6):
        for missed in combinations(FACTS, n):
            text = Dave(JOB, Script(), 2, before=RIGHT | dict.fromkeys(missed, "wrong")).opening()[0].text
            assert not re.search(r"\d|day\b|morning|afternoon|arvo", _numbers_as_digits(text).replace("the day", "")), text


def test_three_levels_get_faster_louder_and_ruder():
    assert list(LEVELS) == [1, 2, 3]
    assert LEVELS[1].speed < LEVELS[2].speed < LEVELS[3].speed
    assert LEVELS[1].noise < LEVELS[2].noise < LEVELS[3].noise <= 1.0
    cut_ins = []
    for level in LEVELS:
        d = Dave(JOB, Script(), level)
        cut_ins.append(next((s for s in range(60) if d.cut_in(s)), 60))
        line = d.cut_in(60)
        assert line is None or line.keep_going
    assert cut_ins[0] == 60 > cut_ins[1] > cut_ins[2] > 2


def test_he_does_not_talk_over_you_all_call():
    d = Dave(JOB, Script(), 3)
    assert sum(d.cut_in(30) is not None for _ in range(20)) == 2


def test_silence_gets_a_soft_check_in_that_varies_then_a_harder_one():
    d = dave()
    soft = {d.silence(1)[0].text for _ in range(3)}
    assert len(soft) > 1 and all("still on the line" not in t for t in soft)
    assert d.silence(2)[0].text == "Mate, you still on the line?"


def test_he_waits_longer_after_his_own_question_and_much_longer_for_someone_writing_it_down():
    from line.call import CHECK_IN, HOLD_ON
    d = dave("What's busted, mate?", "Yeah, good, mate.")
    talk(d, "Hi Dave.")
    assert d.wait_longer == 5
    talk(d, "Hang on, let me write it down.")
    assert d.wait_longer == HOLD_ON - CHECK_IN == 70
    talk(d, "Thursday afternoon, okay.")
    assert d.wait_longer == 0


def test_after_three_silences_he_goes():
    d = dave()
    for n in (1, 2):
        d.heard(d.silence(n)[0].text, False)
        assert not d.over
    d.heard(d.silence(3)[0].text, False)
    assert d.over


# The model connection

def model(tmp_path, handler, limit=3.0):
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return Model("key", Meter(tmp_path / "s.json", limit), http_client=client)


def stream(*pieces):
    chunks = [{"choices": [{"index": 0, "delta": {"content": p}}]} for p in pieces]
    chunks.append({"choices": [], "usage": {"prompt_tokens": 500, "completion_tokens": 20, "total_tokens": 520}})
    body = "".join(f"data: {json.dumps({'id': 'x', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'm'} | c)}\n\n" for c in chunks)
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body + "data: [DONE]\n\n")


async def read(m):
    return "".join([p async for p in m.write([{"role": "user", "content": "hi"}])])


def test_the_model_is_luna_with_reasoning_off_and_is_charged_what_it_used(tmp_path):
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        return stream("Yeah ", "mate")
    m = model(tmp_path, handler)
    assert asyncio.run(read(m)) == "Yeah mate"
    assert sent[0]["model"] == "gpt-5.6-luna" and sent[0]["reasoning_effort"] == "none"
    assert m.meter.total == pytest.approx(500 * 0.2e-6 + 20 * 1.2e-6)


def test_the_model_reports_failing_after_three_failed_requests_in_a_row_and_ok_once_one_works(tmp_path, caplog):
    replies = [httpx.Response(429, json={"error": {"message": "no credit", "code": "insufficient_quota"}})] * 3 + [stream("ok")]

    def handler(request):
        return replies.pop(0)
    m = model(tmp_path, handler)
    assert m.health == "ok"
    for n in range(3):
        with pytest.raises(Exception):
            asyncio.run(read(m))
        assert m.health == ("failing" if n == 2 else "ok")
    assert "the model is failing" in caplog.text
    asyncio.run(read(m))
    assert m.health == "ok"


def test_a_failed_request_is_not_quietly_repeated(tmp_path):
    tries = []

    def handler(request):
        tries.append(1)
        return httpx.Response(500, json={"error": {"message": "no"}})
    with pytest.raises(Exception):
        asyncio.run(read(model(tmp_path, handler)))
    assert len(tries) == 1


def test_no_money_means_no_request_to_the_model(tmp_path):
    def handler(request):
        raise AssertionError("it was sent")
    with pytest.raises(OverBudget):
        asyncio.run(read(model(tmp_path, handler, limit=0.00001)))


def test_warming_up_never_breaks_a_call(tmp_path):
    asyncio.run(model(tmp_path, lambda r: httpx.Response(500, json={})).warm())
    asyncio.run(model(tmp_path, lambda r: stream("ok"), limit=0).warm())


# Deepgram doesn't always write the question mark. These are transcripts from the first whole call with real voices.

@pytest.mark.parametrize("text", ["Okay. How long have you been a plumber", "Good. Do you take card", "Right, can you bring a washer"])
def test_a_question_without_its_question_mark_is_still_a_question(text):
    d = dave("Been plumbing donkey's years, mate.")
    assert "donkey" in talk(d, text)[0].text
    assert len(d.model.asked) == 1


@pytest.mark.parametrize("text, said, wanted", [("And what day?", {"day"}, ["day"]), ("Sorry. What time did you say?", {"time"}, ["time"]),
                                                ("Wait. Sorry. What was your mobile number?", {"address"}, ["address"]),
                                                ("Sorry. I cannot hear you.", set(), "vague"), ("What?", set(), "vague")])
def test_real_transcripts_are_read_right(text, said, wanted):
    assert asked_for(text, said, JOB) == wanted


def test_the_noise_is_never_what_makes_him_hard_to_hear():
    """Dhruv, 5 Dec: hard because he's fast and distracted, not because he's drowned out. Speech sits near 4500 once levelled."""
    import struct
    from line.mixer import Leveller, site_noise
    noise = struct.unpack("<320000h", site_noise())
    usual = sorted(sum(abs(v) for v in noise[i:i + 160]) / 160 for i in range(0, 320000, 160))[1000]
    for level in LEVELS.values():
        assert usual * level.noise < Leveller.TARGET / 5        # at least 14 dB under him


def test_when_the_model_is_down_he_does_not_sound_like_a_recording():
    """First real call, 11 Dec: OpenAI's credit ran out and every turn got "Yeah, no worries, mate." """
    from line.job import not_small_talk
    d = Dave(JOB, Script(*[RuntimeError("no credit")] * 8), 2)
    d.heard(d.opening()[0].text, False)
    said = [talk(d, text)[0].text for text in ("My tap is leaking.", "It's been bad all week.", "Do you like your job?", "Is it noisy there?")]
    assert len(set(said)) == 4
    assert not any(not_small_talk(s, JOB) for s in said)


def test_the_model_name_comes_from_model_name_and_the_meter_uses_its_prices(tmp_path, monkeypatch):
    def handler(request):
        assert json.loads(request.content)["model"] == "gpt-6-luna"
        return stream("ok")
    monkeypatch.setenv("MODEL_NAME", "gpt-6-luna")
    m = model(tmp_path, handler)
    asyncio.run(read(m))
    assert m.name == "gpt-6-luna" and m.meter.total == pytest.approx(500 * 0.10e-6 + 20 * 0.50e-6)
    monkeypatch.delenv("MODEL_NAME")
    assert model(tmp_path, handler).name == "gpt-5.6-luna"                     # the default stays


def test_a_model_with_no_known_price_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "some-new-model")
    with pytest.raises(ValueError):
        model(tmp_path, lambda r: stream("ok"))
