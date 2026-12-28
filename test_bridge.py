import asyncio
import json
import re
import socket
import subprocess
import sys
import threading

sys.argv.append("--test")
import bridge


async def run():
    port = 18840
    bridge.OBS = "udp://127.0.0.1:" + str(port)
    out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    out.bind(("127.0.0.1", port))
    out.settimeout(0.5)
    chunks = []

    def capture():
        while True:
            try:
                chunks.append(out.recv(65536))
            except TimeoutError:
                if chunks:
                    break

    source = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1920x1080:rate=30",
            "-frames:v",
            "45",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-x264-params",
            "aud=1:bframes=0",
            "-f",
            "h264",
            "pipe:1",
        ]
    )
    frames = [f for f in re.split(b"(?=\x00\x00\x00\x01\x09)", source) if f]
    assert len(frames) == 45
    reader = asyncio.StreamReader()
    commands = []

    class Writer:
        def write(self, data):
            assert int.from_bytes(data[:4], "big") == len(data) - 4
            commands.append(json.loads(data[4:]))

        async def drain(self):
            pass

        def close(self):
            pass

    async def fake(kind, **kw):
        if kind == "ListDevices":
            return dict(
                DeviceList=[dict(DeviceID=1, Properties=dict(ConnectionType="USB"))]
            )
        assert kw["PortNumber"] == socket.htons(8844)
        return reader, Writer()

    bridge.mux = fake
    b = bridge.Bridge()
    b.udp = True
    task = asyncio.create_task(b.usb())
    await asyncio.sleep(0.05)
    await b.send(b'{"action":"rec"}')
    assert commands == [
        dict(action="apply", lens="back", format="1080p30", portrait=True),
        dict(action="rec"),
    ]
    th = threading.Thread(target=capture, daemon=True)
    th.start()
    for f in frames:
        reader.feed_data((len(f) + 1).to_bytes(4, "big") + bytes([30]) + f)
        await asyncio.sleep(0.033)
    reader.feed_eof()
    await asyncio.sleep(0.8)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    th.join(1)
    out.close()
    ts = b"".join(chunks)
    result = subprocess.check_output(
        [
            "ffprobe",
            "-loglevel",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height,nb_read_frames,r_frame_rate",
            "-of",
            "json",
            "pipe:0",
        ],
        input=ts,
    )
    stream = json.loads(result)["streams"][0]
    print(stream)
    assert int(stream["nb_read_frames"]) == 45 and stream["width"] == 1920


asyncio.run(run())
