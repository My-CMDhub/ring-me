"""Counts what every paid request costs, and refuses the one that would go past the limit.

Charge before the request goes out, using the most it could cost. Refund the difference once the real use is known.
Prices were read from the providers' own pages on 5 Dec 2026. Where two applied, this uses the dearer one.
"""
import fcntl
import json
from pathlib import Path

LIMIT = 3.00                        # US dollars, in total, over the life of the file
MODEL_IN, MODEL_OUT = 0.20e-6, 1.20e-6      # gpt-5.6-luna, a token, ignoring the cheaper cached rate
VOICE = 65e-6                       # Cartesia, a character: the Pro plan's overage rate
SPEECH = 2 * 0.0077 / 60            # Deepgram Flux, a second: doubled, as the price of opting out of training isn't published


class OverBudget(Exception):
    pass


def model_cost(tokens_in, tokens_out):
    return tokens_in * MODEL_IN + tokens_out * MODEL_OUT


def voice_cost(text):
    return len(text) * VOICE


def speech_cost(seconds):
    return seconds * SPEECH


class Meter:
    def __init__(self, path, limit=LIMIT):
        self.path, self.limit = Path(path), limit

    def _change(self, kind, usd):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a+") as f:            # the lock also holds between separate programs
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            text = f.read()
            try:
                spent = json.loads(text) if text else {}
            except ValueError:
                raise OverBudget(f"{self.path} is damaged, so the total is unknown") from None
            if usd > 0 and sum(spent.values()) + usd > self.limit + 1e-9:
                raise OverBudget(f"{kind} needs ${usd:.4f}, ${sum(spent.values()):.4f} of ${self.limit:.2f} is spent")
            spent[kind] = round(spent.get(kind, 0) + usd, 8)
            f.truncate(0)
            f.write(json.dumps(spent))

    def charge(self, kind, usd):
        self._change(kind, usd)

    def refund(self, kind, usd):
        self._change(kind, -usd)

    @property
    def total(self):
        return sum(json.loads(self.path.read_text()).values()) if self.path.exists() else 0.0
