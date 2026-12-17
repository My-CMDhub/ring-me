"""Dhruv, 11 Dec: both openings came with no context, and an iPhone screening an unknown caller shows the first sentence.
So every call starts by saying what it is, and a call we make opens as a callback."""
import asyncio
import re

import pytest
from twilio.request_validator import RequestValidator

from line.app import make_cast
from tests.fake_phone import FakePhone
from tests.test_app import AUTH, PUBLIC, run
from tests.test_dave import JOB, Script

RIGHT = dict.fromkeys(("day", "time", "price", "address", "task"), "right")


def opening(rang_them, before=None):
    notice, dave, _ = make_cast(JOB, Script(), 2, before, rang_them=rang_them)
    return notice.opening()[0].text, dave.opening()[0].text


@pytest.mark.parametrize("rang_them", [False, True])
def test_every_notice_gives_the_premise_and_the_promises_in_one_breath(rang_them):
    notice, _ = opening(rang_them)
    for words in ("tap's leaking", "the day, time, price, his mobile number and what he needs you to do", "AI characters",
                  "never the sound"):
        assert words in notice
    assert len(notice.split()) <= 50


def test_a_call_we_make_says_who_is_ringing_first_and_dave_rings_back():
    notice, dave = opening(True)
    assert notice.startswith("Hi, it's Ring Me, the phone-call practice line, ringing for your practice call with Dave the plumber.")
    assert "You rang about a leak?" in dave and "the plumber" in dave


def test_a_call_to_us_is_put_through_and_dave_answers_as_before():
    notice, dave = opening(False)
    assert notice.endswith("Putting you through.") and not notice.startswith("Hi, it's Ring Me")
    assert dave.startswith("Yeah g'day, Dave here!") and "You rang" not in dave


@pytest.mark.parametrize("rang_them", [False, True])
def test_a_returning_caller_is_remembered_either_way(rang_them):
    _, dave = opening(rang_them, RIGHT | {"price": "wrong"})
    assert "last time the price" in dave.lower()


def test_the_way_the_call_went_reaches_the_cast_through_the_door(tmp_path):
    async def scene(door):
        for sid, frm, to, direction in (("CA1", "+15550000000", "+61400000001", "outbound-api"),
                                        ("CA2", "+61400000002", "+15550000000", "inbound")):
            form = {"CallSid": sid, "From": frm, "To": to, "Direction": direction}
            signature = RequestValidator(AUTH).compute_signature(PUBLIC + "/voice", form)
            r = await door.http.post("/voice", data=form, headers={"X-Twilio-Signature": signature})
            token = re.search(r'name="token" value="([^"]+)"', r.text)[1]
            door.tts.requests.clear()
            async with FakePhone(f"ws://{door.at}/media", {"token": token}, call_sid=sid):
                while not door.tts.texts:
                    await asyncio.sleep(0.02)
            assert door.tts.texts[0].startswith("Hi, it's Ring Me") == (direction == "outbound-api")
    run(tmp_path, scene, RING_FROM="+15550000000")
