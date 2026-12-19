"""The live call, over real sockets: pretend phone, pretend Deepgram, pretend Cartesia, and a character with fixed lines."""
import asyncio
import json
import math
import time

import pytest
from websockets.asyncio.server import serve

from line.call import Call, Line
from line.ears import Ears
from line.mixer import ULAW, site_noise
from line.spend import Meter
from line.voice import Voice
from tests.fake_phone import FakePhone
from tests.fake_providers import FakeCartesia, FakeDeepgram
from tests.test_mixer import level

NOISE = site_noise(seconds=2)
TALKING = 4000                      # the pretend voice is 12000 and comes out near 6000 once levelled; the noise averages far less


def human(ms):
    """A buzzy vowel that the real voice detector takes for speech."""
    out = bytearray()
    for i in range(ms * 8):
        t = i / 8000
        s = sum(math.sin(2 * math.pi * 130 * h * t) * (1 / (1 + ((130 * h - 600) / 250) ** 2) + .6 / (1 + ((130 * h - 1400) / 300) ** 2)
                                                        + .1) for h in range(1, 25))
        out.append(ULAW[max(-32000, min(32000, int(s * 4500))) + 32768])
    return bytes(out)


HUMAN = human(1000)


class Actor:
    """Answers every turn with the next fixed reply, and ends when they run out."""
    voice, speed, noise = "v", 1.0, 0.2

    def __init__(self, *replies, opening="hello there", slow=0):
        self.replies, self.first, self.slow = list(replies), opening, slow
        self.asked, self.history, self.over, self.silences = [], [], False, 0

    def opening(self):
        return [Line(self.first)]

    async def answer(self, text):
        self.asked.append(text)
        reply = self.replies.pop(0)
        await asyncio.sleep(self.slow)
        if isinstance(reply, Exception):
            raise reply
        for line in reply if isinstance(reply, list) else [reply]:
            yield line if isinstance(line, Line) else Line(line)
        self.over = not self.replies

    def heard(self, text, cut, played=None):
        self.history.append((text, cut))

    def silence(self, times):
        self.silences, self.over = times, times == 3
        self.checked_at = getattr(self, "checked_at", []) + [time.monotonic()]
        return [Line("anyone there")]

    def cut_in(self, seconds):
        return None

    def trouble(self):
        return Line("lost you")

    def deaf(self):
        return Line("cannot hear you")


class Scene:
    def __init__(self, tmp_path, cast, **options):
        self.tmp, self.cast, self.options = tmp_path, cast, {"silence": (5, 10, 15)} | options
        self.outcome = None

    async def _serve(self, ws):
        await ws.recv(); await ws.recv()                        # connected, start
        meter = Meter(self.tmp / "s.json")
        self.call = Call("MZ1", ws, ws.send, Ears("k", meter, self.dg.url), Voice("k", meter, self.tts.url, patience=0.3),
                         self.cast, NOISE, **self.options)
        self.outcome = await self.call.run()

    def play(self, scene):
        async def go():
            async with FakeDeepgram() as self.dg, FakeCartesia() as self.tts, serve(self._serve, "127.0.0.1", 0) as server:
                async with FakePhone(f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}") as self.phone:
                    await asyncio.wait_for(scene(self), 20)
                for _ in range(100):
                    if self.outcome:
                        break
                    await asyncio.sleep(0.02)
        asyncio.run(go())
        return self

    def voice_now(self):
        return level(self.phone.heard[-1]) > TALKING

    async def until(self, what, seconds=5):
        for _ in range(int(seconds * 100)):
            if what():
                return
            await asyncio.sleep(0.01)
        raise AssertionError("it never happened")

    async def said(self, text):
        """Wait until this has been said to the end."""
        await self.until(lambda: any(text in h for h, _ in sum((c.history for c in self.cast), [])))


def test_he_opens_answers_and_hangs_up_and_every_word_is_in_the_history(tmp_path):
    actor = Actor(["thursday arvo.", "quarter past four."], "see ya mate")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("when can you come")
        await s.said("quarter past four.")
        await s.dg.turn("thanks")
        await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert s.outcome == "done"
    assert actor.asked == ["when can you come", "thanks"]
    assert actor.history == [("hello there", False), ("thursday arvo. quarter past four.", False), ("see ya mate", False)]
    loud = sum(level(f) > TALKING for f in s.phone.heard)
    assert 45 <= loud <= 60                                     # 11 words of 100 ms: all of it reached the phone


def test_the_noise_never_stops_from_the_first_moment_to_the_last(tmp_path):
    actor = Actor("one two three", "bye")

    async def scene(s):
        await s.said("hello there")
        await asyncio.sleep(1)
        await s.dg.turn("hi"); await s.said("one two three")
        await s.dg.turn("hi"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    first = next(i for i, f in enumerate(s.phone.heard) if level(f) > 0)
    assert first < 10
    gaps = sum(level(f) == 0 for f in s.phone.heard[first:-3])
    assert gaps <= 0.03 * len(s.phone.heard)


def test_cutting_in_stops_him_within_half_a_second_and_the_rest_is_forgotten(tmp_path):
    actor = Actor(" ".join(f"w{i}" for i in range(50)), "ok then")
    took = []

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("tell me")
        await s.until(s.voice_now)
        await asyncio.sleep(1)
        start = len(s.phone.said)
        s.phone.say(HUMAN)
        await s.until(lambda: not s.voice_now())
        took.append((len(s.phone.said) - start) * 20)
        await s.dg.turn("no wait what day")
        await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert took[0] <= 500
    kept, cut = actor.history[1]
    assert cut and kept.split() == [f"w{i}" for i in range(len(kept.split()))]
    assert 9 <= len(kept.split()) <= 16                         # about 1.0 to 1.5 s of 100 ms words
    kinds = [k for _, k, _ in s.call.events]
    assert "carries on" not in kinds[kinds.index("cut off after"):][:2]      # once he's cut off there's nothing to carry on with
    assert actor.asked == ["tell me", "no wait what day"]
    assert s.tts.cancelled == [] or len(s.tts.cancelled) == 1


def test_words_alone_stop_him_when_the_caller_is_too_quiet_for_the_detector(tmp_path):
    actor = Actor(" ".join(["word"] * 50), "ok then")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("tell me")
        await s.until(s.voice_now)
        await s.dg.tell("Update", "sorry what was")
        await s.until(lambda: not s.voice_now(), 0.5)
        await s.dg.tell("EndOfTurn", "sorry what was that")
        await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1][1] is True


@pytest.mark.parametrize("sound_ms, words", [(300, "Mm-hmm."), (700, "Yeah, yeah, okay."), (700, "")])
def test_mm_hm_and_noises_do_not_end_his_sentence(tmp_path, sound_ms, words):
    line = " ".join(f"w{i}" for i in range(30))
    actor = Actor(line, "bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("tell me")
        await s.until(s.voice_now)
        s.phone.say(human(sound_ms))
        await asyncio.sleep(0.6)
        if words:
            await s.dg.tell("StartOfTurn", words); await s.dg.tell("EndOfTurn", words)
        await s.said("w29")
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1] == (line, False)
    assert actor.asked == ["tell me", "cheers"]


def test_steady_racket_on_the_callers_side_cannot_hold_him_silent(tmp_path):
    line = " ".join(f"w{i}" for i in range(10))
    actor = Actor(line, "bye")

    async def scene(s):
        await s.said("hello there")
        s.phone.say(HUMAN * 7)                                  # a telly, with no words in it
        await s.dg.turn("tell me")
        await s.said("w9")
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1] == (line, False)


def test_a_caller_who_carries_on_before_he_has_answered_is_heard_as_one_turn(tmp_path):
    actor = Actor("never said", "right you are", "bye", slow=0.4)

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("my tap is leaking")
        await asyncio.sleep(0.1)
        await s.dg.turn("in the kitchen")
        await s.said("right you are")
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert actor.asked == ["my tap is leaking", "my tap is leaking in the kitchen", "cheers"]
    assert "never said" not in s.tts.texts


def test_a_silent_caller_is_asked_then_let_go(tmp_path):
    actor = Actor("unused")

    async def scene(s):
        await s.phone.ended.wait()
    s = Scene(tmp_path, [actor], silence=(0.3, 0.6, 0.9)).play(scene)
    assert s.outcome == "done" and actor.silences == 3
    assert s.tts.texts == ["hello there"] + ["anyone there"] * 3


def test_the_check_ins_come_at_the_named_seconds_counted_from_his_last_word(tmp_path, monkeypatch):
    # The waits it asks for, not the wall clock: under load the clock runs late, never early (the upper bounds were flaky).
    waits, next_turn = [], Call._next_turn

    async def recorded(call, patience):
        waits.append((patience, len([e for e in call.events if e[1] == "said"])))
        return await next_turn(call, patience)
    monkeypatch.setattr(Call, "_next_turn", recorded)
    actor = Actor("unused")
    s = Scene(tmp_path, [actor], silence=(0.4, 0.8, 1.6)).play(lambda s: s.phone.ended.wait())
    assert [(round(p, 3), said) for p, said in waits] == [(0.4, 1), (0.4, 2), (0.8, 3)]      # each counted from the line just said
    finished = [s.call._began + t for t, kind, _ in s.call.events if kind == "said"]
    assert all(b - a >= wait - 0.01 for a, b, (wait, _) in zip(finished, actor.checked_at, waits))      # events are kept to the ms


def test_a_character_can_ask_for_longer_before_the_first_check_in(tmp_path):
    actor = Actor("unused")
    actor.wait_longer = 0.6

    async def scene(s):
        await s.until(lambda: actor.silences == 1, 5)
    s = Scene(tmp_path, [actor], silence=(0.3, 0.6, 0.9)).play(scene)
    done = next(t for t, kind, words in s.call.events if kind == "said" and words == "hello there")
    assert 0.9 <= actor.checked_at[0] - (s.call._began + done) < 1.1


def test_a_caller_in_the_middle_of_a_long_sentence_is_not_called_silent(tmp_path):
    actor = Actor("bye")

    async def scene(s):
        await s.said("hello there")
        await s.dg.tell("StartOfTurn", "so")
        for _ in range(8):
            await asyncio.sleep(0.1)
            await s.dg.tell("Update", "so um")
        await s.dg.tell("EndOfTurn", "so um my tap")
        await s.phone.ended.wait()
    Scene(tmp_path, [actor], silence=(0.3, 0.6, 0.9)).play(scene)
    assert actor.silences == 0 and actor.asked == ["so um my tap"]


def test_hanging_up_in_the_middle_of_his_sentence_ends_everything(tmp_path):
    actor = Actor(" ".join(["word"] * 80))

    async def scene(s):
        await s.said("hello there")
        await s.dg.turn("go on")
        await s.until(s.voice_now)
        await s.phone.hang_up()
        await s.until(lambda: s.outcome)
        assert len(asyncio.all_tasks()) < 12
        assert s.dg.closed_politely
    s = Scene(tmp_path, [actor]).play(scene)
    assert s.outcome == "hung up"


def test_he_talks_over_a_caller_who_goes_on_too_long_and_then_answers_them(tmp_path):
    actor = Actor("righto", "bye")
    actor.cut_in = lambda seconds: Line("yep yep go on", keep_going=True) if seconds > 0.2 and not actor.history[1:] else None

    async def scene(s):
        await s.said("hello there")
        await s.dg.tell("StartOfTurn", "well")
        for i in range(12):
            s.phone.say(human(60))
            await s.dg.tell("Update", "well the tap in the kitchen")
            await asyncio.sleep(0.06)
        await s.dg.tell("EndOfTurn", "well the tap in the kitchen is leaking")
        await s.said("righto")
        await s.dg.turn("cheers"); await s.phone.ended.wait()
    Scene(tmp_path, [actor]).play(scene)
    assert actor.history[1] == ("yep yep go on", False)
    assert actor.asked[0] == "well the tap in the kitchen is leaking"


def test_the_second_character_comes_on_with_their_own_voice_and_noise(tmp_path):
    dave, maya = Actor("see ya", opening="dave here"), Actor("bye now", opening="maya here")
    maya.voice, maya.noise = "maya-voice", 0

    async def scene(s):
        await s.said("dave here"); await s.dg.turn("hi")
        await s.said("maya here"); await asyncio.sleep(0.3)
        assert level(s.phone.heard[-1]) == 0
        await s.dg.turn("hi"); await s.phone.ended.wait()
    s = Scene(tmp_path, [dave, maya]).play(scene)
    assert s.outcome == "done"
    assert [r["voice"]["id"] for r in s.tts.requests] == ["v", "v", "maya-voice", "maya-voice"]


# When something breaks, the caller hears a person react or the line ends with a reason. Never silence.

def test_the_model_failing_once_gets_a_human_line_and_the_call_goes_on(tmp_path):
    actor = Actor(RuntimeError("model"), "bye")

    async def scene(s):
        await s.said("hello there"); await s.dg.turn("hi")
        await s.said("lost you"); await s.dg.turn("hi again")
        await s.phone.ended.wait()
    assert Scene(tmp_path, [actor]).play(scene).outcome == "done"


def test_a_model_that_hangs_is_given_up_on(tmp_path):
    actor = Actor("never", "bye", slow=3)

    async def scene(s):
        await s.said("hello there"); await s.dg.turn("hi")
        await s.said("lost you"); actor.slow = 0
        await s.dg.turn("hi again"); await s.phone.ended.wait()
    assert Scene(tmp_path, [actor], think=0.3).play(scene).outcome == "done"


def test_the_voice_failing_halfway_is_covered_and_the_call_goes_on(tmp_path):
    actor = Actor("one two three four", "bye")

    async def scene(s):
        await s.said("hello there")
        s.tts.trouble = ["drop halfway"]
        await s.dg.turn("hi"); await s.said("lost you")
        await s.dg.turn("hi again"); await s.phone.ended.wait()
    assert Scene(tmp_path, [actor]).play(scene).outcome == "done"


def test_no_voice_at_all_ends_the_call_as_failed_so_the_phone_company_can_speak(tmp_path):
    async def scene(s):
        s.tts.refuse = True
        await s.phone.ended.wait()
    s = Scene(tmp_path, [Actor("x")]).play(scene)
    assert s.outcome == "failed"
    assert len(s.phone.heard) < 50 * 4


def test_losing_his_hearing_is_said_out_loud_before_the_call_ends(tmp_path):
    actor = Actor("x", "y")

    async def scene(s):
        await s.said("hello there")
        s.dg.refuse = True
        await s.dg.drop()
        await s.phone.ended.wait()
    s = Scene(tmp_path, [actor]).play(scene)
    assert s.outcome == "failed" and s.tts.texts[-1] == "cannot hear you"


def test_no_hearing_from_the_start_is_also_said_out_loud(tmp_path):
    async def scene(s):
        s.dg.refuse = True
        await s.phone.ended.wait()
    s = Scene(tmp_path, [Actor("x")]).play(scene)
    assert s.outcome == "failed" and "cannot hear you" in s.tts.texts


def test_running_out_of_money_in_the_middle_is_a_failure_not_a_hang_up(tmp_path):
    async def scene(s):
        await s.said("hello there")
        s.call._ears.meter.limit = 0
        s.call._ears._heard = 60 * 8000
        await s.phone.ended.wait()
    assert Scene(tmp_path, [Actor("x")]).play(scene).outcome == "failed"


def test_no_call_goes_past_its_limit(tmp_path):
    async def scene(s):
        await s.phone.ended.wait()
    s = Scene(tmp_path, [Actor("x")], limit=1).play(scene)
    assert s.outcome == "time up"
    assert 40 <= len(s.phone.heard) <= 80


def test_the_whole_call_is_five_minutes_and_each_character_is_told_when_it_ends(tmp_path):
    actor = Actor("x")
    actor.ends_at = None
    Scene(tmp_path, [actor], limit=0.5).play(lambda s: s.phone.ended.wait())
    assert Call.__init__.__defaults__[0] == 300 and actor.ends_at is not None


def test_a_quiet_line_gets_a_turn_before_the_end_so_the_last_character_can_say_goodbye(tmp_path, monkeypatch):
    import line.call
    monkeypatch.setattr(line.call, "CLOSING", 1)
    actor = Actor("x")
    s = Scene(tmp_path, [actor], limit=2.5).play(lambda s: s.phone.ended.wait())
    assert s.outcome == "time up" and actor.silences == 1        # its check-in is at 5 s: without this it never comes


def test_rubbish_from_the_socket_does_not_end_the_call(tmp_path):
    actor = Actor("bye")

    async def scene(s):
        await s.phone.ws.send("not json"); await s.phone.ws.send("[]"); await s.phone.ws.send(json.dumps({"event": "media"}))
        await s.phone.ws.send(json.dumps({"event": "media", "media": {"payload": "AAA"}}))
        await s.said("hello there"); await s.dg.turn("hi"); await s.phone.ended.wait()
    assert Scene(tmp_path, [actor]).play(scene).outcome == "done"


def test_a_caller_who_never_speaks_to_dave_is_not_handed_to_maya(tmp_path):
    dave, maya = Actor("x"), Actor("y", opening="maya here")

    async def scene(s):
        await s.phone.ended.wait()
    s = Scene(tmp_path, [dave, maya], silence=(0.2, 0.4, 0.6)).play(scene)
    assert s.outcome == "done" and "maya here" not in s.tts.texts


def test_a_whole_game_from_daves_hello_to_mayas_goodbye(tmp_path):
    from line.dave import Dave
    from line.maya import Maya
    from tests.test_dave import FIRST, JOB, Script
    dave = Dave(JOB, Script(FIRST, "It'll be a hundred and eighty all up.", "Text me when you're home, mate."), 2)
    maya = Maya(JOB)

    async def scene(s):
        async def turn(text):
            before = len(s.call.events)
            await s.dg.turn(text)
            await s.until(lambda: any(kind == "said" for _, kind, _ in s.call.events[before:]), 15)
            if text == "Okay, thank you.":                      # Maya comes on by herself: let her finish
                await s.until(lambda: "What day did he tell you?" in s.call.events[-1][2])
        s.tts.word_ms = 30                                      # quick speech, so the test is quick too
        await s.until(lambda: hasattr(s, "call") and any(k == "said" for _, k, _ in s.call.events))
        for text in ("My tap is leaking.", "What?", "What time?", "Okay.", "Okay.", "Yes.", "Okay, thank you.",
                     "Thursday.", "Quarter past four.", "One eighty.", "0491 570 157."):
            await turn(text)
        await s.dg.turn("Clear out under the sink.")
        await s.phone.ended.wait()
    s = Scene(tmp_path, [dave, maya]).play(scene)
    assert s.outcome == "done" and maya.caught == 4 and maya.marks["address"] == "half"
    assert "cut off after" not in [k for _, k, _ in s.call.events], s.call.events


def test_words_said_before_a_character_comes_on_are_not_taken_as_an_answer_to_them(tmp_path):
    notice, dave = Actor(opening="this is a notice"), Actor("bye", opening="dave here")
    notice.over = True
    notice.opening = lambda: [Line("this is a notice for you", keep_going=True)]

    async def scene(s):
        await s.until(lambda: s.dg.connections and "this is a notice for you" in s.tts.texts)
        await s.dg.turn("hello is anyone there")
        await s.said("dave here"); await s.dg.turn("my tap leaks"); await s.phone.ended.wait()
    Scene(tmp_path, [notice, dave]).play(scene)
    assert dave.asked == ["my tap leaks"]


def test_a_turn_begun_before_a_character_comes_on_but_finished_after_is_not_their_answer(tmp_path):
    """Deepgram from the US can end a turn late: "hello?" said over the notice must not reach Dave or cut his opening."""
    notice, dave = Actor(opening="this is a notice"), Actor("bye", opening="dave here")
    notice.over = True

    async def scene(s):
        await s.until(lambda: s.dg.connections and "this is a notice" in s.tts.texts)
        await s.dg.tell("StartOfTurn", "hello"); await s.dg.tell("Update", "hello is anyone there")
        await s.until(lambda: "dave here" in s.tts.texts)
        await s.dg.tell("EndOfTurn", "hello is anyone there")
        await s.said("dave here"); await s.dg.turn("my tap leaks"); await s.phone.ended.wait()
    Scene(tmp_path, [notice, dave]).play(scene)
    assert dave.asked == ["my tap leaks"]
    assert dave.history[0] == ("dave here", False)


def test_cutting_in_with_a_voice_that_dips_also_stops_him_within_half_a_second(tmp_path):
    from tests.test_vad import dipping
    actor = Actor(" ".join(["word"] * 50), "ok then")
    took = []

    async def scene(s):
        await s.said("hello there"); await s.dg.turn("tell me")
        await s.until(s.voice_now); await asyncio.sleep(0.5)
        start = len(s.phone.said)
        s.phone.say(dipping())
        await s.until(lambda: not s.voice_now(), 2)
        took.append((len(s.phone.said) - start) * 20)
        await s.dg.turn("wait what day"); await s.phone.ended.wait()
    Scene(tmp_path, [actor]).play(scene)
    assert took[0] <= 500


def test_a_louder_line_reaches_the_phone_louder(tmp_path):
    actor = Actor(Line("one two three four five six"), Line("one two three four five six", volume=1.5), "bye")
    actor.noise = 0
    loud = []

    async def scene(s):
        await s.said("hello there")
        for _ in range(2):
            before = len(s.phone.heard)
            await s.dg.turn("hi")
            n = len(actor.history)
            await s.until(lambda: len(actor.history) > n)
            spoken = [level(f) for f in s.phone.heard[before:] if level(f) > 1000]
            loud.append(sum(spoken) / len(spoken))
        await s.dg.turn("bye"); await s.phone.ended.wait()
    Scene(tmp_path, [actor]).play(scene)
    assert loud[1] > 1.3 * loud[0]


def test_the_go_line_for_someone_ringing_for_help_ends_the_whole_call(tmp_path):
    from line.help import GO
    dave, maya = Actor([GO], "never said", opening="dave here"), Actor("bye now", opening="maya here")

    async def scene(s):
        await s.said("dave here")
        await s.dg.turn("I'm ringing triple zero now")
        await s.phone.ended.wait()
    s = Scene(tmp_path, [dave, maya]).play(scene)
    assert s.outcome == "done" and maya.history == []
