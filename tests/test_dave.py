"""Dave: how you ask decides what you get, and no line the model writes is spoken before code has checked it."""
import asyncio
import json

import httpx
import pytest

from line.dave import LEVELS, Dave, Model, asked_for
from line.job import FACTS, Job, facts_in, wrong_claims
from line.spend import Meter, OverBudget

JOB = Job(day="Thursday", part="afternoon", hour=4, minute=15, price=180, number=14, street="Banksia Court",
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


FIRST = "Yeah no worries mate, I'll swing by Thursday arvo, quarter past four."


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
    ("Which street did you say?", ["address"]),
    ("What's the address?", ["address"]),
    ("What number was it?", ["address"]),
    ("What do I need to do before you come?", ["task"]),
    ("Under the what?", ["task"]),
    ("What do you need me to do?", ["task"]),
    ("Did you say fourteen or forty?", ["address"]),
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

def test_a_vague_question_gets_the_same_line_louder_and_louder_still():
    d = dave(FIRST)
    first = talk(d, "My tap is leaking.")
    again = talk(d, "What?")
    third = talk(d, "Sorry?")
    assert [l.text for l in first] == [l.text for l in again] == [l.text for l in third]
    assert first[0].volume < again[0].volume < third[0].volume <= 2.0
    assert again[0].speed is None                          # not slower: that's what an exact question earns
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
    d = dave(FIRST, "It'll be a hundred and eighty all up.", "You're at fourteen Banksia Court, yeah?")
    for said in ("My tap is leaking.", "Okay.", "Okay, good.", "Yes that's right."):
        talk(d, said)
        assert not d.over
    assert d.said == set(FACTS)
    bye = talk(d, "Okay, thank you.")
    assert d.over and "Maya" in bye[-1].text
    assert len(d.model.asked) == 3                          # the task is always in code's words


def test_he_is_only_told_the_facts_he_should_say_now_or_has_said():
    d = dave(FIRST, "It'll be a hundred and eighty all up.")
    talk(d, "My tap is leaking.")
    told = json.dumps(d.model.asked[0])
    assert "Thursday" in told and "hundred and eighty" not in told and "Banksia" not in told
    talk(d, "Okay.")
    assert "hundred and eighty" in json.dumps(d.model.asked[1]) and "Banksia" not in json.dumps(d.model.asked[1])


def test_a_fact_the_caller_cut_off_is_still_to_be_said():
    d = dave(FIRST, "Where was I. Quarter past four, Thursday.")
    talk(d, "My tap is leaking.", cut="Yeah no worries mate, I'll swing by Thursday")
    assert d.said == {"day"}
    talk(d, "Hang on, my dog is barking.")
    asked = json.dumps(d.model.asked[1])
    assert "quarter past four" in asked.lower() and "lost your place" in asked
    assert "swing by Thursday arvo" not in asked               # the history holds only what had been sent
    assert d.said == {"day", "time"}


def test_a_reply_nobody_heard_leaves_no_trace():
    d = dave(FIRST, FIRST)
    talk(d, "My tap", cut="")
    talk(d, "My tap is leaking.")
    assert [m["content"] for m in d.model.asked[1] if m["role"] == "user"] == ["My tap is leaking."]


def test_a_fact_the_model_forgot_is_added_by_code():
    lines = talk(dave("Yeah no worries mate, sounds like a washer to me."), "My tap is leaking.")
    assert {"day", "time"} <= facts_in(" ".join(l.text for l in lines), JOB)


def test_he_waits_if_his_goodbye_is_cut_off_with_a_question():
    d = dave()
    d.said = set(FACTS)
    talk(d, "Okay thanks.", cut="Righto, gotta")
    assert not d.over
    assert "Thursday" in talk(d, "Wait, what day?")[0].text and not d.over


def test_a_caller_who_says_goodbye_early_still_gets_the_rest_before_he_goes():
    d = dave(FIRST)
    talk(d, "My tap is leaking.")
    text = " ".join(l.text for l in talk(d, "Okay, bye!"))
    assert {"price", "address", "task"} <= facts_in(text, JOB) and d.over


def test_when_his_time_is_up_he_says_the_rest_and_goes():
    now = [0]
    d = dave(FIRST, clock=lambda: now[0])
    talk(d, "My tap is leaking.")
    now[0] = 1000
    assert {"price", "address", "task"} <= facts_in(" ".join(l.text for l in talk(d, "How old are you?")), JOB)
    assert d.over


# A bad line never reaches the voice

def test_a_wrong_fact_is_rewritten_once_and_the_right_version_is_spoken():
    d = dave("Yeah mate, I'll be there Tuesday arvo, quarter past four.", "Yeah mate, I'll be there Thursday arvo, quarter past four.")
    lines = talk(d, "My tap is leaking.")
    assert [l.text for l in lines] == ["Yeah mate, I'll be there Thursday arvo, quarter past four."]
    assert d.caught == [("Yeah mate, I'll be there Tuesday arvo, quarter past four.", ["tuesday"], "rewritten")]


def test_wrong_twice_is_replaced_by_a_line_code_writes():
    d = dave("I'll be there Tuesday, say half past nine.", "I'll be there Monday then.")
    text = " ".join(l.text for l in talk(d, "My tap is leaking."))
    assert wrong_claims(text, JOB) == [] and {"day", "time"} <= facts_in(text, JOB)
    assert d.caught[0][2] == "replaced"


def test_only_the_bad_sentence_is_dropped():
    d = dave(FIRST + " That'll be two hundred bucks.", "That'll be three hundred bucks.")
    text = " ".join(l.text for l in talk(d, "My tap is leaking."))
    assert FIRST in text and "hundred" not in text


def test_a_wrong_fact_split_over_two_sentences_is_caught():
    d = dave("I'll be there at four. Thirty, on Thursday, that's the plan.", "Nah, I dunno. Thirty.")
    assert wrong_claims(" ".join(l.text for l in talk(d, "My tap is leaking.")), JOB) == []


def test_a_task_the_job_does_not_have_is_caught_too():
    d = dave(FIRST + " Make sure you move the car off the driveway.", "And leave the side gate unlocked.")
    text = " ".join(l.text for l in talk(d, "My tap is leaking."))
    assert "car" not in text and "gate" not in text


def test_stage_directions_and_quote_marks_are_not_read_out():
    d = dave('*shouts over the saw* "Yeah mate, Thursday arvo, quarter past four." (laughs)')
    assert [l.text for l in talk(d, "My tap is leaking.")] == ["Yeah mate, Thursday arvo, quarter past four."]


def test_shouting_is_not_spelled_out_letter_by_letter():
    d = dave("Thursday arvo, quarter past four. OI SHANE, HOLD THAT! I'm an AI, mate.")
    assert " ".join(l.text for l in talk(d, "My tap is leaking.")) == \
        "Thursday arvo, quarter past four. Oi shane, hold that! I'm an AI, mate."


def test_a_short_first_sentence_is_spoken_without_waiting_for_the_next():
    d = dave("Yeah, no worries. Thursday arvo, quarter past four. Ta. Cheers for that, mate.")
    assert [l.text for l in talk(d, "My tap is leaking.")] == \
        ["Yeah, no worries.", "Thursday arvo, quarter past four.", "Ta. Cheers for that, mate."]


def test_the_model_is_told_which_facts_are_old_news():
    d = dave(FIRST, "It'll be a hundred and eighty all up.")
    talk(d, "My tap is leaking."); talk(d, "Okay.")
    now = d.model.asked[1][-1]["content"]
    new, old = now.split("ALREADY SAID")
    assert "hundred and eighty" in new and "Thursday" not in new and "Thursday" in old


def test_the_model_failing_means_code_says_it():
    text = " ".join(l.text for l in talk(dave(RuntimeError("down")), "My tap is leaking."))
    assert {"day", "time"} <= facts_in(text, JOB)


# The rest of him

def test_every_line_written_in_code_is_safe_in_every_job():
    from line.job import make_job
    for seed in range(200):
        for before in (None, 1, 5):
            d = Dave(make_job(seed), Script(), 3, before=before)
            lines = d.opening() + [d.trouble(), d.deaf()] + [l for n in (1, 2, 3) for l in d.silence(n)]
            for line in lines + [d.cut_in(60)]:
                assert wrong_claims(line.text, d.job) == [], line


def test_he_remembers_you():
    texts = {Dave(JOB, Script(), 2, before=b).opening()[0].text for b in (None, 1, 5)}
    assert len(texts) == 3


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
