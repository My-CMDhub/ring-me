"""A pretend phone: Twilio Media Streams over a real WebSocket, with no phone and no cost.

Every 20 ms it sends one slice of the caller and plays one slice from its buffer, as a handset would. `said` and `heard` are
those slices on one clock, so a late or missing slice shows up as silence, exactly where the caller would have heard it.
"""
import asyncio
import base64
import json
from collections import deque

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

SILENCE = b"\xff" * 160
TICK = 0.02


class FakePhone:
    def __init__(self, url, params=None, call_sid="CA1"):
        self.url, self.params, self.call_sid = url, params or {}, call_sid
        self.said, self.heard = [], []
        self.ended = asyncio.Event()                # the far end closed the line
        self._mouth, self._ear, self._count = deque(), deque(), 0

    async def __aenter__(self):
        self.ws = await connect(self.url)
        await self._send({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        await self._send({"event": "start", "sequenceNumber": "1", "streamSid": "MZ1", "start": {
            "accountSid": "AC1", "streamSid": "MZ1", "callSid": self.call_sid, "tracks": ["inbound"],
            "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
            "customParameters": self.params}})
        self._tasks = [asyncio.create_task(self._clock()), asyncio.create_task(self._listen())]
        return self

    async def __aexit__(self, *_):
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        await self.ws.close()

    def say(self, ulaw):
        """Queue the caller's voice, 8 kHz mu-law. It goes out one slice at a time."""
        for i in range(0, len(ulaw), 160):
            self._mouth.append(ulaw[i:i + 160].ljust(160, b"\xff"))

    @property
    def speaking(self):
        return bool(self._mouth)

    async def hang_up(self):
        self._tasks[0].cancel()
        await self._send({"event": "stop", "streamSid": "MZ1", "stop": {"accountSid": "AC1", "callSid": self.call_sid}})
        await self.ws.close()

    async def _send(self, message):
        await self.ws.send(json.dumps(message))

    async def _clock(self):
        loop = asyncio.get_running_loop()
        due = loop.time()
        while not self.ended.is_set():
            mine = self._mouth.popleft() if self._mouth else SILENCE
            self.said.append(mine)
            self.heard.append(self._ear.popleft() if self._ear else SILENCE)
            self._count += 1
            try:
                await self._send({"event": "media", "sequenceNumber": str(self._count + 1), "streamSid": "MZ1", "media": {
                    "track": "inbound", "chunk": str(self._count), "timestamp": str(self._count * 20),
                    "payload": base64.b64encode(mine).decode()}})
            except ConnectionClosed:
                return
            due += TICK
            await asyncio.sleep(max(0, due - loop.time()))

    async def _listen(self):
        try:
            async for message in self.ws:
                m = json.loads(message)
                if m["event"] == "media":
                    assert m["streamSid"] == "MZ1"
                    self._ear.append(base64.b64decode(m["media"]["payload"]))
                elif m["event"] == "clear":
                    self._ear.clear()
        except ConnectionClosed:
            pass
        self.ended.set()
