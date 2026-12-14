"""Dave rings one tester who has said yes (testers in Australia shouldn't pay to ring a US number).

    .venv/bin/python scripts/ring.py +614XXXXXXXX

Private and by hand only. It asks before ringing, and never keeps or prints the tester's number. Twilio then calls our /voice
like any other call, so the same limits, memory and spending meter apply. Needs PUBLIC_URL and RING_FROM (our Twilio number) in .env.
"""
import os
import re
import sys
from pathlib import Path

LONGEST = 330           # seconds: Twilio hangs up by itself after this, even if our server doesn't (ours ends calls at 300)


def ring(number, calls, env, sure):
    if not re.fullmatch(r"\+\d{8,15}", number):
        sys.exit("Give the full number with its country code, like +614XXXXXXXX.")
    if not (env.get("PUBLIC_URL") or "").startswith("https://") or not env.get("RING_FROM"):
        sys.exit("Set PUBLIC_URL (the server's https address) and RING_FROM (our Twilio number) in .env first.")
    if not sure():
        print("Not rung.")
        return
    call = calls.create(to=number, from_=env["RING_FROM"], url=env["PUBLIC_URL"].rstrip("/") + "/voice", method="POST", time_limit=LONGEST)
    print(f"Ringing. Twilio's call id: {call.sid}")


if __name__ == "__main__":
    from dotenv import dotenv_values
    from twilio.rest import Client
    env = dotenv_values(Path(__file__).resolve().parent.parent / ".env") | {k: v for k, v in os.environ.items() if k in ("PUBLIC_URL", "RING_FROM")}
    ring(sys.argv[1] if len(sys.argv) > 1 else "", Client(env["TWILIO_ACCOUNT_SID"], env["TWILIO_AUTH_TOKEN"]).calls, env,
         sure=lambda: input("This makes a real phone call. Has this tester said yes? Type yes: ").strip().lower() == "yes")
