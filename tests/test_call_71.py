"""Real call 71 (21 Dec, the first on gpt-6-sol): Dhruv talked over Dave and read his number back wrong."""
import asyncio

import pytest

from line.call import Line
from line.dave import TIME_ON_THE_PHONE
from line.free_dave import NOT_QUITE, FreeDave
from line.job import Job
from line.slots import written
from tests.test_dave import Slots
from tests.test_slots import dave_on, said

JOB = Job("Wednesday", "morning", 10, 30, 250, "0491573087", "move the car off the driveway")


@pytest.mark.parametrize("held", [False, True])
def test_talking_over_a_reply_that_has_not_begun_cancels_it_and_is_not_a_dead_model(held, monkeypatch):
    """It came out as RuntimeError, so the reply went on with the old router instead of stopping."""
    monkeypatch.setattr("line.slots.HOLD_AFTER", 0.05 if held else 5)

    class Slow:
        async def write(self, messages):
            await asyncio.sleep(5)
            yield "Righto."

    async def go():
        async def use():
            async for _ in written(Slow(), [], 8, hold=lambda: Line("Yeah, hang on.")):
                pass
        task = asyncio.create_task(use())
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(go())


def test_closing_the_reply_during_the_holding_line_is_clean():
    class Slow:
        async def write(self, messages):
            await asyncio.sleep(5)
            yield "Righto."

    async def go():
        import line.slots
        line.slots.HOLD_AFTER, before = 0.05, line.slots.HOLD_AFTER
        try:
            stream = written(Slow(), [], 8, hold=lambda: Line("Yeah, hang on."))
            assert (await anext(stream)).text == "Yeah, hang on."
            await stream.aclose()
        finally:
            line.slots.HOLD_AFTER = before
    asyncio.run(go())


@pytest.mark.parametrize("value, text", [("eight seventy", "Okay. It's eight seventy are the last digits. Right?"),
                                         ("870", "It's 870, the last digits?"),
                                         ("573", "So the last three are 573?")])          # in his number, but not at the end of it
def test_a_wrong_end_of_his_number_is_never_right_and_he_gives_just_the_end(value, text):
    d = dave_on(JOB, f"[heard: reads_back | said_mobile={value}] Yeah, that's right. I gave you that wrong before.")
    words, lines = said(d, text)
    assert lines[0].text in NOT_QUITE
    assert "oh, eight, seven" in words.lower() and "four, nine" not in words.lower()
    assert "wrong before" not in words and "that's right" not in words.lower()


@pytest.mark.parametrize("value, text", [("eighty seven", "Last two are eighty seven?"), ("oh eight seven", "Ends in oh eight seven?"),
                                         ("0491", "Starts with 0491?"), ("573", "Five seven three in the middle?")])
def test_a_right_part_of_his_number_is_still_right(value, text):
    _, lines = said(dave_on(JOB, f"[heard: reads_back | said_mobile={value}] Righto."), text)
    assert lines[0].text not in NOT_QUITE


def test_asking_for_the_last_digits_when_his_time_is_up_gets_them_before_the_goodbye():
    now = [0.0]
    d = FreeDave(JOB, Slots(JOB), 2, clock=lambda: now[0])
    d.heard(d.opening()[0].text, False)
    d.problem, d.said = "leak", {"day", "time", "price", "address"}
    now[0] = TIME_ON_THE_PHONE + 10
    words, _ = said(d, "Okay. No. No. Last two digits.")
    assert words == "Eight, seven." and not d.over
