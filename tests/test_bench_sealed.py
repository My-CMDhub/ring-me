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
