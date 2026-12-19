"""The web door: only Twilio gets in, each socket works once, and the caller always hears why a call ended."""
import asyncio
import logging
import re

import httpx
import pytest
import uvicorn
from twilio.request_validator import RequestValidator

from line.app import create_app
from line.memory import A_DAY
from tests.fake_phone import FakePhone
from tests.fake_providers import FakeCartesia, FakeDeepgram
from tests.test_dave import Script

PUBLIC, AUTH, CALLER = "https://ring.example", "twilio-secret", "+61400000001"


class Door:
    """The real app on a real port, with pretend providers behind it."""
    def __init__(self, tmp_path, model=None, **env):
        self.env = {"PUBLIC_URL": PUBLIC, "TWILIO_AUTH_TOKEN": AUTH, "CALLER_HASH_SECRET": "s", "OPENAI_API_KEY": "k",
                    "DEEPGRAM_API_KEY": "k", "CARTESIA_API_KEY": "k"} | env
        self.tmp, self.model = tmp_path, model or Script("ok")

    async def __aenter__(self):
        self.dg, self.tts = await FakeDeepgram().__aenter__(), await FakeCartesia(word_ms=20).__aenter__()
        self.app = create_app(self.env, data=self.tmp, model=self.model, ears_url=self.dg.url, voice_url=self.tts.url)
        self.server = uvicorn.Server(uvicorn.Config(self.app, port=0, log_level="debug"))
        self.task = asyncio.create_task(self.server.serve())
        while not self.server.started:
            await asyncio.sleep(0.01)
        self.at = f"127.0.0.1:{self.server.servers[0].sockets[0].getsockname()[1]}"
        self.http = httpx.AsyncClient(base_url=f"http://{self.at}")
        return self

    async def __aexit__(self, *_):
        await self.http.aclose()
        self.server.should_exit = True
        await self.task
        await self.dg.__aexit__(); await self.tts.__aexit__()

    async def post(self, path, signed=True, sid="CA1", caller=CALLER):
        form = {"CallSid": sid, "From": caller, "To": "+15550000000"}
        signature = RequestValidator(AUTH).compute_signature(PUBLIC + path, form) if signed is True else signed or ""
        return await self.http.post(path, data=form, headers={"X-Twilio-Signature": signature})

    async def token(self, **kw):
        return re.search(r'name="token" value="([^"]+)"', (await self.post("/voice", **kw)).text)[1]


def run(tmp_path, scene, **kw):
    async def go():
        async with Door(tmp_path, **kw) as door:
            await asyncio.wait_for(scene(door), 20)
    asyncio.run(go())


def test_a_webhook_twilio_did_not_sign_is_refused(tmp_path):
    async def scene(door):
        for path in ("/voice", "/after"):
            for signed in (None, "rubbish", RequestValidator("other").compute_signature(PUBLIC + path, {"CallSid": "CA1"})):
                r = await door.post(path, signed=signed)
                assert r.status_code == 403 and "Stream" not in r.text
        for _ in range(A_DAY + 1):
            await door.post("/voice", signed=None)
        assert "<Stream" in (await door.post("/voice")).text       # and the refused ones didn't use up anyone's calls
    run(tmp_path, scene)


def test_with_no_twilio_secret_set_everything_is_refused(tmp_path):
    async def scene(door):
        form = {"CallSid": "CA1", "From": CALLER}
        signature = RequestValidator("").compute_signature(PUBLIC + "/voice", form)
        assert (await door.http.post("/voice", data=form, headers={"X-Twilio-Signature": signature})).status_code == 403
    run(tmp_path, scene, TWILIO_AUTH_TOKEN="")


def test_a_signed_call_is_sent_to_the_media_socket_without_the_phone_number(tmp_path):
    async def scene(door):
        r = await door.post("/voice")
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
        assert 'url="wss://ring.example/media"' in r.text and 'action="/after"' in r.text
        assert CALLER not in r.text
    run(tmp_path, scene)


@pytest.mark.parametrize("wrong", ["none", "made up", "used twice", "another call", "too old"])
def test_a_socket_without_a_fresh_token_for_this_call_is_closed_before_anything_is_paid_for(tmp_path, wrong):
    async def scene(door):
        token, sid = await door.token(), "CA1"
        if wrong == "none":
            params = {}
        elif wrong == "made up":
            params = {"token": "abc"}
        else:
            params = {"token": token}
        if wrong == "another call":
            sid = "CA2"
        if wrong == "too old":
            door.app.state.clock = lambda: 1e12
        if wrong == "used twice":
            async with FakePhone(f"ws://{door.at}/media", params) as first:
                await asyncio.sleep(0.5)
                assert len(door.dg.connections) == 1
                await first.hang_up()
        before = len(door.dg.connections), len(door.tts.connections)
        async with FakePhone(f"ws://{door.at}/media", params, call_sid=sid) as phone:
            await asyncio.wait_for(phone.ended.wait(), 3)
        assert (len(door.dg.connections), len(door.tts.connections)) == before
    run(tmp_path, scene)


def test_a_socket_that_says_nothing_is_closed(tmp_path):
    from websockets.asyncio.client import connect

    async def scene(door):
        door.app.state.hello_within = 0.3
        async with connect(f"ws://{door.at}/media") as ws:
            await asyncio.wait_for(ws.wait_closed(), 3)
        async with connect(f"ws://{door.at}/media") as ws:
            await ws.send("rubbish")
            await asyncio.wait_for(ws.wait_closed(), 3)
    run(tmp_path, scene)


def test_a_whole_call_through_the_door_says_it_is_ai_then_dave_answers_and_the_result_is_kept(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)

    async def scene(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            async def hears(text):
                while not any(text in t for t in door.tts.texts):
                    await asyncio.sleep(0.02)
                await asyncio.sleep(0.8)
            await hears("Dave here"); await door.dg.turn("Okay bye!")
            await hears("Maya will give you the rest")             # and he goes: no fact thrown after a caller who's leaving
            await hears("What day did he")
            for _ in range(5):
                await door.dg.turn("I don't know."); await asyncio.sleep(0.8)
            await asyncio.wait_for(phone.ended.wait(), 15)      # she stays for questions; 8 s of quiet and she says bye
        assert "AI" in door.tts.texts[0] and "Dave here" in door.tts.texts[1]
        after = (await door.post("/after")).text
        assert "<Hangup" in after and "<Say" not in after
        door.tts.requests.clear()
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token(sid="CA2")}, call_sid="CA2"):
            await asyncio.sleep(1.5)
        assert any("last time" in t.lower() for t in door.tts.texts)             # he remembers them, in whichever words
    run(tmp_path, scene)
    assert CALLER not in caplog.text and CALLER[1:] not in caplog.text
    for f in tmp_path.rglob("*"):
        assert f.is_dir() or CALLER[1:].encode() not in f.read_bytes()


def test_a_call_that_breaks_ends_with_twilio_saying_sorry(tmp_path):
    async def scene(door):
        door.tts.refuse = True
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            await asyncio.wait_for(phone.ended.wait(), 5)
        assert "<Say" in (await door.post("/after")).text
    run(tmp_path, scene)


def test_twilio_also_says_sorry_for_a_call_we_know_nothing_about(tmp_path):
    async def scene(door):
        assert "<Say" in (await door.post("/after", sid="CA-after-a-restart")).text
    run(tmp_path, scene)


def test_the_sixth_call_of_the_day_is_told_so_kindly_and_costs_nothing(tmp_path):
    async def scene(door):
        for i in range(A_DAY):
            assert "<Stream" in (await door.post("/voice", sid=f"CA{i}")).text
        r = (await door.post("/voice", sid="CA-sixth")).text
        assert "<Say" in r and "tomorrow" in r and "<Stream" not in r
    run(tmp_path, scene)


def test_the_server_can_be_checked_without_a_call(tmp_path):
    async def scene(door):
        assert (await door.http.get("/health")).json() == {"ok": True, "model": "ok"}
        assert (await door.http.get("/docs")).status_code == 404
    run(tmp_path, scene)


class Broke:
    """A model with no credit: every request fails, as in real call 70."""
    health = "failing"

    async def write(self, messages):
        raise ConnectionError
        yield


def test_health_says_when_the_model_is_failing(tmp_path):
    async def scene(door):
        assert (await door.http.get("/health")).json() == {"ok": True, "model": "failing"}
    run(tmp_path, scene, model=Broke())


def test_a_call_on_a_dead_model_still_goes_and_its_failures_are_counted_without_words(tmp_path):
    import json
    import sqlite3

    async def scene(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            while not any("Dave here" in t for t in door.tts.texts):
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.8)
            await door.dg.turn("my tap is leaking")
            while len(door.tts.texts) < 2:
                await asyncio.sleep(0.02)
            await phone.hang_up()
        await asyncio.sleep(0.5)
    run(tmp_path, scene, model=Broke())
    picks, = sqlite3.connect(tmp_path / "calls.db").execute("SELECT picks FROM calls").fetchone()
    assert json.loads(picks)["model_failures"] >= 1
    run(tmp_path, scene)


def test_a_call_through_the_door_keeps_both_sides_words(tmp_path):
    from line.memory import Memory

    async def scene(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            while not any("Dave here" in t for t in door.tts.texts):
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.8)
            await door.dg.turn("my tap is leaking, call me on 0400 000 001")
            await asyncio.sleep(1)
            await phone.hang_up()
        await asyncio.sleep(0.5)
    run(tmp_path, scene)
    kept = Memory(tmp_path / "calls.db", "s").words(1)
    assert any(who == "caller" and "my tap is leaking" in w for _, who, w in kept)
    assert any("Dave here" in w for _, who, w in kept if who != "caller")
    assert any(who == "voice starts" and w == "" for _, who, w in kept)       # for scripts/real_latency.py
    assert "0400" not in repr(kept)
