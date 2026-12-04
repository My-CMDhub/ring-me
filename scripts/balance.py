"""Can every word Dave says be heard over the site? Compares his voice with the noise, 20 ms at a time, before and after levelling.

    .venv/bin/python scripts/balance.py        writes results/balance.json

Only slices within 30 dB of his loudest count as speech: below that it's breath and the ends of words. Levels in dB below full scale.
"""
import asyncio
import json
import math
import os
import struct
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from line.dave import LEVELS, LOUDER, Dave
from line.job import make_job, plain, rough
from line.mixer import Leveller, site_noise
from line.spend import Meter
from line.voice import Voice


def slices(pcm):
    v = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    return [math.sqrt(sum(x * x for x in v[i:i + 160]) / 160) for i in range(0, len(v) - 159, 160)]


def db(x):
    return round(20 * math.log10(max(x, 1) / 32768), 1)


def at(values, share):
    return sorted(values)[int(share * (len(values) - 1))]


async def main():
    load_dotenv(ROOT / ".env")
    voice, job = Voice(os.environ["CARTESIA_API_KEY"], Meter(ROOT / "data/spend.json")), make_job(20261205)
    texts = ["Yeah g'day, Dave here! Sorry mate, I'm on a job, bit loud. What's going on?", rough(job, ("day", "time"), 1),
             rough(job, ("price",), 1), rough(job, ("address",), 0), plain(job, "task", 0)]
    noise, rows, took, seconds = slices(site_noise()), [], 0, 0
    for n, level in LEVELS.items():
        said = [b"".join([g async for g in voice.say(t, Dave.voice, level.speed) if isinstance(g, bytes)]) for t in texts]
        began = time.perf_counter()
        levelled = [Leveller()(pcm) for pcm in said]
        took, seconds = took + time.perf_counter() - began, seconds + sum(map(len, said)) / 16000
        raw = [(a, b) for x, y in zip(said, levelled) for a, b in zip(slices(x), slices(y))]
        speech = [(a, b) for a, b in raw if a > max(x for x, _ in raw) / 32]
        hum, hammer = at(noise, .5) * level.noise, at(noise, .95) * level.noise
        row = {"level": n, "noise_setting": level.noise, "usual_noise_db": db(hum), "hammer_db": db(hammer), "slices_of_speech": len(speech)}
        for name, which in (("before_levelling", 0), ("after_levelling", 1)):
            v = [s[which] for s in speech]
            row[name] = {"soft_db": db(at(v, .1)), "middle_db": db(at(v, .5)), "loud_db": db(at(v, .95)),
                         "share_under_the_usual_noise": round(sum(x < hum for x in v) / len(v), 3), "share_under_a_hammer_hit": round(sum(x < hammer for x in v) / len(v), 3)}
        rows.append(row)
        print(json.dumps(row))
    await voice.close()
    again = [db(math.sqrt(sum(s * s for s in slices(Leveller(g)(said[1]))) / len(slices(said[1])))) for g in LOUDER]
    out = {"what": "Dave's voice against the site noise, 20 ms at a time, before phone coding. Synthetic, not a real phone.",
           "when": datetime.now().astimezone().isoformat(timespec="minutes"), "lines": texts, "levels": rows,
           "said_once_then_louder_twice_db": again, "levelling_costs_ms_per_second_of_speech": round(1000 * took / seconds, 1)}
    print(again, out["levelling_costs_ms_per_second_of_speech"])
    (ROOT / "results/balance.json").write_text(json.dumps(out, indent=1))


asyncio.run(main())
