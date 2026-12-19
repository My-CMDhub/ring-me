"""Defects the bench work found in code's routing, 19 Dec. No model: a stub that answers "Model." stands in for a working one.
Strict xfail: each turns into a failure the day it's fixed, so this file is updated then. line/ is not changed from here."""
import asyncio

import pytest

from line.free_dave import FreeDave
from line.free_maya import FreeMaya
from line.job import Job, facts_in

JOB = Job("Thursday", "afternoon", 3, 15, 180, "0491570313", "put the dog out the back")


class Alive:
    async def write(self, messages):
        yield "Model."


def said(who, text):
    reply = " ".join(line.text for line in asyncio.run(_all(who.answer(text))))
    who.heard(reply, False)
    return reply


async def _all(gen):
    return [line async for line in gen]


def dave_after_the_day():
    d = FreeDave(JOB, Alive(), 2)
    d.heard(" ".join(line.text for line in d.opening()), False)
    d.said = {"day", "time"}
    return d


@pytest.mark.xfail(strict=True, reason="asked_for reads 'another day' as asking the day: code says 'Thursday. Thursday afternoon.' (call 70)")
def test_another_day_is_not_answered_with_the_same_day():
    assert "Thursday" not in said(dave_after_the_day(), "Can you do me another day? I'm busy on that day.")


@pytest.mark.xfail(strict=True, reason="'Do you work Saturday?' routes to the day: code says the booked day again (bench router probe)")
def test_do_you_work_saturday_is_not_answered_with_the_booked_day():
    assert "Thursday" not in said(dave_after_the_day(), "Do you work Saturday?")


def maya_at_the_mobile():
    m = FreeMaya(JOB, Alive())
    m.heard(" ".join(line.text for line in m.opening()), False)
    for text in ("Thursday.", "Quarter past three.", "I don't know."):
        said(m, text)
    return m


@pytest.mark.xfail(strict=True, reason="Maya, having just asked for his mobile, repeats the PRICE to 'Can you repeat it again?' (call 70)")
def test_maya_repeats_the_mobile_she_just_asked_about():
    assert facts_in(said(maya_at_the_mobile(), "No. Can you repeat it again?"), JOB) == {"address"}


@pytest.mark.xfail(strict=True, reason="'No. His phone number.' isn't read as a request: she asks for it again (call 70)")
def test_his_phone_number_gets_his_phone_number():
    m = maya_at_the_mobile()
    said(m, "No. Can you repeat it again?")
    assert "address" in facts_in(said(m, "No. His phone number."), JOB)
