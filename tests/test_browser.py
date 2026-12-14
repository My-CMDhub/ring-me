"""Calling Dave from a web page: a short token for one browser, its own daily pool, an off switch, and no phone number anywhere."""
import re
import time

import pytest
from twilio.jwt import Jwt

from line.memory import A_DAY
from twilio.request_validator import RequestValidator

from tests.test_app import AUTH, CALLER, PUBLIC, run

ID, NUMBER = "Ab3" * 8, "+15550001111"
KEYS = {"TWILIO_ACCOUNT_SID": "AC" + "0" * 32, "TWILIO_API_KEY_SID": "SK" + "1" * 32, "TWILIO_API_KEY_SECRET": "k" * 32,
        "TWIML_APP_SID": "AP" + "2" * 32, "TWILIO_PHONE_NUMBER": NUMBER}


def test_a_token_lets_one_browser_ring_our_twiml_app_for_ten_minutes(tmp_path):
    async def scene(door):
        r = await door.http.post("/token", json={"id": ID})
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        claims = Jwt.from_jwt(r.json()["token"], "k" * 32).payload
        assert claims["iss"] == KEYS["TWILIO_API_KEY_SID"] and claims["sub"] == KEYS["TWILIO_ACCOUNT_SID"]
        assert claims["grants"] == {"identity": ID, "voice": {"outgoing": {"application_sid": KEYS["TWIML_APP_SID"]}}}
        assert claims["exp"] - time.time() == pytest.approx(600, abs=5)
    run(tmp_path, scene, **KEYS)


@pytest.mark.parametrize("why, env, body, status", [
    ("off", {"BROWSER_CALLS": "off"}, {"id": ID}, 503),
    ("money gone", {"SPEND_LIMIT_USD": "0.10"}, {"id": ID}, 503),
    ("pool used up", {"BROWSER_CALLS_A_DAY": "0"}, {"id": ID}, 429),
    ("no id", {}, {}, 400),
    ("id too short", {}, {"id": ID[:-1]}, 400),
    ("id too long", {}, {"id": ID + "a"}, 400),
    ("id with a symbol", {}, {"id": ID[:-1] + "_"}, 400),
    ("id not a string", {}, {"id": 12345}, 400),
    ("not json", {}, "rubbish", 400),
    ("no api key", {"TWILIO_API_KEY_SID": ""}, {"id": ID}, 503),
    ("no api secret", {"TWILIO_API_KEY_SECRET": ""}, {"id": ID}, 503),
    ("no twiml app", {"TWIML_APP_SID": ""}, {"id": ID}, 503),
])
def test_no_token_when_it_should_not_ring(tmp_path, why, env, body, status):
    async def scene(door):
        r = await (door.http.post("/token", content=body) if isinstance(body, str) else door.http.post("/token", json=body))
        assert r.status_code == status and "token" not in r.json() and r.json()["error"]
    run(tmp_path, scene, **(KEYS | env))


def test_a_browser_that_has_had_its_five_calls_gets_no_token(tmp_path):
    async def scene(door):
        for i in range(A_DAY):
            assert "<Stream" in (await door.post("/voice", sid=f"CA{i}", caller=f"client:{ID}")).text
        assert (await door.http.post("/token", json={"id": ID})).status_code == 429
        assert (await door.http.post("/token", json={"id": "Z" * 24})).status_code == 200
    run(tmp_path, scene, **KEYS)


def test_a_browser_caller_is_never_withheld_and_has_its_own_pool(tmp_path):
    async def scene(door):
        for i in range(A_DAY):                      # the hidden numbers' allowance is used up...
            await door.post("/voice", sid=f"CA-hidden{i}", caller="anonymous")
        assert "tomorrow" in (await door.post("/voice", sid="CA-hidden", caller="anonymous")).text
        for i in range(2):                          # ...but each browser is its own caller, until the browsers' pool is gone
            assert "<Stream" in (await door.post("/voice", sid=f"CA-web{i}", caller=f"client:{i:024}")).text
        assert "tomorrow" in (await door.post("/voice", sid="CA-web", caller="client:" + "9" * 24)).text
        assert "<Stream" in (await door.post("/voice", sid="CA-phone")).text
    run(tmp_path, scene, **KEYS, BROWSER_CALLS_A_DAY="2")


def test_switched_off_a_browser_call_already_ringing_is_told_and_phones_still_work(tmp_path):
    async def scene(door):
        r = (await door.post("/voice", caller=f"client:{ID}")).text
        assert "<Say" in r and "<Stream" not in r
        assert "<Stream" in (await door.post("/voice", sid="CA2")).text
    run(tmp_path, scene, **KEYS, BROWSER_CALLS="off")


def test_the_page_offers_the_call_without_a_phone_number(tmp_path):
    async def scene(door):
        r = await door.http.get("/")
        page = r.text
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert "Call Dave" in page and "Hang up" in page and "AI" in page and "never the sound" in page
        assert 'fetch("/token"' in page and '<script src="/twilio.min.js"' in page
        assert NUMBER not in page and NUMBER[2:] not in page and not re.search(r"\+\d{6,}", page)
        assert not re.search(r"""(src|href)=["']?(https?:)?//""", page)       # nothing loaded from anyone else
        assert "disabled" not in page.split("Call Dave")[0].rsplit("<button", 1)[1]
        sdk = await door.http.get("/twilio.min.js")
        assert sdk.status_code == 200 and "javascript" in sdk.headers["content-type"] and "Twilio" in sdk.text[:2000]
    run(tmp_path, scene, **KEYS)


@pytest.mark.parametrize("env, says", [({"BROWSER_CALLS": "off"}, "paused"), ({"TWIML_APP_SID": ""}, "not set up yet")])
def test_the_page_says_why_it_cannot_call(tmp_path, env, says):
    async def scene(door):
        page = (await door.http.get("/")).text
        assert says in page and "disabled" in page.split("Call Dave")[0].rsplit("<button", 1)[1]
    run(tmp_path, scene, **(KEYS | env))


async def signed_voice(door, **form):
    signature = RequestValidator(AUTH).compute_signature(PUBLIC + "/voice", form)
    return (await door.http.post("/voice", data=form, headers={"X-Twilio-Signature": signature})).text


def test_a_browser_cannot_pass_itself_off_as_someone_else_with_its_own_params(tmp_path):
    async def scene(door):
        for i in range(A_DAY):          # device.connect({params}) arrive as form fields, so To and Direction are the browser's to choose
            assert "<Stream" in await signed_voice(door, CallSid=f"CA{i}", From=f"client:{ID}", To=CALLER, Direction="outbound-api")
        assert "tomorrow" in await signed_voice(door, CallSid="CA-sixth", From=f"client:{ID}", To="+61400000009", Direction="outbound-api")
        assert "<Stream" in (await door.post("/voice", sid="CA-real")).text     # the real owner of that number still has all their calls
    run(tmp_path, scene, **KEYS, RING_FROM=NUMBER)


def test_an_outbound_call_not_from_our_number_is_counted_by_who_it_is_from(tmp_path):
    async def scene(door):
        for i in range(A_DAY):
            assert "<Stream" in await signed_voice(door, CallSid=f"CA{i}", From=CALLER, To=f"+6140000010{i}", Direction="outbound-api")
        assert "tomorrow" in await signed_voice(door, CallSid="CA-sixth", From=CALLER, To="+61400000199", Direction="outbound-api")
    run(tmp_path, scene, **KEYS, RING_FROM=NUMBER)


def test_the_page_says_he_is_hard_on_purpose_how_to_beat_him_and_who_it_is_for(tmp_path):
    """The critic, 6 Dec: a judge who skips the video meets the idea only here, and would think Dave just works badly."""
    async def scene(door):
        page = (await door.http.get("/")).text.lower()
        for words in ("difficult on purpose", "second language", "exact", "tap", "minutes"):
            assert words in page, words
    run(tmp_path, scene)


def test_a_browser_with_no_calls_left_today_is_sent_to_the_phone_number_not_to_tomorrow(tmp_path):
    async def scene(door):
        r = await door.http.post("/token", json={"id": ID})
        assert r.status_code == 429 and "tomorrow" not in r.json()["error"] and "phone number" in r.json()["error"]
    run(tmp_path, scene, **KEYS, BROWSER_CALLS_A_DAY="0")


def test_a_hidden_notepad_keeps_the_digits_in_the_browser_and_nowhere_else(tmp_path):
    async def scene(door):
        page = (await door.http.get("/")).text
        pad = re.search(r'<details id="notepad">(.*?)</details>', page, re.S)
        assert pad, "the notepad is in the page, closed until they open it"
        keys = re.findall(r'<button type="button" data-key="([^"]+)"[^>]* aria-label="[^"]+"', pad[1])
        assert keys == list("123456789*0#") + ["Backspace"]          # * is a space, # clears
        assert re.search(r'<output id="pad-screen"[^>]*aria-live="polite"', pad[1])
        script = re.search(r'<script id="pad-js">(.*?)</script>', page, re.S)[1]
        for never in ("fetch", "XMLHttpRequest", "localStorage", "sessionStorage", "cookie", "sendDigits", "sendBeacon", "WebSocket", "device", "call"):
            assert never not in script                          # it never leaves the browser, and never touches the call
        assert "[0-9 ]" in script and "nokia" not in page.lower()
        assert page.index("Call Dave") < page.index('id="notepad"')     # the call button comes first
    run(tmp_path, scene, **KEYS)
