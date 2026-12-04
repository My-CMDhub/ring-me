"""Deepgram Flux: audio goes in, turns come out, and a dropped connection is survived or admitted."""
import asyncio

import pytest

from line.ears import Ears, EarsLost
from line.job import STREETS
from line.spend import Meter, OverBudget, speech_cost
from tests.fake_providers import FakeDeepgram


def run(scene, tmp_path, limit=3.0):
    async def go():
        async with FakeDeepgram() as server:
            ears = Ears("secret-key", Meter(tmp_path / "s.json", limit), url=server.url)
            try:
                await asyncio.wait_for(scene(server, ears), 8)
            finally:
                await ears.close()
        return server, ears
    return asyncio.run(go())


async def take(ears, n):
    got = []
    async for e in ears.events():
        got.append(e)
        if len(got) == n:
            return got


def test_a_turn_comes_out_with_its_words(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        t = asyncio.create_task(take(ears, 3))
        await server.turn("what time on Thursday?")
        assert await t == [("StartOfTurn", "what"), ("Update", "what time on Thursday?"), ("EndOfTurn", "what time on Thursday?")]
    server, _ = run(scene, tmp_path)
    assert server.headers[0]["Authorization"] == "Token secret-key"
    assert "secret-key" not in server.paths[0]
    for wanted in ("model=flux-general-en", "encoding=mulaw", "sample_rate=8000", "mip_opt_out=true"):
        assert wanted in server.paths[0]


def test_phone_audio_arrives_whole_in_80_ms_pieces(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        for i in range(8):
            await ears.hear(bytes([i]) * 160)
        await asyncio.sleep(0.1)
        assert server.audio == b"".join(bytes([i]) * 160 for i in range(8))
    run(scene, tmp_path)


def test_a_dropped_connection_comes_back_and_says_so(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        t = asyncio.create_task(take(ears, 3))
        await server.tell("StartOfTurn", "so")
        await asyncio.sleep(0.05)
        await server.drop()
        while len(server.connections) < 2:
            await asyncio.sleep(0.02)
        await ears.hear(b"\x01" * 640)
        await server.tell("EndOfTurn", "hello")
        assert await t == [("StartOfTurn", "so"), ("Reconnected", ""), ("EndOfTurn", "hello")]
    run(scene, tmp_path)


def test_when_it_cannot_come_back_it_raises_instead_of_going_deaf(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        t = asyncio.create_task(take(ears, 1))
        await asyncio.sleep(0.05)
        server.refuse = True
        await server.drop()
        await ears.hear(b"\x01" * 640)          # audio meanwhile is lost, not fatal
        with pytest.raises(EarsLost):
            await t
    run(scene, tmp_path)


def test_a_line_that_keeps_dropping_is_given_up(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        t = asyncio.create_task(take(ears, 99))
        while not t.done():
            await server.drop()
        with pytest.raises(EarsLost):
            t.result()
        assert len(server.connections) <= 4
    run(scene, tmp_path)


def test_no_first_connection_is_an_error_that_does_not_show_the_key(tmp_path):
    async def scene(server, ears):
        server.refuse = True
        with pytest.raises(EarsLost) as e:
            await ears.connect()
        assert "secret-key" not in str(e.value)
    run(scene, tmp_path)


def test_listening_is_paid_for_by_the_minute_and_the_unused_part_comes_back(tmp_path):
    async def scene(server, ears):
        await ears.connect()
        assert ears.meter.total == pytest.approx(speech_cost(60))
        for _ in range(50 * 61):
            await ears.hear(b"\xff" * 160)
        assert ears.meter.total == pytest.approx(speech_cost(120))
    server, ears = run(scene, tmp_path)
    assert ears.meter.total == pytest.approx(speech_cost(61), abs=1e-6)
    assert server.closed_politely


def test_no_money_means_no_connection(tmp_path):
    async def scene(server, ears):
        with pytest.raises(OverBudget):
            await ears.connect()
        assert server.connections == []
    run(scene, tmp_path, limit=0.001)


def test_it_is_told_every_street_name_so_the_hint_never_favours_the_right_answer(tmp_path):
    async def scene(server, ears):
        await ears.connect()
    server, _ = run(scene, tmp_path)
    for street in STREETS:
        assert "keyterm=" + street.replace(" ", "%20") in server.paths[0]


def test_sound_before_the_connection_is_up_is_dropped_and_not_paid_for(tmp_path):
    async def scene(server, ears):
        await ears.hear(b"\xff" * 640)
        assert ears.meter.total == 0
    run(scene, tmp_path)
