"""The five facts, and the check that Dave never says a different one."""
import re

import pytest

from line.job import FACTS, TASKS, Job, facts_in, make_job, plain, wrong_claims

JOB = Job(day="Thursday", part="afternoon", hour=4, minute=15, price=180, mobile="0491570156",
          task="clear everything out from under the sink")


def test_same_seed_gives_the_same_job_and_seeds_differ():
    assert make_job(3) == make_job(3)
    assert len({make_job(s) for s in range(30)}) > 20


def test_no_two_facts_in_a_job_can_be_confused_as_the_same_number():
    for s in range(500):
        j = make_job(s)
        assert len({j.price, int(j.mobile), j.hour * 100 + j.minute, j.hour}) == 4, j


@pytest.mark.parametrize("line", [
    "Thursday arvo, quarter past four.",
    "Four fifteen, mate. Thursday.",
    "See you at 4:15 on Thursday afternoon.",
    "It'll be a hundred and eighty all up.",
    "One eighty, cash or card.",
    "$180, that's the lot.",
    "Text me on oh four nine one, five seven oh, one five six.",
    "My mobile's 0491 570 156.",
    "Nah, the other one! Sorry mate, bit loud here.",
    "Clear the gear out from under the sink, would ya?",
    "Quarter past, mate! Quarter past four!",
    "It's just down the street from my last job.",
    "Thursday arvo, quarter past four—one-eighty all up.",
    "Quarter past four – a hundred and eighty.",
])
def test_right_facts_pass_however_he_says_them(line):
    assert wrong_claims(line, JOB) == []


@pytest.mark.parametrize("line, bad", [
    ("I'll be there Tuesday.", "tuesday"),
    ("Quarter to four, Thursday.", "345"),
    ("Half past four.", "430"),
    ("Four o'clock.", "400"),
    ("Thursday morning, quarter past four.", "thursday morning"),
    ("Call it a hundred and sixty.", "160"),
    ("That's one ninety.", "190"),
    ("Two hundred bucks.", "200"),
    ("Text me on 0491 570 165.", "0491570165"),
    ("My mobile's oh four nine one, five seven oh, one five.", "049157015"),
    ("I'll swing by tomorrow.", "tomorrow"),
    ("It's $180 plus 20 for parking.", "20"),
    ("That'll be fourteen bucks.", "$14"),
    ("Half past, I said.", "half past"),
])
def test_wrong_facts_are_named(line, bad):
    assert bad in wrong_claims(line, JOB)


# The wordings below are written out by hand so they don't reuse the checker's own number reader.
W = dict(enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                   "seventeen eighteen nineteen".split()))
W |= {30: "thirty", 40: "forty", 50: "fifty", 60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety"}


def ways_to_say(j):
    """Every fact but the task, each in the ways a tradie would say it."""
    hundreds, rest = divmod(j.price, 100)
    past = {15: f"quarter past {W[j.hour]}", 30: f"half past {W[j.hour]}", 45: f"quarter to {W[j.hour % 12 + 1]}"}[j.minute]
    minute = {15: "fifteen", 30: "thirty", 45: "forty-five"}[j.minute]
    part = "arvo" if j.part == "afternoon" else "morning"
    return {
        "day": [f"I'll be there {j.day}.", f"{j.day} {part}, mate."],
        "time": [f"Say {past}.", f"{W[j.hour].capitalize()} {minute}.", f"At {j.hour}:{j.minute}, yeah?"],
        "price": [f"{W[hundreds]} {W[rest]} all up.", f"{'a' if hundreds == 1 else W[hundreds]} hundred and {W[rest]}.",
                  f"${j.price}.", f"{j.price} bucks."],
        "address": [f"Text me on {' '.join(W[int(d)] for d in j.mobile)}.", f"My mobile's {j.mobile[:4]} {j.mobile[4:7]} {j.mobile[7:]}."],
    }


def test_no_job_is_ever_flagged_for_its_own_facts():
    for seed in range(500):
        j = make_job(seed)
        for lines in ways_to_say(j).values():
            for line in lines:
                assert wrong_claims(line, j) == [], (line, j)


def test_a_fact_from_another_job_is_always_flagged():
    for seed in range(500):
        mine, other = make_job(seed), make_job(seed + 1000)
        differs = {"day": mine.day != other.day, "time": mine.clock != other.clock, "price": mine.price != other.price,
                   "address": mine.mobile != other.mobile}
        for fact, lines in ways_to_say(other).items():
            for line in lines:
                if differs[fact]:
                    assert wrong_claims(line, mine), (line, mine)


def test_the_time_said_as_a_price_is_flagged():
    j = Job("Saturday", "afternoon", 2, 30, 240, "0491571804", "leave the side gate unlocked")
    assert wrong_claims("Two thirty, Saturday.", j) == []
    assert wrong_claims("Two thirty all up.", j) == ["$230"]


def test_no_price_sounds_like_any_visiting_time():
    jobs = [make_job(s) for s in range(2000)]
    assert not {j.price for j in jobs} & {j.clock for j in jobs}


# How code says a fact plainly, and how it knows which facts a line gave away

def test_plain_wording_of_every_fact_in_every_job_is_right_and_recognised():
    for seed in range(500):
        j = make_job(seed)
        for fact in FACTS:
            for n in range(3):
                line = plain(j, fact, n)
                assert wrong_claims(line, j) == [], line
                assert fact in facts_in(line, j), (fact, line)
                assert not re.search(r"\d", line), line            # the voice reads words more safely than digits


def test_plain_wording_reads_like_this():
    assert plain(JOB, "day") == "Thursday. Thursday afternoon."
    assert "quarter past four" in plain(JOB, "time").lower()
    assert "a hundred and eighty" in plain(JOB, "price").lower()
    assert "oh-four-nine-one, five-seven-oh, one-five-six" in plain(JOB, "address")
    water = make_job(0).__class__(**{**JOB.__dict__, "task": "turn the water off at the mains before he gets there"})
    assert "before I get there" in plain(water, "task") and " he " not in plain(water, "task")


@pytest.mark.parametrize("line, facts", [
    ("I'll swing by Thursday arvo, quarter past four.", {"day", "time"}),
    ("It'll be one eighty all up.", {"price"}),
    ("Text me on oh-four-nine-one, five-seven-oh, one-five-six.", {"address"}),
    ("Text me, the last bit's one-five-six.", set()),             # half a number is not the number
    ("Before I get there, clear everything out from under the sink.", {"task"}),
    ("Clear all the gear out from under the sink.", set()),       # only code's own wording counts for the task
    ("Is it the kitchen sink?", set()),
    ("Yeah nah, no worries.", set()),
])
def test_a_line_is_credited_only_with_the_facts_it_really_gave(line, facts):
    assert facts_in(line, JOB) == facts


def test_every_task_fits_any_plumbing_job():
    """A caller with a blocked toilet was told to find the receipt for the old tap (the critic, 5 Dec)."""
    assert len(TASKS) == 5 and not any(re.search(r"\b(tap|receipt|toilet|shower)\b", t) for t in TASKS)
