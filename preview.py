"""Latest-frame transport for the local OBS browser source."""

import asyncio
import struct
import time

import av
from aiohttp import web


class Preview:
    def __init__(self):
        self.clients = 0
        self.updated = asyncio.Event()
        self.packet = None
        self.sequence = 0
        self.delay = None
        self.decoder = None
        self.drawn = 0
        self.last_ack = 0
        self.capture = None
        self.task = None
        self.queue = []
        self.epoch = 0
        self.resets = 0
        self.parallel = False

    def clear(self):
        self.epoch += 1
        self.queue.clear()
        self.capture = None
        self.delay = None
        self.decoder = None
        self.packet = None
        self.parallel = False

    def push(self, payload):
        if not self.clients:
            return
        # Keep USB reads independent of video decoding. Never drop a reference
        # frame and continue decoding dependent frames with the old context.
        if len(self.queue) >= 6:
            self.clear()
            self.resets += 1
            self.parallel = True
        self.queue.append((time.perf_counter(), payload))
        if not self.task or self.task.done():
            self.task = asyncio.create_task(self.process())

    async def process(self):
        while self.queue:
            start, payload = self.queue.pop(0)
            epoch = self.epoch
            if self.decoder is None:
                if not any(
                    unit and (unit[0] & 31) == 7
                    for unit in payload.split(b"\x00\x00\x00\x01")
                ):
                    continue
                self.decoder = av.CodecContext.create("h264", "r")
                self.decoder.thread_count = 3 if self.parallel else 4
                self.decoder.thread_type = "FRAME" if self.parallel else "SLICE"
                if not self.parallel:
                    self.decoder.flags |= 0x80000
            result = await asyncio.to_thread(
                self.convert, self.decoder, payload, start, len(self.queue) >= 2
            )
            if epoch != self.epoch:
                continue
            if result is None:
                self.clear()
                continue
            if not result:
                continue
            self.capture, packet, start = result
            self.packet = (start, packet)
            self.sequence += 1
            self.updated.set()
            self.updated = asyncio.Event()

    @staticmethod
    def convert(decoder, payload, start, skip):
        try:
            packet = av.Packet(payload)
            packet.pts = round(start * 1000000)
            frames = decoder.decode(packet)
        except av.error.FFmpegError:
            return
        if not frames or skip:
            return ()
        frame = frames[-1]
        if frame.pts is not None:
            start = frame.pts / 1000000
        capture = [frame.width, frame.height]
        if max(frame.width, frame.height) > 1920:
            frame = frame.reformat(
                width=frame.width // 2,
                height=frame.height // 2,
                format="yuv420p",
                interpolation="FAST_BILINEAR",
            )
        elif frame.format.name != "yuv420p":
            frame = frame.reformat(format="yuv420p")
        y, u, v = frame.planes
        header = struct.pack(
            "<8I",
            frame.width,
            frame.height,
            y.line_size,
            u.line_size,
            v.line_size,
            y.buffer_size,
            u.buffer_size,
            v.buffer_size,
        )
        return capture, b"".join([header, y, u, v]), start

    async def serve(self, req, origin):
        if req.headers.get("Origin") != origin:
            raise web.HTTPForbidden()
        ws = web.WebSocketResponse(max_msg_size=64, compress=False)
        await ws.prepare(req)
        self.clients += 1
        last = -1
        start = None
        try:
            async for m in ws:
                if m.type != web.WSMsgType.TEXT:
                    break
                if start is not None:
                    self.delay = round(1000 * (time.perf_counter() - start))
                    self.drawn += 1
                    self.last_ack = time.monotonic()
                while not self.packet or last == self.sequence:
                    try:
                        await asyncio.wait_for(self.updated.wait(), 1)
                    except asyncio.TimeoutError:
                        break
                if not self.packet or last == self.sequence:
                    start = None
                    await ws.send_str("idle")
                    continue
                last = self.sequence
                start, data = self.packet
                await ws.send_bytes(data)
        finally:
            self.clients -= 1
            if not self.clients:
                self.clear()
        return ws
