#!/usr/bin/env python3
"""Pruebas de aceptación de Ton3K Base. Solo requiere Python 3."""
import argparse
import base64
import getpass
import io
import json
import os
import select
from pathlib import Path
import socket
import statistics
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
import wave


def client(port, credentials=None):
    opener = build_opener(ProxyHandler({}))
    headers = {"X-RPiT3K": "1"}
    if credentials:
        headers["Authorization"] = "Basic " + base64.b64encode(credentials.encode()).decode()

    def request(route, data=None, raw=False, extra=None):
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        req = Request(f"http://127.0.0.1:{port}{route}", data, {**headers, **(extra or {})})
        with opener.open(req, timeout=15) as response:
            body = response.read()
        return body if raw else json.loads(body)

    return request


def check(condition, error):
    if not condition:
        raise ValueError(error)


def hardware():
    for name in ("aplay", "arecord"):
        result = subprocess.run([name, "-l"], capture_output=True, text=True, timeout=6)
        check(result.returncode == 0 and "pisound" in result.stdout.lower(), f"{name} no detecta PiSound")


def status(api):
    state = api("/api/status")
    check(len(state["presets"]) == 4, "Se esperaban cuatro presets")
    version = api("/api/version")
    return f"{version.get('edition', '')} {version.get('version', '')} · Audio {'ON' if state['running'] else 'OFF'}"


def scores(api):
    for path in ("alphaTab.min.js", "font/Bravura.woff2", "soundfont/sonivox.sf2"):
        check(len(api("/score-assets/" + path, raw=True)) > 100, f"Falta {path}")


def monitor(api, seconds):
    print("Deja Audio ON y toca sin cambiar de preset ni de búfer durante la medición.", flush=True)
    samples = []
    start = time.monotonic()
    while True:
        state = api("/api/status")
        check(state["running"] and state["active"] is not None,
              "Enciende Audio en Ton3K y selecciona un preset antes de medir" if not samples
              else "Audio dejó de estar activo durante la medición")
        samples.append((state["active"], state["telemetry"]))
        if time.monotonic() - start >= seconds:
            break
        time.sleep(1)
    first, last = samples[0][1], samples[-1][1]
    delays = []
    for key in ("capture_delay_ms", "playback_delay_ms"):
        values = [t[key] for _, t in samples if t.get(key) is not None]
        delays.append(f"{statistics.median(values):.2f} ms ({len(values)}/{len(samples)})" if values else "sin datos")
    xrun = [t.get("xruns_total") for _, t in samples]
    summary = (f"{seconds} s · búfer {last['buffer']} × {last['periods']} · "
               f"ALSA entrada/salida {' / '.join(delays)} · xruns {first.get('xruns_total')} → {last.get('xruns_total')}")
    stable = len({(slot, t["buffer"], t["periods"]) for slot, t in samples}) == 1
    check(stable and xrun[0] is not None and len(set(xrun)) == 1 and "sin datos" not in delays, summary)
    return summary


def audio(api):
    initial = api("/api/status")
    check(not initial["running"] and initial["active"] is None, "La sesión arrancó con audio activo")
    state = api("/api/audio-toggle?compact=1", b"")
    check(state["running"] and state["active"] == "1", "No arrancó ALSA null")
    check(api("/api/next?compact=1", b"")["active"] == "2", "No se activó el segundo preset")
    state = api("/api/tuner", b"")
    check(state["running"] and state["active"] is None, "No entró en el afinador")
    check(api("/api/tuner", b"")["active"] == "2", "No volvió al preset")
    check(api("/api/metronome", {"enabled": True, "bpm": 110})["metronome"]["enabled"],
          "No se activó el metrónomo")


def practice(api):
    data = io.BytesIO()
    with wave.open(data, "wb") as writer:
        writer.setparams((1, 2, 48000, 0, "NONE", ""))
        writer.writeframes(bytes(48000 * 2 * 3))
    name = "prueba-pisound.wav"
    api("/api/practice/import?name=" + name, data.getvalue())
    result = api("/api/practice/waveform?name=" + name)
    check(len(result["peaks"]) == 1200, "Forma de onda incompleta")
    api("/api/practice/transport", dict(action="play", name=name, anchor=0,
                                       speed=.9, pitch=1, volume=.1, end=3))
    api("/api/practice/transport", {"action": "stop"})


def maintenance(api, *args, **kwargs):
    # The previous request may still be unwinding after its response arrived.
    for attempt in range(12):
        try:
            return api(*args, **kwargs)
        except HTTPError as error:
            if error.code != 409 or attempt == 11:
                raise
            time.sleep(.1)


def backup(api):
    api("/api/stop", b"")
    archive = maintenance(api, "/api/backup/export", b"", raw=True)
    result = maintenance(api, "/api/backup/restore", archive, extra={"X-TON3K-Restore": "replace"})
    check(result["restored"] > 0 and "prueba-pisound.wav" in api("/api/practice")["files"],
          "La pista WAV no se recuperó")


def isolate(root, test):
    engine = root / "build-rpi/rpit3k"
    server = root / "rpi/server.py"
    check(engine.is_file() and server.is_file(), f"No encuentro el motor o el servidor en {root}")
    with tempfile.TemporaryDirectory(prefix="ton3k-prueba-") as directory:
        tmp = Path(directory)
        with socket.socket() as reserve:
            reserve.bind(("127.0.0.1", 0))
            port = reserve.getsockname()[1]
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "RPIT3K_ENABLE_POWEROFF": "0"}
        env["LD_LIBRARY_PATH"] = str(engine.parent) + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
        proc = subprocess.Popen(
            ["python3", str(server), "--bind", "127.0.0.1", "--port", str(port), "--device",
             "null", "--data", str(tmp / "data"), "--no-auth", "--disable-cloud"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
        )
        try:
            ready, _, _ = select.select([proc.stdout], [], [], 8)
            check(ready and f"http://127.0.0.1:{port}".encode() in proc.stdout.readline(),
                  "La sesión aislada no confirmó el arranque")
            api = client(port)
            test("Motor aislado, cambio de preset, afinador y metrónomo", lambda: audio(api))
            test("Practice aislado con WAV, forma de onda y transporte Device", lambda: practice(api))
            test("Exportar y restaurar una copia de prueba", lambda: backup(api))
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def find_root():
    candidates = []
    for service in ("rpit3k.service", "rpi-ton3k-pisound.service"):
        try:
            result = subprocess.run(
                ["systemctl", "show", service, "--property=ActiveState,WorkingDirectory"],
                capture_output=True, text=True, timeout=3,
            )
        except (OSError, subprocess.SubprocessError):
            break
        values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        working = values.get("WorkingDirectory")
        if result.returncode == 0 and values.get("ActiveState") == "active" and working:
            candidates.append(Path(working))
    packaged = Path("/usr/lib/rpi-ton3k")
    candidates.extend((Path.cwd(), Path(__file__).resolve().parent.parent, packaged))
    for root in candidates:
        if (root / "rpi/server.py").is_file() and (root / "build-rpi/rpit3k").is_file():
            return root
    raise ValueError("No encuentro la instalación. Indica la carpeta del repositorio con --root /ruta/a/Ton3K")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="Raíz de Base, si no se ejecuta desde el repositorio")
    parser.add_argument("--port", type=int, default=80, help="Puerto del servicio instalado")
    parser.add_argument("--usuario", help="Usuario, si el servicio requiere autenticación")
    parser.add_argument("--escucha", type=int, default=0, metavar="SEGUNDOS", help="Mide ALSA mientras tocas")
    parser.add_argument("--informe", type=Path, default=Path("informe-ton3k-pisound.txt"))
    args = parser.parse_args()
    if not 0 <= args.escucha <= 1800 or not 1 <= args.port <= 65535:
        parser.error("Duración o puerto fuera de rango")
    api = client(args.port, f"{args.usuario}:{getpass.getpass()}" if args.usuario else None)
    lines = []

    def record(mark, name, detail=""):
        line = f"{mark} | {name}" + (f" | {detail}" if detail else "")
        lines.append(line)
        print(line, flush=True)

    def test(name, action):
        try:
            detail = action()
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            record("FALLO", name, str(error))
        else:
            record("OK", name, detail or "")

    test("Captura y reproducción PiSound en ALSA", hardware)
    test("Servicio instalado y cuatro presets", lambda: status(api))
    test("Recursos del lector de partituras", lambda: scores(api))
    if args.escucha:
        test("Telemetría con PiSound real", lambda: monitor(api, args.escucha))
    else:
        record("PENDIENTE", "Telemetría con PiSound real", "Ejecuta con --escucha 300 mientras tocas")
    try:
        isolate((args.root or find_root()).resolve(), test)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        record("FALLO", "Sesión aislada", str(error))
    record("MANUAL", "Validación física", "Oír cortes, probar gestos y LED, hotspot, apagado y GP8 propio")
    record("PENDIENTE", "Criterios 0.60", "Regresión de dos navegadores y autenticación por LAN")
    args.informe.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Informe: {args.informe}")
    return int(any(line.startswith("FALLO") for line in lines))


if __name__ == "__main__":
    raise SystemExit(main())
