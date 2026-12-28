import sys

sys.argv.append("--test")
import asyncio
import os
import threading

from playwright.sync_api import sync_playwright

import server

sys.argv.append("--quiet")
loop = asyncio.new_event_loop()
thread = threading.Thread(
    target=loop.run_until_complete, args=(server.main(),), daemon=True
)
thread.start()
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=os.getenv("LUME_BROWSER", "chromium"),
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                "--no-proxy-server",
            ],
        )
        ctx = browser.new_context(ignore_https_errors=True)
        desk, obs, phone = [ctx.new_page() for _ in range(3)]
        for p in [desk, obs, phone]:
            p.on("pageerror", lambda e: print("ERROR", e))
            p.on(
                "console",
                lambda m: print(m.text[:140]) if m.type == "warning" else None,
            )
        desk.goto("http://" + server.local)
        obs.goto("http://" + server.local + "/obs")
        print(desk.locator("#qr svg").count())
        phone.set_viewport_size({"width": 390, "height": 844})
        phone.goto(server.url)
        assert phone.locator("#openCam").is_visible()
        assert phone.locator("video").count() == 0
        pro = ctx.new_page()
        pro.goto("http://" + server.local + "/pro")
        assert pro.locator("svg").count() == 1
        assert pro.locator("input[type=range]").count() == 5
        phone.evaluate(
            """async()=>{const gum=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices); navigator.mediaDevices.getUserMedia=c=>{delete c.video.facingMode;return gum(c)}}"""
        )
        phone.locator("#openCam").click()
        phone.wait_for_timeout(6500)
        for p in [desk, obs, phone]:
            print(
                p.locator("#status").text_content(),
                p.locator("footer").text_content(),
                p.locator("#error").text_content(),
            )
        for p in (desk, obs):
            assert p.evaluate("video.videoWidth>0")
        phone.locator("#stop").click()
        obs.wait_for_function("!video.srcObject", timeout=5000)
        phone.locator("#openCam").click()
        for p in (desk, obs):
            p.wait_for_function("video.srcObject && video.readyState>=2", timeout=10000)
        print("Restart OK")
        phone.locator("#stop").click()
        for p in (phone, desk, obs):
            p.evaluate("retry=false; ws.close()")
        ctx.close()
        browser.close()
finally:
    loop.call_soon_threadsafe(server.shutdown.set)
    thread.join(5)
    if not thread.is_alive():
        loop.close()
