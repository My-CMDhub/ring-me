"""Call 70's defects, found by the bench work on 19 Dec as code's routing. They were strict xfails until the slot design (line/slots.py):
now the model reads the turn, so code can't answer "another day" with the same day, or "repeat it" with the price.
The models here are stubs: "Model." stands in for a working one, and Repeats for one that says the fact it was asked for again."""
import asyncio

from line.free_dave import FreeDave
from line.free_maya import FreeMaya
from line.job import Job, facts_in

JOB = Job("Thursday", "afternoon", 3, 15, 180, "0491570313", "put the dog out the back")


class Alive:
    async def write(self, messages):
        yield "Model."


class Repeats:
    """A model that says his mobile again when the caller asks for it, and otherwise just nods."""
    def __init__(self):
        self.times = 0

    async def write(self, messages):
        asked = messages[-1]["content"].lower()
        if "repeat" in asked or "phone number" in asked:
            self.times += 1
            yield ("Course, his mobile's {MOBILE}.", "Sure, it's {MOBILE}.")[self.times % 2]
        else:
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


def test_another_day_is_not_answered_with_the_same_day():
    assert "Thursday" not in said(dave_after_the_day(), "Can you do me another day? I'm busy on that day.")


def test_do_you_work_saturday_is_not_answered_with_the_booked_day():
    assert "Thursday" not in said(dave_after_the_day(), "Do you work Saturday?")


def maya_at_the_mobile():
    m = FreeMaya(JOB, Repeats())
    m.heard(" ".join(line.text for line in m.opening()), False)
    for text in ("Thursday.", "Quarter past three.", "I don't know."):
        said(m, text)
    return m


def test_maya_repeats_the_mobile_she_just_asked_about():
    assert facts_in(said(maya_at_the_mobile(), "No. Can you repeat it again?"), JOB) == {"address"}


def test_his_phone_number_gets_his_phone_number():
    m = maya_at_the_mobile()
    said(m, "No. Can you repeat it again?")
    assert "address" in facts_in(said(m, "No. His phone number."), JOB)
