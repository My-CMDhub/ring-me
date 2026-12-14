"""Dave rings one consenting tester. Private: run by hand, never a public form, and the tester's number is never kept or shown."""
import pytest

from scripts import ring


class FakeCalls:
    def __init__(self):
        self.made = []

    def create(self, **kw):
        self.made.append(kw)
        return type("Call", (), {"sid": "CA123"})()


def test_it_rings_the_tester_from_our_number_and_sends_twilio_to_our_door(capsys):
    calls = FakeCalls()
    ring.ring("+61400000001", calls, {"PUBLIC_URL": "https://ring.example/", "RING_FROM": "+61300000000"}, sure=lambda: True)
    made, = calls.made
    assert made["to"] == "+61400000001" and made["from_"] == "+61300000000"
    assert made["url"] == "https://ring.example/voice" and made["method"] == "POST"
    assert 300 < made["time_limit"] <= 330                           # after our own 300 s limit, so "time up" is heard; Twilio hangs up even if our server doesn't
    assert "400000001" not in capsys.readouterr().out


def test_nothing_happens_without_a_yes():
    calls = FakeCalls()
    ring.ring("+61400000001", calls, {"PUBLIC_URL": "https://ring.example", "RING_FROM": "+61300000000"}, sure=lambda: False)
    assert calls.made == []


@pytest.mark.parametrize("number", ["0400000001", "61400000001", "+61 400 000 001", "hello", ""])
def test_only_a_full_international_number_is_rung(number):
    with pytest.raises(SystemExit):
        ring.ring(number, FakeCalls(), {"PUBLIC_URL": "https://ring.example", "RING_FROM": "+61300000000"}, sure=lambda: True)


@pytest.mark.parametrize("missing", [{"PUBLIC_URL": ""}, {"PUBLIC_URL": None}, {"RING_FROM": ""}])
def test_it_refuses_before_ringing_when_our_address_or_number_is_missing(missing):
    """First real try, 11 Dec: PUBLIC_URL was set on Heroku only, so Twilio was sent "/voice" and refused."""
    calls = FakeCalls()
    env = {"PUBLIC_URL": "https://ring.example", "RING_FROM": "+14422553283"} | missing
    with pytest.raises(SystemExit):
        ring.ring("+61400000001", calls, env, sure=lambda: True)
    assert calls.made == []
