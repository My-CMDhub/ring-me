"""The two-call listening sample's caller really reaches each line it's meant to show, with no providers and no money.

Text only: Dave and Maya are fed the script's words as if Deepgram heard them exactly. It says nothing about sound or timing.
"""
import asyncio

from line.dave import LEVELS, Dave
from line.maya import Maya
from line.memory import Memory
from scripts.whole_call import NUMBER, TWICE_JOBS, first_call, second_call
from line.job import make_job


class Echo:
    async def write(self, messages):
        yield "Yeah, flat out here, mate."


def play(job, lines, before, level):
    """Every line either character said, in order, and Maya's marks."""
    dave, maya = Dave(job, Echo(), level, before), Maya(job)
    who, said = dave, [dave.opening()[0].text]
    dave.heard(said[0], False)

    async def answer(text):
        return " ".join([line.text async for line in who.answer(text)])
    for text, _ in lines:
        said.append(asyncio.run(answer(text)))
        who.heard(said[-1], False)
        if who is dave and dave.over:
            who = maya
            said.append(maya.opening()[0].text)
            maya.heard(said[-1], False)
    return said, maya


def test_call_one_shows_the_temper_steps_the_sheet_line_and_a_wrong_price_then_call_two_remembers_it(tmp_path):
    memory = Memory(tmp_path / "calls.db", "secret")
    first = memory.begin(NUMBER)
    said, maya = play(make_job(TWICE_JOBS[0]), first_call(make_job(TWICE_JOBS[0])), first.before, first.level)
    whats = said[2:5]
    assert not whats[0].startswith("Mate") and whats[1].startswith("Mate, I'm yelling here!") and whats[2].startswith("Which bit, mate?")
    assert sum("That's what I've got on the sheet, mate." in s for s in said) == 1
    assert maya.marks == {"day": "right", "time": "right", "price": "wrong", "address": "right", "task": "right"}
    memory.finish(first, "done", maya.marks, maya.answers)

    second = memory.begin(NUMBER)
    said, maya = play(make_job(TWICE_JOBS[1]), second_call(make_job(TWICE_JOBS[1])), second.before, second.level)
    assert "You had the price wrong last time" in said[0] and LEVELS[second.level] == LEVELS[3]
    assert maya.caught == 5
