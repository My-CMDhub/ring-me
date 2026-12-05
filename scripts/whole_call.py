"""One whole call through the real web door with the real providers, rung by the pretend phone. No real phone rings.

    .venv/bin/python scripts/whole_call.py        writes data/whole-call.wav and results/whole_call.json

Another Cartesia voice plays a caller who is vague three times in a row, then asks exactly, says mm-hm once, and cuts in once.
Left channel: the caller. Right channel: what they'd hear. Times come from those two channels on one clock, so they include
everything except the phone network.
"""
import asyncio
import json
import os
import struct
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import httpx
import uvicorn
from dotenv import load_dotenv
from twilio.request_validator import RequestValidator

import line.app as app
from line.call import Call
from line.job import WORDS, make_job, plain
from line.mixer import ULAW
from line.spend import Meter
from line.vad import PCM
from line.voice import Voice
from tests.fake_phone import SILENCE, TICK, FakePhone

CALLER = "c63361f8-d142-4c62-8da7-8f8149d973d6"         # Cartesia's Krishna, "slight Indian accent", raised to phone loudness
PUBLIC, SECRET = "https://pretend.example", "not-a-real-secret"
seen = {}


def remember(name, make):
    def made(*a, **kw):
        seen[name] = make(*a, **kw)
        return seen[name]
    return made


def script(job):
    """(what the caller says, how). "after" waits for Dave to finish; a number starts that many seconds into his reply."""
    price = "one hundred and forty" if job.price != 140 else "one hundred and fourteen"
    return [
        ("Hello, my kitchen tap is leaking. Can you come and fix it, please?", "after"),
        ("What?", "after"),
        ("Sorry, I cannot hear you.", "after"),
        ("Sorry, can you repeat that?", "after"),
        ("The time.", "after"),
        ("And what day?", "after"),
        ("Okay. How long have you been a plumber?", "after"),
        ("Mm-hmm.", 1.0),
        ("Okay, good.", "after"),
        ("Wait, sorry, what was the number of the house?", 1.2),
        ("Okay, thank you.", "after"),
        ("Sorry, what do I need to do?", "after"),
        ("Okay, thank you very much.", "after"),
        (f"He said {job.day}.", "after"),
        (plain(job, "time", 2), "after"),
        (f"I think it was {price} dollars.", "after"),
        (f"{WORDS[job.number]} {job.street}.", "after"),
        (f"He wants me to {job.task}.", "after"),
    ]


async def speak(voice, text):
    sound = b"".join([got async for got in voice.say(text, CALLER) if isinstance(got, bytes)])
    v = struct.unpack(f"<{len(sound) // 2}h", sound)
    gain = 12000 / max(map(abs, v))
    return bytes(ULAW[int(x * gain) + 32768] for x in v)


def voiced(slices, loud=300):
    return [sum(abs(PCM[b]) for b in s) / 160 > loud for s in slices]


def replies(call):
    return sum(what == "said" or what == "cut off after" and bool(words) for _, what, words in call.events)


async def quiet(phone, call, answers, seconds=0.7):
    """Wait until they've answered, then until nobody has talked for a moment, or the call ends."""
    patience = time.monotonic() + 12
    while replies(call) < answers and time.monotonic() < patience and not phone.ended.is_set():
        await asyncio.sleep(0.02)
    since = time.monotonic()
    while time.monotonic() - since < seconds and not phone.ended.is_set():
        if phone.speaking or call._mixer.talking or call._replying():
            since = time.monotonic()
        await asyncio.sleep(0.02)


async def main():
    load_dotenv(".env")
    env = dict(os.environ) | {"PUBLIC_URL": PUBLIC, "TWILIO_AUTH_TOKEN": SECRET}
    meter = Meter("data/spend.json")
    before, scratch = meter.total, ROOT / "data/whole-call"
    app.Call, app.make_job = remember("call", Call), remember("job", lambda seed: make_job(20261205))
    voice = Voice(env["CARTESIA_API_KEY"], meter)
    lines = [(text, when, await speak(voice, text)) for text, when in script(make_job(20261205))]
    await voice.close()

    scratch.mkdir(parents=True, exist_ok=True)
    (scratch / "spend.json").unlink(missing_ok=True)
    (scratch / "spend.json").symlink_to("../spend.json")        # the door spends from the same three dollars
    (scratch / "calls.db").unlink(missing_ok=True)
    web = app.create_app(env, data=scratch)
    server = uvicorn.Server(uvicorn.Config(web, port=0, log_level="info"))
    running = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    at = f"127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    form = {"CallSid": "CApretend", "From": "anonymous", "To": "nobody"}
    sign = RequestValidator(SECRET).compute_signature
    async with httpx.AsyncClient(base_url=f"http://{at}") as http:
        twiml = (await http.post("/voice", data=form, headers={"X-Twilio-Signature": sign(PUBLIC + "/voice", form)})).text
        token = twiml.split('name="token" value="')[1].split('"')[0]
        turns = []
        async with FakePhone(f"ws://{at}/media", {"token": token}, call_sid="CApretend") as phone:
            while "call" not in seen:
                await asyncio.sleep(0.02)
            call, began = seen["call"], time.monotonic()
            offset = began - call._began
            while not any(what == "said" and "Dave here" in words for _, what, words in call.events):
                await asyncio.sleep(0.02)
            answers = 0
            for text, when, sound in lines:
                if when == "after":
                    await quiet(phone, call, answers)
                else:
                    while not call._mixer.talking and not phone.ended.is_set():
                        await asyncio.sleep(0.02)
                    await asyncio.sleep(when)
                if phone.ended.is_set():
                    break
                turns.append({"said": text, "when": when, "slice": len(phone.said), "slices": len(sound) // 160})
                phone.say(sound)
                answers = replies(call) + (text != "Mm-hmm.")
                await asyncio.sleep(len(sound) / 8000)
            try:
                await asyncio.wait_for(phone.ended.wait(), 60)
            except TimeoutError:
                print("the call didn't end by itself")
            after = (await http.post("/after", data=form, headers={"X-Twilio-Signature": sign(PUBLIC + "/after", form)})).text
    server.should_exit = True
    await running

    said, heard = phone.said, phone.heard
    with wave.open("data/whole-call.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"".join(struct.pack("<hh", PCM[a], PCM[b]) for s, h in zip(said, heard) for a, b in zip(s, h)))
    for t in turns:
        sounds = [i for i, v in enumerate(voiced(said[t["slice"]:t["slice"] + t["slices"]])) if v]
        t["starts"] = round((t["slice"] + (sounds[0] if sounds else 0)) * TICK, 2)
        t["ends"] = round((t["slice"] + (sounds[-1] + 1 if sounds else t["slices"])) * TICK, 2)
        del t["slice"], t["slices"]
    events = [{"at": round(at - offset, 2), "what": what, "words": words} for at, what, words in call.events]
    maya = call._cast[-1]
    answered, stopped = [], []
    for t in turns:
        nxt = next((e for e in events if e["at"] > t["ends"] and e["what"] == "voice starts"), None)
        if t["when"] == "after" and nxt and nxt["at"] - t["ends"] < 6:
            answered.append({"said": t["said"], "seconds": round(nxt["at"] - t["ends"], 2)})
        elif t["when"] != "after":
            stop = next((e for e in events if e["at"] > t["starts"] and e["what"] in ("holds", "cut off after")), None)
            on = next((e for e in events if stop and e["at"] >= stop["at"] and e["what"] in ("carries on", "cut off after")), None)
            stopped.append({"said": t["said"], "silent_after_s": round(stop["at"] - t["starts"], 2) if stop and stop["at"] < t["ends"] + 1 else None,
                            "then": on and on["what"]})
    dave_from = next(e["at"] for e in events if "Dave here" in e["words"])
    dave_to = next(e["at"] for e in events if e["what"] == "said" and "gotta run" in e["words"])
    noise = heard[int(dave_from / TICK):int(dave_to / TICK)]
    out = {"what": "One whole call: real Deepgram Flux, gpt-5.6-luna and Cartesia sonic-3, through the real web door, from a pretend phone.",
           "not_tested": "A real phone, the phone network, a real person, or how it sounds.", "when": datetime.now().astimezone().isoformat(timespec="minutes"),
           "length_s": round(len(heard) * TICK, 1), "outcome_twiml": after, "cost_usd": round(meter.total - before, 4),
           "job": vars(call._cast[1].job), "level": 2, "marks": maya.marks, "answers_as_heard_by_deepgram": maya.answers,
           "seconds_from_the_caller_finishing_to_a_voice_starting": answered, "median_s": sorted(a["seconds"] for a in answered)[len(answered) // 2],
           "cutting_in": stopped, "site_noise": {"slices_while_dave_is_on": len(noise), "missing": sum(h == SILENCE for h in noise)},
           "caller": turns, "events": events}
    Path("results/whole_call.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for e in sorted([(t["starts"], "> " + t["said"], f"(ends {t['ends']})") for t in turns]
                    + [(e["at"], "   " + e["what"], e["words"]) for e in events], key=lambda e: e[0]):
        print(f"{e[0]:7.2f} {e[1]} {e[2]}")
    print(json.dumps({k: out[k] for k in ("length_s", "cost_usd", "marks", "median_s", "seconds_from_the_caller_finishing_to_a_voice_starting", "cutting_in", "site_noise", "outcome_twiml")}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
