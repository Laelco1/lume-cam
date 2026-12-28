import asyncio
import struct
import subprocess
import sys

sys.argv.append("--test")
from preview import Preview


async def test():
    p = Preview()
    p.clients = 1
    payload = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=size=2160x3840:rate=30",
            "-frames:v",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-f",
            "h264",
            "pipe:1",
        ]
    )
    p.push(payload)
    await p.task
    assert p.capture == [2160, 3840]
    assert struct.unpack_from("<2I", p.packet[1]) == (1080, 1920)
    p.push(payload)
    p.clear()
    await p.task
    assert p.packet is None
    for _ in range(10):
        p.push(payload)
    await p.task
    assert p.resets == 1 and p.parallel and p.capture == [2160, 3840]
    print("4K -> 1080p, clear and recovery OK")


asyncio.run(test())
