# Ring Me

**A practice line for phone calls. Ring Dave before you ring the real one.**

A phone call is harder in a second language. You can't see a face, the line is noisy, and nobody slows down. Ring Me lets you
have that call first, where a mistake costs nothing.

You ring Dave, a busy plumber on a loud building site, about a leaking tap. Get five things out of him: the day, the time, the
price, his mobile number, and the one thing he needs you to do. Then Maya from his office comes on, asks what you caught, and
tells you what you missed.

**Dave is difficult on purpose.** Say "what?" and he shouts the same thing again, gets a bit more fed up, and in the end asks "Which bit, mate?". Ask for
the exact thing you missed ("Sorry, what time?") and he tells you plainly. That is the skill you take to the real call.

Entry for the Twilio Voice AI Hackathon, Track 2 (Voice-First NPC). **Ring it: +1 (442) 255-3283** (44-CALL-DAVE).
Dave and Maya are AI characters, and the call says so. We keep a text record of the call, with phone numbers removed, never the sound.

## How it works

- **Twilio Media Streams** carries the call. Our server mixes Dave's voice with building-site noise made in code and sends it
  back in 20 ms slices, so when you talk over him with real words he stops at once, and we know which words you actually heard.
- **Deepgram Flux** hears you. **Cartesia** gives Dave and Maya their voices. An OpenAI model writes what they say.
- **Code owns the facts.** Each call gets its own five facts, kept in code. The model reads the recent conversation and a card
  code writes each turn, and writes most replies in its own words. It is told to write each fact only as a placeholder ({DAY},
  {PRICE}, {MOBILE}…): code fills each one with the exact value and paces the mobile number; a right value it writes out anyway
  is turned back into its placeholder, and a wrong one is caught. Every sentence is checked against the facts and a fixed
  "world" (who Dave and Maya are, how the business works) before it is spoken. When a caller reads a fact back, the model notes
  what they said and code checks it against the booking and says right or wrong. Code itself answers a bare "what?" and a
  caller in trouble. Maya's marks are made by code, never by the model.
- **Tested as whole text calls.** `scripts/bench.py` runs whole calls against AI-played callers, mostly in broken English, and
  an AI judge grades every reply. We test the judge on 15 known turns, 8 of them bad replies from real calls
  (`tests/bench_fixtures.json`, result in `results/bench_calibration.json`). Bench results are in `results/bench_*.json`.
- **Dave remembers you**, by a scrambled version of your number, and the next call can be harder or easier, depending on how
  you did. Each call has new facts, and a returning caller gets a different mobile, site story and mood, so the call doesn't
  turn into a recording.

| File | Job |
|---|---|
| `line/app.py` | Twilio's webhook, the media socket, and a page that rings Dave from a browser (`line/web/`) |
| `line/call.py`, `line/mixer.py`, `line/vad.py` | The live call: 20 ms slices of voice and noise, cutting in, silence |
| `line/free_dave.py`, `line/free_maya.py`, `line/world.py` | The two characters, the card each turn, and the world they share |
| `line/slots.py` | Placeholders: code fills them, checks the model's sentences, and reads what the caller said back |
| `line/dave.py`, `line/maya.py`, `line/job.py` | Facts, checks, marking, and the older scripted versions of both characters |
| `line/help.py` | A fixed reply for a caller in real trouble, before anything else |
| `line/ears.py`, `line/voice.py` | Deepgram Flux and Cartesia |
| `line/memory.py`, `line/spend.py` | Call limits and memory without keeping phone numbers, and a spending limit |

`results/` holds the measurements, failed runs included. `scripts/` made them.

## Run it

```bash
uv venv --python 3.13 && uv pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

To run the line yourself, copy `.env.example` to `.env`, fill in the keys, and start
`.venv/bin/uvicorn --factory line.app:create_app --workers 1`. Calls are remembered in a SQLite file, or in Postgres when `DATABASE_URL`
is set; the Postgres tests are skipped if it isn't installed.

## License

[MIT](LICENSE). `line/web/twilio.min.js` is Twilio's Voice JavaScript SDK 2.19.1, under the Apache License 2.0 (`line/web/TWILIO_VOICE_SDK_LICENSE`).
