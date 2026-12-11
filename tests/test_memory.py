"""Who rang before, how hard the next call is, and how many calls anyone gets. Never a phone number."""
import logging
from concurrent.futures import ThreadPoolExecutor

import pytest

from line.memory import A_DAY, EVERYONE_A_DAY, WITHHELD, Memory, next_level

NUMBER = "+61400000001"
RIGHT = {f: "right" for f in ("day", "time", "price", "address", "task")}


@pytest.fixture
def now():
    return [1_765_000_000]


@pytest.fixture
def memory(database, now):
    return Memory(database, "a-secret", clock=lambda: now[0])


def test_a_new_caller_starts_in_the_middle_with_nothing_remembered(memory):
    call = memory.begin(NUMBER)
    assert call.level == 2 and call.before is None


def test_he_knows_you_next_time_and_the_level_follows_how_you_went(memory):
    memory.finish(memory.begin(NUMBER), "done", RIGHT, {})
    call = memory.begin(NUMBER)
    assert call.before == RIGHT and call.level == 3


def test_he_remembers_which_facts_you_missed(memory):
    marks = RIGHT | {"price": "wrong", "task": "missed"}
    memory.finish(memory.begin(NUMBER), "done", marks, {})
    assert memory.begin(NUMBER).before == marks


def test_level_rules_stay_inside_one_to_three():
    assert [next_level(2, caught) for caught in range(6)] == [1, 1, 2, 2, 3, 3]
    assert next_level(1, 0) == 1 and next_level(3, 5) == 3


def test_a_call_that_never_reached_maya_does_not_count_as_a_result(memory):
    memory.finish(memory.begin(NUMBER), "done", RIGHT, {})
    memory.finish(memory.begin(NUMBER), "hung up", {}, {})
    call = memory.begin(NUMBER)
    assert call.before == RIGHT and call.level == 3


def test_facts_are_different_every_time(memory):
    assert len({memory.begin(NUMBER).seed for _ in range(A_DAY)}) == A_DAY


def test_five_calls_a_day_each_then_again_tomorrow(memory, now):
    assert A_DAY == 5
    assert all(memory.begin(NUMBER) for _ in range(5))
    assert memory.begin(NUMBER) is None
    assert memory.begin("+61400000002")
    now[0] += 86400
    assert memory.begin(NUMBER)


def test_the_daily_total_stops_everyone(memory, now):
    for i in range(EVERYONE_A_DAY):
        assert memory.begin(f"+6140001{i:04}")
    assert memory.begin("+61400099999") is None
    now[0] += 86400
    assert memory.begin("+61400099999")


def test_calls_arriving_together_cannot_slip_past_the_limit(database, now):
    def ring(_):
        return Memory(database, "a-secret", clock=lambda: now[0]).begin(NUMBER) is not None
    Memory(database, "a-secret")
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(ring, range(20))) == 5


@pytest.mark.parametrize("hidden", ["", "anonymous", "Restricted", "+266696687", "unknown"])
def test_callers_who_hide_their_number_share_one_allowance_and_no_memory(memory, hidden):
    memory.finish(memory.begin(hidden), "done", RIGHT, {})
    call = memory.begin("anonymous")
    assert call.before is None and call.level == 2
    for _ in range(3):
        memory.begin(hidden)
    assert memory.begin(hidden) is None


def test_no_phone_number_in_the_database_or_the_logs(tmp_path, now, caplog):
    memory = Memory(tmp_path / "calls.db", "a-secret", clock=lambda: now[0])
    caplog.set_level(logging.DEBUG)
    call = memory.begin(NUMBER)
    memory.finish(call, "done", RIGHT, {"day": "Thursday"})
    files = b"".join(p.read_bytes() for p in tmp_path.iterdir())
    for shape in (NUMBER, NUMBER[1:], "400000001", "0400000001"):
        assert shape.encode() not in files and shape not in caplog.text and shape not in repr(call)
    assert b"Thursday" in files


def test_the_scrambling_depends_on_the_secret_and_refuses_to_work_without_one(tmp_path):
    a, b = Memory(tmp_path / "a.db", "one"), Memory(tmp_path / "b.db", "two")
    assert a.begin(NUMBER).who != b.begin(NUMBER).who
    with pytest.raises(ValueError):
        Memory(tmp_path / "c.db", "")


def test_no_phone_number_in_postgres_either(postgres, caplog):
    import psycopg
    caplog.set_level(logging.DEBUG)
    memory = Memory(postgres, "a-secret")
    memory.finish(memory.begin(NUMBER), "done", RIGHT, {"day": "Thursday, ring me on 0400000001"})
    with psycopg.connect(postgres) as db:
        rows = repr(db.execute("SELECT * FROM calls").fetchall())
    assert "Thursday" in rows and "400000001" not in rows + caplog.text


def test_the_money_spent_is_remembered_after_a_restart(database):
    memory = Memory(database, "a-secret")
    assert memory.spent() == 0
    memory.save_spent(1.25)
    memory.save_spent(1.1)
    assert Memory(database, "a-secret").spent() == pytest.approx(1.1)


def test_a_study_can_hold_everyone_at_one_level(database):
    """First call against third call only means something at the same level (the critic, 5 Dec)."""
    memory = Memory(database, "a-secret", level=3)
    for caught in (RIGHT, {}, RIGHT):
        call = memory.begin(NUMBER)
        assert call.level == 3
        memory.finish(call, "done", caught, {})
    assert memory.begin(NUMBER).before == RIGHT


BROWSER = "client:" + "a1" * 12


def test_a_browser_is_its_own_caller_and_is_remembered(memory):
    first = memory.begin(BROWSER)
    assert first.who not in (WITHHELD, memory.begin("anonymous").who) and BROWSER[7:] not in first.who
    memory.finish(first, "done", RIGHT, {})
    assert memory.begin(BROWSER).before == RIGHT
    assert memory.begin("client:" + "b2" * 12).before is None


@pytest.mark.parametrize("odd", ["client:", "client:short", "client:" + "a" * 23 + "!", "client:" + "a" * 25])
def test_a_browser_id_of_the_wrong_shape_is_withheld(memory, odd):
    assert memory.begin(odd).who == WITHHELD


def test_browsers_share_their_own_daily_pool_and_phones_are_not_in_it(database, now):
    memory = Memory(database, "a-secret", clock=lambda: now[0], browsers=3)
    for i in range(3):
        assert memory.can_begin(f"client:{i:024}") and memory.begin(f"client:{i:024}")
    assert not memory.can_begin("client:" + "z" * 24) and memory.begin("client:" + "z" * 24) is None
    assert memory.can_begin(NUMBER) and memory.begin(NUMBER)
    now[0] += 86400
    assert memory.begin("client:" + "z" * 24)


def test_can_begin_says_what_begin_would_without_counting_a_call(memory):
    for _ in range(A_DAY):
        assert memory.can_begin(BROWSER)
        memory.begin(BROWSER)
    assert not memory.can_begin(BROWSER)
    assert memory.can_begin(NUMBER)


def test_the_words_of_a_call_are_kept_without_phone_numbers_or_sound(database):
    """So a tester can say what went wrong out loud during the call, and we can read it afterwards (11 Dec)."""
    memory = Memory(database, "a-secret")
    words = [(3.2, "said", "Dave here!"), (5.0, "caller", "Ring me back on 0400 000 001, the tap is leaking"), (7.1, "cut off after", "Yeah no")]
    memory.finish(memory.begin(NUMBER), "done", RIGHT, {}, words)
    kept = memory.words(1)
    assert kept[0] == [3.2, "said", "Dave here!"] and "the tap is leaking" in kept[1][2]
    assert "0400" not in repr(kept) and "000 001" not in repr(kept)


def test_an_older_database_gets_the_words_column(tmp_path):
    import sqlite3
    db = sqlite3.connect(tmp_path / "old.db")
    db.execute("CREATE TABLE calls (id INTEGER PRIMARY KEY, who TEXT, day INTEGER, level INTEGER, seed BIGINT, outcome TEXT, caught INTEGER, marks TEXT, answers TEXT)")
    db.commit(); db.close()
    memory = Memory(tmp_path / "old.db", "a-secret")
    memory.finish(memory.begin(NUMBER), "done", RIGHT, {}, [(1.0, "caller", "hello")])
    assert memory.words(1) == [[1.0, "caller", "hello"]]
