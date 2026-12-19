"""Dhruv, 13 Dec, after his first real call with free Dave: "If I make the same call five to seven times, will Dave still feel like a
real person?" Code's own lines move on from call to call for the same caller, and nothing gets said twice in one breath.
"""
import struct

import pytest

from line.app import make_cast
from line.dave import LEVELS, MOODS, STORIES, asked_for
from line.job import FACTS, MOBILES, facts_in, make_job
from line.memory import Memory
from line.mixer import SITES, Leveller, site_noise
from scripts.variety import repeats, seven_calls
from tests.test_dave import Script, Slots, talk
from tests.test_free_dave import DAY_TIME, LEAK, free
from tests.test_first_real_call import JOB


@pytest.fixture(scope="module", params=["free", "scripted"])
def calls(request):
    return seven_calls(request.param)


# One mention per fact per reply

def test_a_fact_said_twice_in_one_reply_goes_out_once():
    """13 Dec real call: "Monday arvo, quarter to three. I'll swing by Monday arvo, quarter to three." """
    d = free("Wednesday morning, quarter past seven. " + DAY_TIME)
    lines = [l.text for l in talk(d, LEAK)]
    assert sum(bool(facts_in(l, JOB)) for l in lines) == 1, lines


def test_each_half_of_the_story_is_told_once(calls):
    for job, lines in calls:
        for story in STORIES:
            for to_mick, _ in story:
                assert lines.count(to_mick) <= 1, to_mick


# Seven calls by one caller

def test_none_of_codes_own_lines_comes_back_in_two_calls_running(calls):
    """Every pool moves on a line a call for the same caller, so a line can only come back once the pool has gone round."""
    assert repeats(calls)[1] == {}


def test_no_line_of_codes_own_is_heard_in_more_than_three_of_seven_calls(calls):
    """Every pool has at least three lines, so going round it takes three calls."""
    assert all(len(ks) <= 3 for ks in repeats(calls)[0].values()), repeats(calls)[0]


def test_a_caller_hears_every_story_before_any_story_twice():
    told = [next(l for l in lines if l.startswith("Mick")) for _, lines in seven_calls("free", n=len(STORIES))]
    assert len(STORIES) >= 12 and len(set(told)) == len(STORIES)


def test_where_the_story_falls_varies_from_call_to_call(calls):
    before = set()
    for job, lines in calls:
        at = next(i for i, l in enumerate(lines) if l.startswith("Mick"))
        before.add(frozenset().union(*(facts_in(l, job) for l in lines[:at])))
    assert len(before) > 1


# Memory: what each caller has had

def test_memory_keeps_what_each_call_picked_for_that_caller_only(database):
    memory = Memory(database, "a-secret", clock=lambda: 0)
    assert memory.begin("+61400000001").past == []
    memory.finish(memory.begin("+61400000001"), "done", {}, {}, picks={"story": 3, "mood": 2, "site": 1})
    browser = "client:" + "a" * 24
    memory.finish(memory.begin(browser), "done", {}, {}, picks={"story": 5, "mood": 1, "site": 2})
    assert memory.begin("+61400000001").past == [{"story": 3, "mood": 2, "site": 1}]
    assert memory.begin(browser).past == [{"story": 5, "mood": 1, "site": 2}]
    memory.finish(memory.begin("anonymous"), "done", {}, {}, picks={"story": 1, "mood": 1, "site": 1})
    assert memory.begin("anonymous").past == [] and memory.begin("+61400000002").past == []


# A day's mood, a speed and a noise for each call

def dave_after(past, level=2, mode=None):
    return make_cast(JOB, Script(), level, None, past=past, mode=mode)[1]


def test_the_first_call_is_the_one_dhruv_judged():
    d = dave_after([])
    assert d.speed == LEVELS[2].speed and d.site == 0 and d.picks["mood"] == 0


def test_moods_noise_and_speed_change_from_call_to_call_but_stay_in_the_level():
    past = []
    for _ in range(8):
        d = dave_after(past, level=3)
        assert LEVELS[3].speed <= d.speed <= LEVELS[3].speed * 1.05
        if past:
            assert d.picks["mood"] not in (0, past[-1]["mood"]) and d.site != past[-1]["site"]
        d._beat = 1
        past.append(d.picks)
    for level in (1, 2):
        speeds = {dave_after([{}] * n, level).speed for n in range(1, 8)}
        assert all(abs(s / LEVELS[level].speed - 1) <= 0.05 for s in speeds) and len(speeds) > 1


@pytest.mark.parametrize("mode", ["free", "scripted"])
def test_the_mood_reaches_the_model_on_a_turn_or_two_not_every_line(mode):
    replies = ["Ah, tap leak, bugger."] + ["Yeah, righto."] * 9
    d = make_cast(JOB, (Script if mode == "scripted" else Slots)(*([] if mode == "scripted" else [JOB]), *replies), 2, None, past=[{"mood": 1}], mode=mode)[1]
    d.heard(d.opening()[0].text, False)
    for text in ["My tap is leaking."] + ["Do you like your job?"] * 9:
        talk(d, text)
    mood = MOODS[d.picks["mood"]]
    with_mood = [m for m in d.model.asked if any(mood in x["content"] for x in m if x["role"] == "system")]
    assert 1 <= len(with_mood) <= 2


def test_every_noise_loop_stays_well_under_him_at_every_level():
    for site in SITES:
        noise = struct.unpack("<320000h", site_noise(**site))
        usual = sorted(sum(abs(v) for v in noise[i:i + 160]) / 160 for i in range(0, 320000, 160))[1000]
        assert all(usual * level.noise < Leveller.TARGET / 5 for level in LEVELS.values())
    assert len(SITES) >= 3 and len({site_noise(**site)[:16000] for site in SITES}) == len(SITES)


# Two calls at once

def test_two_calls_at_once_keep_their_own_story_mood_and_facts():
    import asyncio

    class Slow(Script):
        async def write(self, messages):
            await asyncio.sleep(0.01)
            async for piece in super().write(messages):
                yield piece

    jobs = [make_job(1), make_job(2)]
    pasts = [[{"story": 0, "mood": 1, "site": 0}], [{"story": 1, "mood": 2, "site": 1}, {"story": 2, "mood": 3, "site": 2}]]
    replies = ["Ah, bugger. Swing by {DAY}, {TIME}.", "Too easy. It's {PRICE}, all up.", "Text me on {MOBILE}."] + ["Ah, bugger."] * 9
    daves = [make_cast(job, Slow(*replies), 2, None, past=past)[1] for job, past in zip(jobs, pasts)]
    for d in daves:
        d.heard(d.opening()[0].text, False)

    async def call(d):
        said = []
        for text in ("My tap is leaking.", "Okay.", "Okay.", "Okay.", "Okay.", "Okay."):
            lines = [l async for l in d.answer(text)]
            await asyncio.sleep(0)
            said += lines
            d.heard(" ".join(l.text for l in lines), False)
        return said

    async def both():
        return await asyncio.gather(*(call(d) for d in daves))
    said = asyncio.run(both())
    assert daves[0].picks["story"] != daves[1].picks["story"] and daves[0].picks["mood"] != daves[1].picks["mood"]
    assert daves[0].picks["story"] != 0 and daves[1].picks["story"] not in (1, 2)
    for d, lines, job in zip(daves, said, jobs):
        words = " ".join(l.text for l in lines)
        assert [l.text for l in lines if l.away][0] == d.story[0][0]
        assert d.said and d.said == facts_in(words, job)


# Real-model run, 13 Dec: the same caller three times

SMALL_TALK_DAYS = ["How's your day going?", "How's your day?", "How was your day, mate?", "Having a good day?", "Nice day for it, isn't it?",
                   "How has the day been?", "How's the day going?", "What a day, hey?", "Busy day, mate?", "My day has been long, sorry."]
ASKS_THE_DAY = ["What day?", "Which day?", "Sorry, the day?", "Can you say the day again?", "What day did you say?", "The day, please.",
                "What day are you coming?", "Sorry, which day was that?"]


@pytest.mark.parametrize("text", SMALL_TALK_DAYS)
def test_asking_about_his_day_is_small_talk_not_the_booking(text):
    asked = asked_for(text, set(FACTS), JOB)
    assert not (isinstance(asked, list) and "day" in asked), asked


@pytest.mark.parametrize("text", ASKS_THE_DAY)
def test_asking_for_the_day_still_gets_the_day(text):
    assert "day" in asked_for(text, set(FACTS), JOB)


def test_how_is_your_day_gets_small_talk_from_the_model_in_a_real_call():
    d = free("Flat out, mate, but good.")
    d.said = {"day", "time"}
    words = " ".join(l.text for l in talk(d, "How's your day going?"))
    assert words.startswith("Flat out, mate") and JOB.day not in words


def test_a_caller_never_gets_the_same_mobile_until_they_have_had_them_all():
    past, had = [], []
    for _ in range(len(MOBILES)):
        job = make_job(7, past)
        had.append(job.mobile)
        past.append(make_cast(job, Script(), 2, None, past=past)[1].picks)
    assert len(MOBILES) == 30 and sorted(had) == sorted(MOBILES)
    assert make_job(7) == make_job(7, []) and make_job(7).mobile in MOBILES[:6]       # a first call is as it always was


def test_every_fiction_mobile_is_said_right_and_read_back_right():
    from dataclasses import replace
    from line.job import plain, rough, wrong_claims
    for mobile in MOBILES:
        j = replace(JOB, mobile=mobile)
        for n in range(3):
            for line in (rough(j, ("address",), n), plain(j, "address", n)):
                assert facts_in(line, j) == {"address"} and wrong_claims(line, j) == [] and not any(c.isdigit() for c in line), line
