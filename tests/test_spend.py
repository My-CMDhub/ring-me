"""No paid request goes out once the money is gone."""
import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from line.spend import Meter, OverBudget, model_cost, speech_cost, voice_cost


def test_it_adds_up_and_remembers_after_a_restart(tmp_path):
    Meter(tmp_path / "s.json").charge("voice", 0.25)
    m = Meter(tmp_path / "s.json")
    m.charge("model", 0.50)
    assert m.total == pytest.approx(0.75)
    assert json.loads((tmp_path / "s.json").read_text()) == {"voice": 0.25, "model": 0.5}


def test_it_refuses_the_request_that_would_pass_three_dollars_and_does_not_count_it(tmp_path):
    m = Meter(tmp_path / "s.json")
    m.charge("voice", 2.99)
    with pytest.raises(OverBudget):
        m.charge("voice", 0.02)
    assert m.total == pytest.approx(2.99)
    m.charge("voice", 0.01)


def test_a_refund_lowers_the_total_after_an_estimate_was_too_high(tmp_path):
    m = Meter(tmp_path / "s.json")
    m.charge("model", 0.10)
    m.refund("model", 0.08)
    assert m.total == pytest.approx(0.02)


def test_a_damaged_file_stops_spending_instead_of_starting_from_zero(tmp_path):
    (tmp_path / "s.json").write_text("{")
    with pytest.raises(OverBudget):
        Meter(tmp_path / "s.json").charge("voice", 0.01)


def test_many_requests_at_once_cannot_slip_past_the_limit(tmp_path):
    def one(_):
        try:
            Meter(tmp_path / "s.json").charge("voice", 0.25)
            return 1
        except OverBudget:
            return 0
    with ThreadPoolExecutor(16) as pool:
        assert sum(pool.map(one, range(40))) == 12
    assert Meter(tmp_path / "s.json").total == pytest.approx(3.0)


def test_prices_are_the_ones_looked_up_on_5_december():
    assert model_cost(1_000_000, 0) == pytest.approx(0.20)
    assert model_cost(0, 1_000_000) == pytest.approx(1.20)
    assert voice_cost("x" * 1000) == pytest.approx(0.065)
    assert speech_cost(60) == pytest.approx(0.0154)
