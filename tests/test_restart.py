"""Heroku wipes the disk every day. The limits, the memory and the money spent have to be there afterwards."""
import asyncio
import shutil

import pytest

from line.app import RESERVE
from line.memory import A_DAY, Memory
from line.spend import Meter
from tests.fake_phone import FakePhone
from tests.test_app import run


def wipe(tmp_path):
    shutil.rmtree(tmp_path / "disk", ignore_errors=True)
    return tmp_path / "disk"


def test_the_days_calls_still_count_after_a_restart(tmp_path, postgres):
    async def before(door):
        for i in range(A_DAY):
            assert "<Stream" in (await door.post("/voice", sid=f"CA{i}")).text

    async def after(door):
        assert "tomorrow" in (await door.post("/voice", sid="CA-sixth")).text
    run(wipe(tmp_path), before, DATABASE_URL=postgres)
    run(wipe(tmp_path), after, DATABASE_URL=postgres)


def test_the_money_still_counts_after_a_restart(tmp_path, postgres):
    async def call(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            await asyncio.sleep(1)
            assert Memory(postgres, "s").spent() >= RESERVE         # if the server dies now, the whole call is counted
            await phone.hang_up()
            await asyncio.sleep(0.5)
    run(wipe(tmp_path), call, DATABASE_URL=postgres)
    spent = Meter(tmp_path / "disk/spend.json").total
    assert 0 < spent < RESERVE and Memory(postgres, "s").spent() == pytest.approx(spent)

    async def nothing(door):
        pass
    for _ in range(2):                                              # and starting twice doesn't count it twice
        run(wipe(tmp_path) if _ == 0 else tmp_path / "disk", nothing, DATABASE_URL=postgres)
        assert Meter(tmp_path / "disk/spend.json").total == pytest.approx(spent)


def test_a_line_that_had_spent_its_limit_stays_closed(tmp_path, postgres):
    Memory(postgres, "s").save_spent(3.4)

    async def scene(door):
        assert "<Stream" not in (await door.post("/voice")).text
    run(wipe(tmp_path), scene, DATABASE_URL=postgres)


def test_a_database_that_goes_away_gets_a_sorry_and_no_call(tmp_path, postgres, monkeypatch, caplog):
    def gone(*_):
        raise OSError("postgres://user:hunter2@host")

    async def scene(door):
        monkeypatch.setattr(Memory, "begin", gone)
        r = await door.post("/voice")
        assert r.status_code == 200 and "<Say" in r.text and "<Stream" not in r.text
    run(wipe(tmp_path), scene, DATABASE_URL=postgres)
    assert "hunter2" not in caplog.text


@pytest.mark.parametrize("which", ["save_spent", "finish"])
def test_losing_the_database_during_a_call_does_not_break_the_line(tmp_path, monkeypatch, which):
    def gone(*_):
        raise OSError("gone")

    async def scene(door):
        token = await door.token()
        monkeypatch.setattr(Memory, which, gone)
        async with FakePhone(f"ws://{door.at}/media", {"token": token}) as phone:
            await asyncio.sleep(0.6)
            assert len(door.dg.connections) == (which == "finish")  # money that can't be counted isn't spent
            if which == "finish":
                await phone.hang_up()
        assert (await door.http.get("/health")).json() == {"ok": True, "model": "ok"}
    run(tmp_path, scene)


def test_a_restart_in_the_middle_of_a_call_is_quick_and_keeps_the_count(tmp_path, postgres):
    async def scene(door):
        async with FakePhone(f"ws://{door.at}/media", {"token": await door.token()}) as phone:
            await asyncio.sleep(1)
            door.server.should_exit = True                          # what Heroku's SIGTERM does; it allows 30 seconds
            await asyncio.wait_for(asyncio.shield(door.task), 10)
            await asyncio.wait_for(phone.ended.wait(), 2)
    run(wipe(tmp_path), scene, DATABASE_URL=postgres)
    assert 0 < Memory(postgres, "s").spent() < RESERVE
