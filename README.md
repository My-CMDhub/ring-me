# Ring Me

**A practice line for phone calls.** *Early build: whole calls work from a pretend phone. There's no real number yet.*

A phone call is harder in a second language. You can't see a face, the line is noisy, and nobody slows down. So you ring
Dave first: a busy tradie on a loud building site. Get five facts out of him before he hangs up: the day, the time, the
price, his mobile number, and the one thing he needs from you.

Say "what?" and he shouts the same thing again, and gets a bit more fed up each time. Ask "sorry, what time on Thursday?" and you get a straight answer.

## How it works

Code makes five facts for each call, says every one of them, decides how Dave repeats himself, and marks the answers Maya gets.
The model only writes Dave's small talk, and each line is checked before it's spoken.

| File | Job |
|---|---|
| `line/app.py` | Twilio's webhook and the media socket, and the web page that calls Dave from a browser (`line/web/`) |
| `line/call.py`, `line/mixer.py`, `line/vad.py` | The live call: 20 ms slices of voice and site noise, and noticing when you cut in |
| `line/dave.py`, `line/maya.py`, `line/job.py` | The two characters and the five facts |
| `line/ears.py`, `line/voice.py` | Deepgram Flux and Cartesia |
| `line/memory.py`, `line/spend.py` | Call limits without keeping phone numbers, and a spending limit |

`results/` holds the measurements, failures included. `scripts/` made them.

## Run the tests

```bash
uv venv --python 3.13 && uv pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

Calls are remembered in a SQLite file, or in Postgres when `DATABASE_URL` is set. The Postgres tests are skipped if it isn't installed.

## License

[MIT](LICENSE). `line/web/twilio.min.js` is Twilio's Voice JavaScript SDK 2.19.1, under the Apache License 2.0 (`line/web/TWILIO_VOICE_SDK_LICENSE`).
