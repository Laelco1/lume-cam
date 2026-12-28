"""Read local performance counters. Camera changes require --compare-4k."""

import argparse
import json
import statistics
import time
import urllib.request as http

BASE = "http://127.0.0.1:8841"


class NoRedirect(http.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = http.build_opener(http.ProxyHandler({}), NoRedirect())


def status(settings=None):
    request = http.Request(
        BASE + "/control?temporary=1",
        data=json.dumps(settings).encode() if settings else None,
        headers={"Origin": BASE, "Content-Type": "application/json"},
    )
    with client.open(request, timeout=3) as response:
        return json.load(response)


def measure(start, seconds, expected=None):
    t = time.monotonic()
    prev = start
    samples = []
    while time.monotonic() - t < seconds:
        time.sleep(0.1)
        end = status()
        if not end["live"] or end["sessions"] != start["sessions"]:
            raise RuntimeError("Transmissão interrompida.")
        if expected and (end["capture"] != expected or end["recording"]):
            raise RuntimeError("Captura alterada. Teste interrompido.")
        if end["drawn"] > prev["drawn"] and end["pc_ms"] is not None:
            samples.append(end["pc_ms"])
        prev = end
    elapsed = time.monotonic() - t
    delay = f"{statistics.median(samples):.1f} ms" if samples else "indisponível"
    print(
        end["mode"],
        end["capture"],
        f"{(end['frames'] - start['frames']) / elapsed:.1f} fps",
        f"| pausas {end['pauses'] - start['pauses']} | mediana no PC {delay}",
    )


def compare(initial, seconds):
    def ready():
        state = status()
        if (
            state["mode"] != "USB"
            or state["sessions"] != initial["sessions"]
            or state["recording"]
            or not state["preview_clients"]
        ):
            raise RuntimeError("Use USB com prévia ativa e gravação parada.")
        return state

    ready()
    try:
        for fmt, size in [("1080p30", [1080, 1920]), ("2160p30", [2160, 3840])]:
            ready()
            status(dict(action="apply", lens="back", format=fmt, portrait=True))
            for _ in range(50):
                time.sleep(0.2)
                current = ready()
                if current["live"] and current["capture"] == size:
                    measure(current, seconds, size)
                    break
            else:
                raise RuntimeError("Resolução indisponível ou prévia sobrecarregada.")
    finally:
        state = status()
        if (
            state["mode"] == "USB"
            and state["sessions"] == initial["sessions"]
            and not state["recording"]
        ):
            status(initial["settings"])
        else:
            print("Confira a configuração no painel antes de continuar.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare-4k", action="store_true")
    parser.add_argument(
        "--seconds", type=int, default=10, choices=range(1, 121), metavar="1-120"
    )
    args = parser.parse_args()
    try:
        initial = status()
        if not initial["live"]:
            raise RuntimeError("Inicie a câmera nativa.")
        (compare if args.compare_4k else measure)(initial, args.seconds)
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        raise SystemExit(f"Confira o painel do Lume Community. {exc}")
