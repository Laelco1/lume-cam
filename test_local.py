"""Offline behavior checks. No camera, Apple service or external network needed."""

import asyncio
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

import server
from bridge import Bridge
from local_address import local_address


async def check():
    assert server.endpoints() == [("127.0.0.1", 8841, None)]
    assert not server.args.usb and not server.args.wifi and not server.args.share_ipa
    for ip in ("0.0.0.0", "127.0.0.1", "203.0.113.1", "::", "localhost"):
        try:
            local_address(ip)
        except ValueError:
            continue
        raise AssertionError(ip)
    assert local_address("10.0.0.1") == "10.0.0.1"
    calls = []

    async def local_stub(kind, **kwargs):
        calls.append(kind)
        return {
            "DeviceList": [
                {"DeviceID": 42, "Properties": {"ConnectionType": "Network"}}
            ]
        }

    b = Bridge()
    with patch("bridge.mux", local_stub):
        t = asyncio.create_task(b.usb())
        await asyncio.sleep(0.05)
        t.cancel()
        await asyncio.gather(t, return_exceptions=True)
    assert calls == ["ListDevices"]
    with tempfile.TemporaryDirectory() as work:
        file = Path(work) / "camera-local.json"
        file.write_text(
            json.dumps(
                dict(
                    action="apply",
                    lens="back",
                    format="1080p30",
                    portrait=True,
                    text="not a preference",
                )
            )
        )
        assert "text" not in Bridge(file).settings
    print("Local defaults, USB selection, preference fields OK")


asyncio.run(check())
