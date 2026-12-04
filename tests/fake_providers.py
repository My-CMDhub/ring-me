"""Stand-ins for Deepgram Flux and Cartesia on real local sockets, with the message shapes in their docs."""
import asyncio
import base64
import json
import struct

from websockets.asyncio.server import serve


class FakeServer:
    async def __aenter__(self):
        self.connections, self.headers, self.paths, self.refuse = [], [], [], False
        self._server = await serve(self._handle, "127.0.0.1", 0, process_request=self._gate)
        self.url = f"ws://127.0.0.1:{self._server.sockets[0].getsockname()[1]}/"
        return self

    def _gate(self, connection, request):
        if self.refuse:
            return connection.respond(503, "no")

    async def __aexit__(self, *_):
        self._server.close()
        await self._server.wait_closed()

    async def _handle(self, ws):
        self.connections.append(ws)
        self.headers.append(ws.request.headers)
        self.paths.append(ws.request.path)
        await self.serve_one(ws)

    async def drop(self):
        """The network goes away without a goodbye."""
        self.connections[-1].transport.abort()
        await asyncio.sleep(0.05)


class FakeDeepgram(FakeServer):
    def __init__(self):
        self.audio, self.closed_politely = b"", False

    async def serve_one(self, ws):
        await ws.send(json.dumps({"type": "Connected", "request_id": "r", "sequence_id": 0}))
        async for message in ws:
            if isinstance(message, bytes):
                self.audio += message
            elif json.loads(message)["type"] == "CloseStream":
                self.closed_politely = True
                return

    async def tell(self, event, transcript=""):
        await self.connections[-1].send(json.dumps({
            "type": "TurnInfo", "request_id": "r", "sequence_id": 1, "event": event, "turn_index": 0, "audio_window_start": 0,
            "audio_window_end": 1, "transcript": transcript, "words": [], "end_of_turn_confidence": 0.5}))

    async def turn(self, text, gap=0.02):
        """A caller says one whole thing."""
        words = text.split()
        await self.tell("StartOfTurn", words[0])
        await asyncio.sleep(gap)
        await self.tell("Update", text)
        await asyncio.sleep(gap)
        await self.tell("EndOfTurn", text)


class FakeCartesia(FakeServer):
    """Says every word as 100 ms of a steady loud sound."""
    def __init__(self, word_ms=100):
        self.requests, self.cancelled, self.trouble, self.word_ms = [], [], [], word_ms

    @property
    def texts(self):
        return [r["transcript"] for r in self.requests]

    async def serve_one(self, ws):
        async for message in ws:
            m = json.loads(message)
            if m.get("cancel"):
                self.cancelled.append(m["context_id"])
                continue
            self.requests.append(m)
            trouble = self.trouble.pop(0) if self.trouble else None
            if trouble == "drop":
                ws.transport.abort()
                return
            if trouble == "hang":
                continue
            base = {"context_id": m["context_id"], "status_code": 206, "done": False}
            if trouble == "error":
                await ws.send(json.dumps(base | {"type": "error", "status_code": 500, "done": True, "title": "t", "message": "m"}))
                continue
            words, s = m["transcript"].split(), self.word_ms / 1000
            await ws.send(json.dumps(base | {"type": "timestamps", "word_timestamps": {
                "words": words, "start": [i * s for i in range(len(words))], "end": [(i + 1) * s for i in range(len(words))]}}))
            one = struct.pack("<h", 12000) * (8 * self.word_ms)
            for i in range(len(words)):
                await ws.send(json.dumps(base | {"type": "chunk", "data": base64.b64encode(one).decode(), "step_time": 1}))
                if trouble == "drop halfway" and i == len(words) // 2:
                    ws.transport.abort()
                    return
            await ws.send(json.dumps(base | {"type": "done", "done": True}))
