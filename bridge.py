import asyncio
import json
import plistlib
import shutil
import socket
import struct
import time

from aiohttp import web

from preview import Preview

OBS = "udp://127.0.0.1:8840"
REELS = dict(action="apply", lens="back", format="1080p30", portrait=True)


def camera_settings(cmd):
    if not isinstance(cmd, dict) or cmd.get("action") != "apply":
        return None
    if (
        cmd.get("lens") not in ("front", "back", "wide")
        or cmd.get("format") not in ("1080p30", "1080p60", "2160p30", "2160p60")
        or type(cmd.get("portrait")) is not bool
    ):
        return None
    settings = {key: cmd[key] for key in REELS}
    for k, low, high in [
        ("iso", 20, 2000),
        ("focus", 0, 100),
        ("shutter", 30, 500),
        ("kelvin", 3000, 8000),
    ]:
        if k in cmd and type(cmd[k]) in (int, float) and low <= cmd[k] <= high:
            settings[k] = cmd[k]
    return settings


async def mux(kind, **fields):
    r, w = await asyncio.open_connection("127.0.0.1", 27015)
    try:
        data = plistlib.dumps(
            dict(
                MessageType=kind,
                ProgName="Lume",
                ClientVersionString="Lume",
                kLibUSBMuxVersion=3,
                **fields,
            )
        )
        w.write(struct.pack("<IIII", len(data) + 16, 1, 8, 1) + data)
        n, version, typ, tag = struct.unpack(
            "<IIII", await asyncio.wait_for(r.readexactly(16), 3)
        )
        if not (16 < n < 4000000 and version == 1 and typ == 8 and tag == 1):
            raise ValueError("Resposta Apple inválida")
        reply = plistlib.loads(await asyncio.wait_for(r.readexactly(n - 16), 3))
        if kind == "Connect" and reply.get("Number") == 0:
            return r, w
        w.close()
        return reply
    except BaseException:
        w.close()
        raise


class Bridge:
    def __init__(self, prefs=None):
        self.prefs = prefs
        self.settings = REELS.copy()
        if prefs:
            try:
                self.settings = (
                    camera_settings(json.loads(prefs.read_text("utf8")))
                    or self.settings
                )
            except (OSError, ValueError):
                pass
        self.send = None
        self.preview = Preview()
        self.trace = "Nenhum acesso do Safari nesta sessão."
        self.info = "Aguardando USB"
        self.proc = None
        self.mode = ""
        self.count = 0
        self.last = 0
        self.fps = 0
        self.camera = ""
        self.usb_id = None
        self.sessions = 0
        self.max_gap = 0
        self.drops = 0
        self.udp = False
        self.notice = ""
        self.recording = False
        self.reset_base = 0

    async def finish(self):
        self.preview.clear()
        if self.proc:
            p, self.proc = self.proc, None
            p.stdin.close()
            try:
                await asyncio.wait_for(p.wait(), 2)
            except asyncio.TimeoutError:
                p.kill()
                await p.wait()
        self.fps = 0

    async def frame(self, data):
        if not data:
            return
        if data[0] == 0:
            self.camera = data[1:].decode()[:300]
            if "Gravando" in self.camera:
                self.recording = True
            if "Salvo" in self.camera or "Erro ao salvar" in self.camera:
                self.recording = False
            if "Camera" in self.camera or "Câmera" in self.camera:
                self.recording = False
                self.reset_base = self.preview.resets
            if self.camera.startswith("Pausa"):
                await self.finish()
            return
        fps = data[0]
        if fps not in (30, 60) or data[1:5] != b"\0\0\0\1":
            raise ValueError("Vídeo inválido")
        now = time.perf_counter()
        if self.last:
            gap = now - self.last
            self.max_gap = max(self.max_gap, round(gap * 1000))
            if gap > 0.25:
                self.drops += 1
        self.last = now
        self.count += 1
        if not self.udp:
            self.preview.push(data[1:])
            if (
                self.mode == "USB"
                and not self.recording
                and self.settings["format"] != "1080p30"
                and self.preview.resets - self.reset_base >= 2
            ):
                self.settings = dict(self.settings, format="1080p30")
                self.notice = "Prévia sobrecarregada. Voltamos a 1080p30 nesta sessão."
                await self.send(json.dumps(self.settings).encode())
            return
        if self.fps != fps or self.proc.returncode is not None:
            await self.finish()
            self.proc = await asyncio.create_subprocess_exec(
                shutil.which("ffmpeg") or "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-fflags",
                "+genpts",
                "-probesize",
                "32",
                "-analyzeduration",
                "0",
                "-f",
                "h264",
                "-r",
                str(fps),
                "-i",
                "pipe:0",
                "-c:v",
                "copy",
                "-muxdelay",
                "0",
                "-muxpreload",
                "0",
                "-flush_packets",
                "1",
                "-f",
                "mpegts",
                OBS + "?pkt_size=1316",
                stdin=asyncio.subprocess.PIPE,
            )
            self.fps = fps
        self.preview.push(data[1:])
        self.proc.stdin.write(data[1:])
        await self.proc.stdin.drain()

    async def detach(self):
        self.mode = ""
        self.camera = ""
        self.last = 0
        await self.finish()
        self.send = None

    async def usb(self):
        while True:
            try:
                if not self.send:
                    devices = (await mux("ListDevices")).get("DeviceList", [])
                    ids = [
                        d["DeviceID"]
                        for d in devices
                        if d["Properties"].get("ConnectionType") == "USB"
                    ]
                    self.usb_id = ids[0] if ids else None
                    self.info = (
                        "Conecte o iPhone por cabo e desbloqueie-o"
                        if not ids
                        else "Abra Lume no iPhone e ative USB"
                    )
                    for ident in ids:
                        pair = await mux(
                            "Connect", DeviceID=ident, PortNumber=socket.htons(8844)
                        )
                        if not isinstance(pair, tuple):
                            continue
                        r, w = pair
                        if self.send:
                            w.close()
                            break

                        async def send(data):
                            w.write(struct.pack(">I", len(data)) + data)
                            await w.drain()

                        self.send = send
                        self.mode = "USB"
                        self.usb_id = ident
                        self.sessions += 1
                        self.notice = ""
                        self.reset_base = 0
                        if self.prefs and self.prefs.exists():
                            try:
                                self.settings = (
                                    camera_settings(
                                        json.loads(self.prefs.read_text("utf8"))
                                    )
                                    or REELS.copy()
                                )
                            except (OSError, ValueError):
                                self.settings = REELS.copy()
                        else:
                            self.settings = REELS.copy()
                        self.max_gap = self.drops = 0
                        self.preview.resets = 0
                        try:
                            await send(json.dumps(self.settings).encode())
                            while True:
                                n = int.from_bytes(await r.readexactly(4), "big")
                                if not 0 < n <= 16000000:
                                    raise ValueError("Tamanho inválido")
                                await self.frame(await r.readexactly(n))
                        finally:
                            w.close()
                            await self.detach()
                        break
            except ConnectionRefusedError:
                self.info = "Serviço Apple indisponível"
            except (
                OSError,
                ValueError,
                asyncio.IncompleteReadError,
                plistlib.InvalidFileException,
            ):
                self.info = "Conexão interrompida. Verifique o cabo."
            await asyncio.sleep(2)

    async def wifi(self, req):
        if self.send:
            raise web.HTTPConflict()
        ws = web.WebSocketResponse(max_msg_size=16000000, heartbeat=15)
        await ws.prepare(req)
        if self.send:
            await ws.close()
            return ws
        self.send = ws.send_bytes
        self.mode = "Wi-Fi"
        try:
            async for m in ws:
                if m.type == web.WSMsgType.BINARY:
                    await self.frame(m.data)
        finally:
            await self.detach()
        return ws

    async def control(self, req):
        if req.method == "POST":
            if (
                req.headers.get("Origin") != self.origin
                or req.content_type != "application/json"
            ):
                raise web.HTTPForbidden()
            if not self.send:
                raise web.HTTPConflict()
            data = await req.read()
            if len(data) > 12000:
                raise web.HTTPBadRequest()
            try:
                cmd = json.loads(data)
            except ValueError:
                raise web.HTTPBadRequest()
            if not isinstance(cmd, dict):
                raise web.HTTPBadRequest()
            settings = camera_settings(cmd)
            if cmd.get("action") == "apply":
                if not settings:
                    raise web.HTTPBadRequest()
                data = json.dumps(settings).encode()
            elif cmd.get("action") in ("rec", "end", "hide"):
                data = json.dumps({"action": cmd["action"]}).encode()
            elif (
                cmd.get("action") == "play"
                and isinstance(cmd.get("text"), str)
                and type(cmd.get("speed")) is int
                and 10 <= cmd["speed"] <= 100
            ):
                data = json.dumps(
                    dict(action="play", text=cmd["text"][:2600], speed=cmd["speed"]),
                    ensure_ascii=False,
                ).encode()
            else:
                raise web.HTTPBadRequest()
            await self.send(data)
            if settings:
                self.notice = ""
                self.reset_base = self.preview.resets
                self.settings = settings
                if self.prefs and not req.query.get("temporary"):
                    tmp = self.prefs.with_suffix(".tmp")
                    tmp.write_bytes(data)
                    tmp.replace(self.prefs)
        live = bool(self.mode and self.last and time.perf_counter() - self.last < 1)
        return web.json_response(
            dict(
                settings=self.settings,
                capture=self.preview.capture if live else None,
                preview_clients=self.preview.clients,
                drawn=self.preview.drawn,
                pc_ms=self.preview.delay if live else None,
                trace=self.trace,
                mode=self.mode,
                info=self.camera if self.mode else self.info,
                frames=self.count,
                live=live,
                recording=self.recording,
                usb_detected=self.usb_id is not None,
                sessions=self.sessions,
                max_gap_ms=self.max_gap,
                pauses=self.drops,
                resets=self.preview.resets,
                notice=self.notice,
                parallel=self.preview.parallel,
            )
        )
