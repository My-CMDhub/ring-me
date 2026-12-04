"""The pretend phone speaks Twilio's messages over a real socket and records what a caller would hear."""
import asyncio
import base64
import json

from websockets.asyncio.server import serve

from line.mixer import Mixer, site_noise
from tests.fake_phone import FakePhone, SILENCE


async def noisy_server(ws, seen):
    """The smallest thing that answers a phone: steady noise until the caller hangs up."""
    async def talk():
        mixer = Mixer(site_noise(seconds=1))
        while True:
            await ws.send(json.dumps({"event": "media", "streamSid": "MZ1",
                                      "media": {"payload": base64.b64encode(mixer.next_frame()).decode()}}))
            await asyncio.sleep(0.02)
    sender = asyncio.create_task(talk())
    async for message in ws:
        seen.append(json.loads(message))
    sender.cancel()


def run(scene):
    async def go():
        seen = []
        async with serve(lambda ws: noisy_server(ws, seen), "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            return await asyncio.wait_for(scene(f"ws://127.0.0.1:{port}"), 10), seen
    return asyncio.run(go())


def test_a_call_connects_and_hears_steady_noise():
    async def scene(url):
        async with FakePhone(url) as phone:
            await asyncio.sleep(1)
        return phone
    phone, _ = run(scene)
    noisy = [f for f in phone.heard if f != SILENCE]
    assert 40 <= len(phone.heard) <= 55
    assert len(noisy) >= 0.8 * len(phone.heard)


def test_it_sends_what_twilio_sends_in_twilios_order():
    async def scene(url):
        async with FakePhone(url, params={"token": "abc"}) as phone:
            phone.say(b"\x10" * 320)
            await asyncio.sleep(0.3)
            await phone.hang_up()
        return phone
    _, seen = run(scene)
    assert [m["event"] for m in seen[:3]] == ["connected", "start", "media"]
    assert seen[1]["start"]["customParameters"] == {"token": "abc"}
    assert seen[1]["start"]["mediaFormat"] == {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}
    assert seen[-1]["event"] == "stop"
    audio = [base64.b64decode(m["media"]["payload"]) for m in seen if m["event"] == "media"]
    assert all(len(a) == 160 for a in audio)
    assert audio.count(b"\x10" * 160) == 2
    assert SILENCE in audio                  # a real phone line keeps sending while nobody talks


def test_it_notices_when_the_other_end_hangs_up():
    async def go():
        async def hang_up(ws):
            await ws.recv()
        async with serve(hang_up, "127.0.0.1", 0) as server:
            async with FakePhone(f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}") as phone:
                await asyncio.wait_for(phone.ended.wait(), 2)
    asyncio.run(go())
