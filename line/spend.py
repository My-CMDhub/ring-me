"""Counts what every paid request costs, and refuses the one that would go past the limit.

Charge before the request goes out, using the most it could cost. Refund the difference once the real use is known.
Prices were read from the providers' own pages on 5 Dec 2026. Where two applied, this uses the dearer one.
"""
import fcntl
import json
import math
from pathlib import Path

LIMIT = 3.00                        # US dollars, in total, over the life of the file
# A token in and out, ignoring the cheaper cached rate. OpenAI's pricing page, read 20 Dec 2026. A model not here can't be metered.
MODEL_PRICES = {"gpt-5.6-luna": (0.20e-6, 1.20e-6), "gpt-6-luna": (0.10e-6, 0.50e-6),
                "gpt-6-sol": (2.00e-6, 10.00e-6)}   # OpenAI pricing page, read 20 Dec 2026
MODEL_IN, MODEL_OUT = MODEL_PRICES["gpt-5.6-luna"]                  # the default, and the bench judge's
VOICE = 65e-6                       # Cartesia, a character: the Pro plan's overage rate
SPEECH = 2 * 0.0077 / 60            # Deepgram Flux, a second: doubled, as the price of opting out of training isn't published


class OverBudget(Exception):
    pass


def model_cost(tokens_in, tokens_out, name="gpt-5.6-luna"):
    price_in, price_out = MODEL_PRICES[name]
    return tokens_in * price_in + tokens_out * price_out


def voice_cost(text):
    return len(text) * VOICE


def speech_cost(seconds):
    return seconds * SPEECH


class Meter:
    def __init__(self, path, limit=LIMIT):
        if not math.isfinite(limit):
            raise ValueError("the spend limit has to be a number")
        self.path, self.limit = Path(path).resolve(), limit

    def _read(self):
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text())
        except ValueError:
            raise OverBudget(f"{self.path} is damaged, so the total is unknown") from None

    def _change(self, kind, usd, even_over=False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path.with_suffix(".lock"), "w") as lock:     # also holds between separate programs
            fcntl.flock(lock, fcntl.LOCK_EX)
            spent = self._read()
            if usd > 0 and not even_over and sum(spent.values()) + usd > self.limit + 1e-9:
                raise OverBudget(f"{kind} needs ${usd:.4f}, ${sum(spent.values()):.4f} of ${self.limit:.2f} is spent")
            spent[kind] = round(spent.get(kind, 0) + usd, 8)
            new = self.path.with_suffix(".new")
            new.write_text(json.dumps(spent))
            new.replace(self.path)                                  # all or nothing, so a full disk can't empty the count

    def charge(self, kind, usd):
        self._change(kind, usd)

    def refund(self, kind, usd):
        self._change(kind, -usd)

    def at_least(self, usd):
        """After a restart on an empty disk: what had been spent before it still counts, even if that's over the limit."""
        if self.total < usd:
            self._change("before the last restart", usd - self.total, even_over=True)

    @property
    def total(self):
        return sum(self._read().values())

    def can_pay(self, usd):
        try:
            return self.total + usd <= self.limit
        except OverBudget:
            return False
