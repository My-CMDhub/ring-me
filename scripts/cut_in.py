"""How quickly the local detector notices somebody cutting in, for real synthetic voices and different settings. Offline, no call.

    .venv/bin/python scripts/cut_in.py        writes results/cut_in.json

Each phrase is said by three Cartesia voices. For each setting: the milliseconds from the first sound to Dave holding his tongue.
"""
import asyncio
import json
import os
import struct
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

from line.mixer import ULAW
from line.spend import Meter
from line.vad import PCM, VoiceDetector
from line.voice import Voice

VOICES = {"Krishna, slight Indian accent": "c63361f8-d142-4c62-8da7-8f8149d973d6", "Justin, Singaporean accent": "df38a4f6-5d10-4fe7-b268-952aef25d76a",
          "Eleanor": "7d7d769c-5ab1-4dd5-bb17-ec8d4b69d03d"}
CUTS_IN = ["Wait, sorry, what number?", "Sorry, what time?", "No, stop.", "Excuse me, what's your mobile?", "Hang on, what day?", "What was the price?"]
LISTENS = ["Mm-hmm.", "Yeah.", "Okay.", "Uh-huh.", "Right.", "Yeah, yeah."]
SETTINGS = [(strict, sure_after) for strict in (3, 2) for sure_after in (8, 10, 12, 15, 18, 22)]


def at_phone_level(pcm):
    """The voices differ tenfold in loudness. Real calls don't, so bring each to the same peak."""
    v = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    gain = 12000 / max(map(abs, v))
    return bytes(ULAW[int(x * gain) + 32768] for x in v)


def held_after(slices, strict, sure_after):
    """Milliseconds from the first sound until he'd hold, or None."""
    detector, first = VoiceDetector(strict=strict, sure_after=sure_after), None
    for i, s in enumerate(slices):
        if first is None and sum(abs(PCM[b]) for b in s) / 160 > 300:
            first = i
        detector.hear(s)
        if detector.sure and first is not None:
            return (i - first + 1) * 20
    return None


async def main():
    load_dotenv(ROOT / ".env")
    voice, recorded = Voice(os.environ["CARTESIA_API_KEY"], Meter(ROOT / "data/spend.json")), []
    for name, vid in VOICES.items():
        for text in CUTS_IN + LISTENS:
            pcm = b"".join([g async for g in voice.say(text, vid) if isinstance(g, bytes)])
            ulaw = at_phone_level(pcm) + b"\xff" * 1600
            recorded.append((name, text, [ulaw[i:i + 160] for i in range(0, len(ulaw) - 159, 160)]))
    await voice.close()
    rows = []
    for setting in SETTINGS:
        cut = [held_after(s, *setting) for _, t, s in recorded if t in CUTS_IN]
        listen = [held_after(s, *setting) for _, t, s in recorded if t in LISTENS]
        found = sorted(c for c in cut if c is not None)
        rows.append({**dict(zip(("strictness", "sure_after_slices"), setting)), "cut_ins": len(cut), "held": len(found), "held_within_500_ms": sum(c <= 500 for c in found),
                     "median_ms": found[len(found) // 2] if found else None, "slowest_ms": found[-1] if found else None,
                     "listening_noises": len(listen), "listening_noises_that_also_held_him": sum(h is not None for h in listen)})
        print(rows[-1])
    (ROOT / "results/cut_in.json").write_text(json.dumps({
        "what": "Local voice detector on synthetic speech at phone quality. The time is from first sound to hold, without the network or a real phone.",
        "when": datetime.now().astimezone().isoformat(timespec="minutes"), "voices": list(VOICES), "cut_ins": CUTS_IN, "listening_noises": LISTENS,
        "settings": rows}, indent=1))


asyncio.run(main())
