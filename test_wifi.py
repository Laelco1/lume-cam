import asyncio
import sys

sys.argv.append("--test")
import aiohttp

import server


async def test():
    sys.argv.append("--quiet")
    task = asyncio.create_task(server.main())
    await asyncio.sleep(0.5)
    host = "http://" + server.local
    async with aiohttp.ClientSession() as c:
        async with c.ws_connect(
            "wss://" + server.remote + "/native",
            ssl=aiohttp.Fingerprint(server.cert.fingerprint(server.hashes.SHA256())),
            headers={"Authorization": "Bearer " + server.token},
        ) as ws:
            await ws.send_bytes(b"\0camera ready")
            await asyncio.sleep(0.1)
            r = await c.get(host + "/control")
            d = await r.json()
            assert d["mode"] == "Wi-Fi" and d["info"] == "camera ready"
            r = await c.post(
                host + "/control", json={"action": "rec"}, headers={"Origin": host}
            )
            assert r.status == 200 and server.json.loads(await ws.receive_bytes()) == {
                "action": "rec"
            }
            r = await c.post(host + "/control", json={"action": "end"})
            assert r.status == 403
            print("Wi-Fi + control OK")
        await c.post(host + "/shutdown", headers={"Origin": host, "X-Lume": "stop"})
        await asyncio.wait_for(task, 3)


asyncio.run(test())
