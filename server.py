import argparse
import asyncio
import datetime as dt
import ipaddress
import json
import secrets
import ssl
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

import qrcode
import qrcode.image.svg
from aiohttp import web
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from bridge import Bridge
from local_address import local_address

ROOT = Path(__file__).resolve().parent
testing = "--test" in sys.argv
pc_port, phone_port = (18731, 18732) if testing else (8841, 8842)
local = f"127.0.0.1:{pc_port}"


parser = argparse.ArgumentParser(description="Lume Community")
parser.add_argument(
    "--wifi",
    type=local_address,
    metavar="IP",
    help="IPv4 privado do PC para o modo opcional de rede local",
)
parser.add_argument(
    "--usb", action="store_true", help="Conectar ao Lume pelo serviço USB da Apple"
)
parser.add_argument("--quiet", action="store_true")
parser.add_argument(
    "--obs", action="store_true", help="Abrir o OBS Studio se encontrado"
)
parser.add_argument(
    "--udp", action="store_true", help="Ativar a saída local MPEG-TS via FFmpeg"
)
parser.add_argument(
    "--share-ipa", type=Path, help="Compartilhar um IPA por 10 minutos com --wifi"
)
args = parser.parse_args([] if testing or __name__ != "__main__" else None)
if __name__ == "__main__" and not (args.usb or args.wifi or testing):
    parser.error("Escolha --usb ou --wifi IP")
if args.share_ipa and (
    not args.wifi
    or not args.share_ipa.is_file()
    or args.share_ipa.suffix.lower() != ".ipa"
):
    parser.error("Informe um arquivo .ipa e o IPv4 local com --wifi.")
share_path = "/ipa/" + secrets.token_urlsafe(24)
expires = time.monotonic() + 600
ip = args.wifi or "127.0.0.1"
remote = f"{ip}:{phone_port}"
token = secrets.token_urlsafe(24)
safari_key = secrets.token_urlsafe(24)
url = f"https://{remote}/#{safari_key}"
qr = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage).to_string().decode()
key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, ip)])
now = dt.datetime.now(dt.timezone.utc)
cert = (
    x509.CertificateBuilder()
    .subject_name(name)
    .issuer_name(name)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(now - dt.timedelta(minutes=5))
    .not_valid_after(now + dt.timedelta(days=30))
    .add_extension(
        x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), False
    )
    .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
    .sign(key, hashes.SHA256())
)

tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
with tempfile.TemporaryDirectory() as folder:
    pem = Path(folder) / "tls.pem"
    pem.write_bytes(
        cert.public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    tls.load_cert_chain(pem)


bridge = Bridge(None if testing else ROOT / "camera-local.json")
bridge.origin = "http://" + local
bridge.udp = args.udp
shutdown = asyncio.Event()
native_url = f"lumecommunity://{remote}/pair?pin={cert.fingerprint(hashes.SHA256()).hex()}&key={token}"
native_qr = (
    qrcode.make(native_url, image_factory=qrcode.image.svg.SvgPathImage)
    .to_string()
    .decode()
)
clients = {}


async def signal(req):
    phone = req.secure
    origin = "https://" + remote if phone else "http://" + local
    if req.headers.get("Origin") != origin:
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=12, max_msg_size=65536)
    await ws.prepare(req)
    ident = "camera" if phone else secrets.token_hex(8)
    try:
        if phone:
            if await ws.receive_str(timeout=8) != safari_key:
                return ws
            if ident in clients:
                await ws.send_json(dict(type="busy"))
                return ws
        if phone:
            bridge.trace = "Safari conectado. Toque em Ativar câmera no iPhone."
        clients[ident] = ws

        async def notify(kind):
            for other, peer in list(clients.items()):
                if other != ident and "camera" in (ident, other) and not peer.closed:
                    await peer.send_json(dict(type=kind, src=ident))

        await notify("join")
        async for msg in ws:
            if msg.type != web.WSMsgType.TEXT:
                break
            data = json.loads(msg.data)
            if phone and data.get("type") == "offer":
                bridge.trace = "O celular enviou a oferta de vídeo."
            dest = data.get("to")
            if dest != ident and "camera" in (dest, ident) and dest in clients:
                await clients[dest].send_json(dict(data, src=ident))
    finally:
        if clients.get(ident) is ws:
            del clients[ident]
            await notify("leave")
        await ws.close()
    return ws


async def page(req):
    if req.host != (remote if req.secure else local):
        raise web.HTTPForbidden()
    if (
        not req.secure
        and req.path in ("/", "/obs", "/ws")
        and not (args.wifi or testing)
    ):
        if req.path == "/":
            raise web.HTTPFound("/pro")
        raise web.HTTPNotFound()
    if (
        req.path == "/native"
        and req.secure
        and req.headers.get("Authorization") == "Bearer " + token
    ):
        return await bridge.wifi(req)
    if (
        req.secure
        and args.share_ipa
        and req.path == share_path
        and time.monotonic() < expires
    ):
        return web.FileResponse(
            args.share_ipa,
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Disposition": 'attachment; filename="Lume.ipa"',
                "Cache-Control": "no-store",
            },
        )
    if req.secure and req.path not in ("/", "/ws"):
        raise web.HTTPNotFound()
    if not req.secure:
        if (
            req.path == "/shutdown"
            and req.method == "POST"
            and req.headers.get("Origin") == "http://" + local
            and req.headers.get("X-Lume") == "stop"
        ):
            shutdown.set()
            return web.Response(text="OK")
        if req.path == "/frames":
            return await bridge.preview.serve(req, bridge.origin)
        if req.path == "/preview":
            return web.Response(
                text=(ROOT / "preview.html").read_text("utf8"),
                content_type="text/html",
                headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"},
            )
        if req.path == "/control":
            return await bridge.control(req)
        if req.path == "/pro":
            pairing = (
                ('<a href="/">Safari</a>' + native_qr)
                if args.wifi or testing
                else "<p>Wi-Fi desativado. Use --wifi com o IPv4 privado deste PC para habilitar.</p>"
            )
            if args.share_ipa and time.monotonic() < expires:
                transfer = (
                    qrcode.make(
                        "https://" + remote + share_path,
                        image_factory=qrcode.image.svg.SvgPathImage,
                    )
                    .to_string()
                    .decode()
                )
                pairing += (
                    "<h3>Transferir IPA</h3><p>Expira em dez minutos após iniciar o servidor. Confira o certificado no painel Safari.</p>"
                    + transfer
                )
            return web.Response(
                text=(ROOT / "pro.html").read_text("utf-8").replace("@QR", pairing),
                content_type="text/html",
                headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY"},
            )
    if req.path not in ("/", "/ws", "/obs"):
        raise web.HTTPNotFound()
    if req.secure and req.path == "/":
        bridge.trace = "Safari solicitou a página. Aguardando conexão de vídeo."
    if req.path == "/ws":
        return await signal(req)
    role = "phone" if req.secure else ("obs" if req.path == "/obs" else "desk")
    html = (
        (ROOT / "studio.html")
        .read_text("utf-8")
        .replace("@ROLE", role)
        .replace("127.0.0.1:8731", local)
    )
    if role == "desk":
        html = (
            html.replace("@QR", qr)
            .replace("@IP", remote)
            .replace("@SHA", cert.fingerprint(hashes.SHA256()).hex(":").upper())
        )
    return web.Response(
        text=html,
        content_type="text/html",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        },
    )


def endpoints():
    listeners = [("127.0.0.1", pc_port, None)]
    if args.wifi or testing:
        listeners.append((ip, phone_port, tls))
    return listeners


async def main():
    listeners = endpoints()
    runners = []
    for host, port, ctx in listeners:
        app = web.Application()
        app.router.add_get("/{route:|ws|obs|pro|control|native|frames|preview}", page)
        if ctx and args.share_ipa:
            app.router.add_get(share_path, page)
        app.router.add_post("/control", page)
        app.router.add_post("/shutdown", page)
        runner = web.AppRunner(app, access_log=None)
        runners.append(runner)
        await runner.setup()
        await web.TCPSite(runner, host, port, ssl_context=ctx).start()
    print(
        "Lume Community   http://" + local + "/pro   |   Ctrl+C para sair", flush=True
    )
    if args.obs and not testing:
        from launcher import open_obs

        open_obs()
    if not args.quiet and not testing:
        webbrowser.open("http://" + local + "/pro")
    task = asyncio.create_task(
        bridge.usb() if args.usb and not testing else shutdown.wait()
    )
    try:
        await shutdown.wait()
    finally:
        await asyncio.sleep(0.15)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await bridge.finish()
        for runner in runners:
            await runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
