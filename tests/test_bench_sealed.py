"""The sealed callers load, are 15, each line fills in and has a rubric, and none is an open or held-out caller renamed."""
from line.job import Job
from scripts.bench import PERSONAS, slots
from scripts.bench_sealed import SEALED

JOB = Job("Thursday", "afternoon", 3, 15, 180, "0491570313", "put the dog out the back")


def test_fifteen_sealed_callers_each_with_one_to_three_rubrics():
    assert len(SEALED) == 15 and len({p[0] for p in SEALED}) == 15
    assert not {p[0] for p in SEALED} & {p[0] for p in PERSONAS}
    for name, habit, held, moments in SEALED:
        assert habit and held and 1 <= len(moments) <= 3
        for who, when, line, good in moments:
            assert who in ("dave", "maya") and good.strip() and line.format(**slots(JOB))


def test_second_sealed_set_is_fifteen_new_callers_each_with_one_to_three_rubrics():
    from scripts.bench_sealed2 import SEALED2
    names = {p[0] for p in SEALED2}
    assert len(SEALED2) == 15 and len(names) == 15
    assert not names & ({p[0] for p in PERSONAS} | {p[0] for p in SEALED})
    for name, habit, held, moments in SEALED2:
        assert habit and held and 1 <= len(moments) <= 3
        for who, when, line, good in moments:
            assert who in ("dave", "maya") and good.strip() and line.format(**slots(JOB))


def test_third_sealed_set_is_twenty_new_callers_each_with_one_to_three_rubrics():
    import re
    from line.job import FACTS
    from scripts.bench_sealed2 import SEALED2
    from scripts.bench_sealed3 import SEALED3
    names = {p[0] for p in SEALED3}
    assert len(SEALED3) == 20 and len(names) == 20
    assert not names & {p[0] for p in PERSONAS + SEALED + SEALED2}
    for name, habit, held, moments in SEALED3:
        assert habit and held and 1 <= len(moments) <= 3
        for who, when, line, good in moments:
            assert who in ("dave", "maya") and good.strip() and line.format(**slots(JOB))
            assert when is None or when in FACTS or re.compile(when)
