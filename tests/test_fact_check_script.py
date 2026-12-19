"""The 50-call script's "lost three times" caller really reaches Dave's "Which bit?" and then names a fact. No model, no money."""
import asyncio

from line.job import Job, facts_in
from scripts.fact_check import CALLERS, NAMES_IT, one_call


class Echo:
    async def write(self, messages):
        yield "Okay mate, my tap is leaking." if messages[0]["content"].startswith("You are on the phone") else "Yeah, flat out here."


def test_the_vague_three_times_caller_gets_which_bit_then_the_fact():
    n = list(CALLERS).index("lost three times")
    call = asyncio.run(one_call(n, "lost three times", Echo(), mode="scripted"))     # the echo gives free Dave no facts to repeat
    said = [w["said"] for w in call["words"]]
    i = next(i for i, s in enumerate(said) if s.startswith("Which bit"))
    assert said[i - 1] in ("What?", "Pardon?") and said[i + 1] in NAMES_IT
    assert facts_in(said[i + 2], Job(**call["job"])) == {"time"}


class EchoSlots(Echo):
    """Free Dave's facts come from the model now, as slots: this one gives what the card nudges towards (scripts/variety.py)."""
    async def write(self, messages):
        from scripts.variety import Stand_in
        if messages[0]["content"].startswith("You are on the phone"):
            yield "Okay mate, my tap is leaking."
        else:
            async for piece in Stand_in().write(messages):
                yield piece


def test_the_script_can_run_free_dave_and_says_which_mode_it_ran():
    from line.job import FACTS
    call = asyncio.run(one_call(0, "lost at first", EchoSlots(), mode="free"))
    assert call["mode"] == "free" and call["facts_dave_said"] == sorted(FACTS)
    assert asyncio.run(one_call(0, "lost at first", Echo()))["mode"] == "free"                    # the default since 11 Dec
    assert asyncio.run(one_call(0, "lost at first", Echo(), mode="scripted"))["mode"] == "scripted"
