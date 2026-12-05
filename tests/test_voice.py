"""Cartesia: a sentence becomes sound with word times, and trouble is retried once or admitted."""
import asyncio
from contextlib import aclosing

import pytest

from line.spend import Meter, OverBudget, voice_cost
from line.voice import Voice, VoiceLost
from tests.fake_providers import FakeCartesia


def run(scene, tmp_path, limit=3.0):
    async def go():
        async with FakeCartesia() as server:
            voice = Voice("secret-key", Meter(tmp_path / "s.json", limit), url=server.url, patience=0.3)
            try:
                await asyncio.wait_for(scene(server, voice), 8)
            finally:
                await voice.close()
        return server, voice
    return asyncio.run(go())


async def say(voice, text, **kw):
    sound, words = b"", []
    async for got in voice.say(text, "dave-voice", **kw):
        if isinstance(got, bytes):
            sound += got
        else:
            words += got
    return sound, words


def test_a_sentence_becomes_8_khz_sound_with_the_time_each_word_ends(tmp_path):
    async def scene(server, voice):
        sound, words = await say(voice, "Thursday arvo mate", speed=1.3)
        assert len(sound) == 3 * 1600                     # 3 words of 100 ms, 16-bit
        assert [w for w, _ in words] == ["Thursday", "arvo", "mate"]
        assert [round(t, 3) for _, t in words] == [0.1, 0.2, 0.3]
    server, voice = run(scene, tmp_path)
    r = server.requests[0]
    assert server.headers[0]["X-API-Key"] == "secret-key" and "secret-key" not in server.paths[0]
    assert r["model_id"] == "sonic-3" and r["voice"] == {"mode": "id", "id": "dave-voice"}
    assert r["output_format"] == {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 8000}
    assert r["generation_config"] == {"speed": 1.3} and r["add_timestamps"] is True
    assert voice.meter.total == pytest.approx(voice_cost("Thursday arvo mate"))


@pytest.mark.parametrize("trouble", ["drop", "hang", "error"])
def test_trouble_before_any_sound_is_tried_once_more(tmp_path, trouble):
    async def scene(server, voice):
        server.trouble = [trouble]
        sound, _ = await say(voice, "Thursday arvo mate")
        assert len(sound) == 3 * 1600
        assert len(server.requests) == 2
        assert len(server.connections) == (1 if trouble == "error" else 2)     # a line that went quiet isn't trusted again
    run(scene, tmp_path)


def test_trouble_twice_is_admitted(tmp_path):
    async def scene(server, voice):
        server.trouble = ["drop", "hang"]
        with pytest.raises(VoiceLost):
            await say(voice, "Thursday arvo mate")
    run(scene, tmp_path)


def test_a_drop_halfway_through_is_not_said_again_from_the_start(tmp_path):
    async def scene(server, voice):
        server.trouble = ["drop halfway"]
        with pytest.raises(VoiceLost):
            await say(voice, "Thursday arvo mate")
        assert len(server.requests) == 1
        sound, _ = await say(voice, "you there")           # and the next sentence still works
        assert len(sound) == 2 * 1600
    run(scene, tmp_path)


def test_a_sentence_cut_short_is_cancelled_and_never_leaks_into_the_next(tmp_path):
    async def scene(server, voice):
        async with aclosing(voice.say("one two three four five", "v")) as sound:
            async for got in sound:
                if isinstance(got, bytes):
                    break
        sound, words = await say(voice, "new line")
        assert [w for w, _ in words] == ["new", "line"] and len(sound) == 2 * 1600
        assert server.cancelled == [server.requests[0]["context_id"]]
    run(scene, tmp_path)


def test_no_money_means_no_request(tmp_path):
    async def scene(server, voice):
        with pytest.raises(OverBudget):
            await say(voice, "Thursday arvo mate")
        assert server.requests == []
    run(scene, tmp_path, limit=0.0001)


def test_a_feeling_is_sent_only_when_there_is_one(tmp_path):
    async def scene(server, voice):
        await say(voice, "hello there")
        await say(voice, "hello there", emotion="frustrated")
    server, _ = run(scene, tmp_path)
    plain, cross = [r["generation_config"] for r in server.requests]
    assert "emotion" not in plain and cross["emotion"] == "frustrated"
