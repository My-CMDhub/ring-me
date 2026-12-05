"""Defects found on the second pass at breaking the call, 5 Dec 2026, at commit c4cb8b8, and fixed the same night. "Was" is the cause.

Text and pretend-phone runs only, with pretend providers: no real model, voice, caller or phone network.
"""
import asyncio
import logging
import re

import pytest
from twilio.request_validator import RequestValidator

import tests.test_call
from line.app import Notice
from line.call import Line
from line.dave import OKAYS, Dave
from line.job import FACTS
from line.maya import Maya
from line.memory import Memory
from line.spend import Meter, OverBudget
from tests.fake_phone import SILENCE, FakePhone
from tests.fake_providers import FakeCartesia
from tests.test_app import AUTH, PUBLIC, run
from tests.test_call import Actor, Scene, human
from tests.test_dave import JOB, Script, dave, talk
from tests.test_maya import maya, turn



def kinds(s, *wanted):
    return [(at, kind) for at, kind, _ in s.call.events if kind in wanted]


def opened(s):
    return hasattr(s, "call") and bool(kinds(s, "said"))


# The live loop

class ThenCannotStop(Actor):
    """One ordinary line, then one nobody can stop, which is ready a second later. Dave's last reply is this shape."""
    async def answer(self, text):
        yield Line(" ".join(f"w{i}" for i in range(20)))
        await asyncio.sleep(1)
        yield Line("gotta run", keep_going=True)
        self.over = True


# Was: _stoppable changes when a line is queued, not when it's played. Held at that moment, nothing ever un-pauses him
def test_a_noise_before_a_line_nobody_can_stop_does_not_silence_him_for_good(tmp_path):
    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("go on")
        await s.until(s.voice_now)
        await asyncio.sleep(0.3)
        s.phone.say(human(700))
        await asyncio.sleep(7)
    s = Scene(tmp_path, [ThenCannotStop()]).play(scene)
    assert kinds(s, "holds") and any("gotta run" in words for _, _, words in s.call.events)


# Was: the same fault with the real Dave: past 130 s he says the facts, then a goodbye nobody can stop
def test_a_noise_during_daves_last_reply_does_not_keep_them_from_maya(tmp_path, monkeypatch):
    class Slower(FakeCartesia):                                 # a quarter of a second to make each sentence
        async def serve_one(self, ws):
            send = ws.send

            async def late(message):
                if '"timestamps"' in message:
                    await asyncio.sleep(0.25)
                await send(message)
            ws.send = late
            await super().serve_one(ws)
    monkeypatch.setattr(tests.test_call, "FakeCartesia", Slower)
    now = [0]
    d = Dave(JOB, Script(), 2, clock=lambda: now[0])

    async def scene(s):
        await s.until(lambda: opened(s))
        now[0] = 131
        await s.dg.turn("Okay.")
        await s.until(s.voice_now)
        s.phone.say(human(600))
        await asyncio.sleep(14)
    s = Scene(tmp_path, [d, Maya(JOB)]).play(scene)
    assert kinds(s, "holds") and any("gotta run" in words for _, _, words in s.call.events)


# Was: the same early switch the other way: the next line makes him stoppable while the AI line is still playing
def test_the_answer_to_are_you_an_ai_cannot_be_cut_off_on_a_call(tmp_path):
    async def scene(s):
        await s.until(lambda: opened(s))
        await s.dg.turn("Are you a real person?")
        await s.until(s.voice_now)
        await asyncio.sleep(0.3)
        await s.dg.turn("wait what did you say")
        await asyncio.sleep(2)
    s = Scene(tmp_path, [Dave(JOB, Script(), 2)]).play(scene)
    assert any("I'm an AI character" in words for _, kind, words in s.call.events if kind in ("said", "cut off after"))


# Was: one quiet slice clears _held while the detector is still sure, so the 1.5 s limit starts again at once
def test_a_telly_with_gaps_in_it_cannot_keep_him_quiet(tmp_path):
    actor, voice = Actor(" ".join(f"w{i}" for i in range(20)), "bye"), human(300)

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("go on")
        await s.until(s.voice_now)
        s.phone.say((voice + SILENCE * 8) * 16)                 # 300 ms of voice, 160 ms of gap, no words from Deepgram
        await asyncio.sleep(6)                                  # his line is 2 s long
    s = Scene(tmp_path, [actor]).play(scene)
    assert len(kinds(s, "holds")) == 1


# Was: Notice inherits Maya's trouble(), and any words at all count as the notice having been given
def test_a_voice_failure_in_the_notice_does_not_skip_saying_it_is_ai(tmp_path):
    async def scene(s):
        s.tts.trouble = ["drop halfway"]
        await s.until(lambda: any("Dave here" in t for t in s.tts.texts))
        texts.extend(s.tts.texts[1:])
    texts = []
    Scene(tmp_path, [Notice(JOB), Dave(JOB, Script(), 2), Maya(JOB)]).play(scene)
    assert "AI" in " ".join(texts) and "What day did he tell you" not in " ".join(texts)


# Was: a slow line and its slow rewrite add up to more than `think`, and only an error has a line from code to fall back on
def test_a_slow_model_does_not_cost_the_caller_the_facts(tmp_path):
    class Slow(Script):
        async def write(self, messages):
            await asyncio.sleep(3.5)                            # under the model's own 5 s timeout
            async for piece in super().write(messages):
                yield piece

    async def scene(s):
        await s.until(lambda: opened(s))
        await s.dg.turn("My tap is leaking.")
        await s.until(lambda: len(s.tts.texts) > 1, 12)
        await asyncio.sleep(0.5)
        texts.extend(s.tts.texts[1:])
    texts = []
    Scene(tmp_path, [Dave(JOB, Slow("I'll come Tuesday, mate.", "No worries."), 2)]).play(scene)
    assert not any("dropped out" in t for t in texts)


# Was: after an Error message events() opens a new connection and forgets the old one without closing it
def test_no_deepgram_connection_outlives_the_call(tmp_path):
    async def scene(s):
        await s.said("hello there")
        await s.dg.connections[0].send('{"type": "Error", "code": "X"}')
        await s.until(lambda: len(s.dg.connections) == 2)
        await s.phone.hang_up()
        await s.until(lambda: s.outcome)
        await asyncio.sleep(0.5)
        states.extend(c.state.name for c in s.dg.connections)
    states = []
    Scene(tmp_path, [Actor("ok", "bye")]).play(scene)
    assert states == ["CLOSED", "CLOSED"]


# Dave

def said(text, knows=FACTS):
    d = dave("No dramas.", "No dramas.")
    d.said = set(knows)
    return " ".join(line.text for line in talk(d, text)), d


# Was: a check is right when the words of the fact are in it, whatever `not` or `don't` does to them
@pytest.mark.parametrize("text", ["So I don't need to clear everything out from under the sink?", "I don't have to clear under the sink, right?",
                                  "So you're not coming Thursday?", "It's not Thursday, right?"])
def test_he_does_not_say_thats_it_to_the_opposite(text):
    assert "that's it" not in said(text)[0]


# Was: the time is right when the clock matches: morning or afternoon is never compared
@pytest.mark.parametrize("text", ["Quarter past four in the morning?", "So that's four fifteen in the morning, right?",
                                  "Thursday morning at quarter past four?"])
def test_he_does_not_say_thats_it_to_the_wrong_half_of_the_day(text):
    assert "that's it" not in said(text)[0]


# Was: only the fact's own words are compared, so what's added to it gets the yes too
@pytest.mark.parametrize("text", ["Is it a hundred and eighty dollars per hour?", "A hundred and eighty plus tax?", "After quarter past four?",
                                  "You will clear everything out from under the sink, right?"])
def test_he_does_not_say_thats_it_to_a_fact_with_something_wrong_added(text):
    assert "that's it" not in said(text)[0]


# Was: naming the right day counts as repeating it, so turning it down is agreed with
@pytest.mark.parametrize("text", ["Thursday doesn't work for me.", "I'm not home on Thursday.", "Thursday is not good for me."])
def test_he_does_not_say_no_worries_when_they_cannot_do_the_day(text):
    assert not said(text, ("day", "time"))[0].startswith(OKAYS)


# Was: `number` and `time` are matched whatever they're about
@pytest.mark.parametrize("text, wrong", [
    ("What is your phone number?", "Banksia"), ("Do you need my phone number?", "Banksia"), ("How long time will it take?", "past four"),
    ("What time will you finish?", "past four"), ("How much time do you need?", "dollars")])
def test_he_does_not_answer_a_different_question_with_a_fact(text, wrong):
    assert wrong not in said(text)[0]


# Was: `okay` and `yes` mean he can go, even when the rest of the sentence asks him to wait
@pytest.mark.parametrize("text", ["Okay, wait, let me write that down.", "Okay, hold on, I'm writing.", "Yes, sorry, one second.",
                                  "Yes but I'm not sure about the price."])
def test_he_does_not_leave_someone_who_asks_him_to_wait(text):
    assert not said(text)[1].over


# The web door, memory and money

# Was: /voice never looks at the money, so a call that can't be paid for is connected, counted, and told to ring again
def test_when_the_money_is_gone_the_call_is_not_connected(tmp_path):
    Meter(tmp_path / "spend.json").charge("voice", 3.0)

    async def scene(door):
        assert "<Stream" not in (await door.post("/voice")).text
    run(tmp_path, scene)


# Was: no max_body_size, and the form is read before the signature is checked: 300 MB unsigned took the process past 1 GB
def test_a_huge_unsigned_request_is_refused_by_its_size(tmp_path):
    async def scene(door):
        body = b"&".join(b"a%d=" % i + b"x" * 900_000 for i in range(10))
        r = await door.http.post("/voice", content=body, headers={"content-type": "application/x-www-form-urlencoded"})
        assert r.status_code == 413
    run(tmp_path, scene)


# Was: a call id is never remembered, so one captured webhook buys a fresh token each time, up to the caller's five
def test_a_replayed_webhook_does_not_get_a_second_token(tmp_path):
    async def scene(door):
        assert "<Stream" in (await door.post("/voice")).text
        assert "<Stream" not in (await door.post("/voice")).text
    run(tmp_path, scene)


# Was: when we ring a tester, From is our own number, so every tester is the same caller (outbound calls aren't built yet)
def test_testers_we_ring_are_different_callers(tmp_path):
    async def scene(door):
        for i in range(6):
            form = {"CallSid": f"CA{i}", "From": "+15550000000", "To": f"+6140000010{i}", "Direction": "outbound-api"}
            signature = RequestValidator(AUTH).compute_signature(PUBLIC + "/voice", form)
            assert "<Stream" in (await door.http.post("/voice", data=form, headers={"X-Twilio-Signature": signature})).text
    run(tmp_path, scene, RING_FROM="+15550000000")


# Was: answers to Maya are kept word for word, so a phone number said to her is stored
def test_a_phone_number_said_to_maya_is_not_kept(tmp_path):
    memory, m = Memory(tmp_path / "calls.db", "s"), maya()
    for text in ("Thursday.", "Quarter past four.", "A hundred and eighty.", "My number is 0400000001.", "My number is 0400000001."):
        turn(m, text)
    memory.finish(memory.begin("+61400000001"), "hung up", m.marks, m.answers)
    assert b"0400000001" not in (tmp_path / "calls.db").read_bytes()


# Was: the websockets library logs request headers at debug level, and nothing here stops it
def test_no_key_is_logged_even_when_everything_is_at_debug(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)

    async def scene(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}):
            await asyncio.sleep(1)
    run(tmp_path, scene, DEEPGRAM_API_KEY="deepgram-key", CARTESIA_API_KEY="cartesia-key")
    assert not re.findall("(?:deepgram|cartesia)-key", caplog.text)


# Was: an emptied spend file reads as a new one; the file is truncated before it's rewritten, so a full disk can empty it
def test_an_emptied_spend_file_does_not_start_from_zero(tmp_path):
    meter = Meter(tmp_path / "s.json")
    meter.charge("voice", 2.99)
    (tmp_path / "s.json").write_text("")
    try:
        meter.charge("voice", 1)
    except OverBudget:
        return
    assert False, "it started again from zero"


# Was: closing a socket the caller has already left raises WebSocketDisconnect, and only RuntimeError is expected
def test_hanging_up_does_not_log_a_crash(tmp_path):
    logged = []

    class Keep(logging.Handler):
        def emit(self, record):
            logged.append(record.getMessage())

    async def scene(door):
        keep = Keep()
        logging.getLogger("uvicorn.error").addHandler(keep)
        try:
            async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
                await asyncio.sleep(0.5)
                await phone.hang_up()
                await asyncio.sleep(1.5)
        finally:
            logging.getLogger("uvicorn.error").removeHandler(keep)
    run(tmp_path, scene)
    assert not any("Exception in ASGI application" in words for words in logged)
