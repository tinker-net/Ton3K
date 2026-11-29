"""Desktop entry point for the Base 0.51 application."""
import argparse
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import secrets
import subprocess
import sys
from threading import Condition, Thread
from types import SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT / "rpi"))
os.environ["PATH"] = str(ROOT / "bin") + os.pathsep + os.environ.get("PATH", "")
import server as base
from ipc import launch_engine, readable
from practice import ffmpeg

RELEASES = "https://github.com/tinker-net/Ton3K/releases"
base.ROOT = ROOT


def user_data():
    if sys.platform == "win32":
        parent = Path(os.environ["LOCALAPPDATA"])
    elif sys.platform == "darwin":
        parent = Path.home() / "Library/Application Support"
    else:
        parent = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return parent / "ton3k-standalone"


class DesktopController(base.Controller):
    def __init__(self, args):
        super().__init__(args)
        if not self.settingsfile.exists():
            self.settings.update(buffer=256, reference_dbu=None)

    def telemetry(self):
        report = super().telemetry()
        if sys.platform.startswith("linux"):
            return report
        import psutil
        sample = psutil.cpu_times()
        total = sum(sample)
        active = total - sample.idle
        previous = self.cpu_prev
        if previous is not None and total > previous[0]:
            report["cpu"] = round(100 * (active - previous[1]) / (total - previous[0]), 1)
        self.cpu_prev = (total, active)
        return report

    launch_audio = staticmethod(launch_engine)
    audio_pipe_readable = staticmethod(readable)

    def devices(self):
        if sys.platform.startswith("linux"):
            def names(command):
                output = subprocess.check_output([command, "-L"], text=True, timeout=4)
                return {line for line in output.splitlines() if line and not line[0].isspace()}
            return [{"id": d, "name": d} for d in sorted(names("arecord") & names("aplay")) if d != "null"]
        output = subprocess.check_output([str(self.exe), "--list-devices"], text=True,
                                         encoding="utf-8", errors="replace", timeout=4,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [dict(id=index, inputs=int(inputs), outputs=int(outputs), host=host, name=name)
                for index, inputs, outputs, host, name in
                (line.split("\t", 4) for line in output.splitlines() if line.count("\t") == 4)]

    def change_device(self, device):
        if self.proc and self.proc.poll() is None:
            raise ValueError("Turn audio off before changing devices.")
        if device != "default":
            devices = self.devices()
            if sys.platform.startswith("linux"):
                valid = any(item["id"] == device for item in devices)
            else:
                a, _, b = device.partition(":")
                valid = (a == "default" or any(item["id"] == a and item["inputs"] > 0 for item in devices)) and (b == "default" or any(
                    item["id"] == b and item["outputs"] > 0 for item in devices))
            if not valid:
                raise ValueError("Choose a connected audio device.")
        self.write_json(self.args.device_file, device)
        self.args.device = device


class DesktopHandler(base.Handler):
    def handle_get(self):
        if urlsplit(self.path).path == "/api/update/check":
            if self.authorized():
                self.send(200, dict(available=False, message="Install desktop updates from the Releases page.",
                                    releases=RELEASES))
            return
        super().handle_get()

    def handle_post(self):
        if urlsplit(self.path).path in ("/api/update/install", "/api/poweroff", "/api/reboot"):
            if self.authorized():
                self.send(403, dict(error="This action belongs to the operating system on desktop."))
            return
        super().handle_post()


@contextmanager
def desktop_session(data, app_dir, device=None):
    device_file = app_dir / "device.json"
    current = device or (json.loads(device_file.read_text()) if device_file.is_file() else "default")
    port_file = app_dir / "local-port.json"
    port = json.loads(port_file.read_text()) if port_file.is_file() else 0
    args = SimpleNamespace(data=str(data), device=current, device_file=device_file, disable_cloud=False)
    os.environ.pop("RPIT3K_ENABLE_POWEROFF", None)
    with base.ThreadingHTTPServer(("127.0.0.1", port), DesktopHandler) as server:
        server.controller = DesktopController(args)
        if not port:
            server.controller.write_json(port_file, server.server_port)
        server.maintenance_condition = Condition()
        server.maintenance = False
        server.requests_active = 0
        server.username = "ton3k"
        server.password = secrets.token_urlsafe(32)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            with server.controller.lock:
                server.controller.stop()
            thread.join()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=user_data())
    parser.add_argument("--device")
    parser.add_argument("--smoke-test", action="store_true")
    options = parser.parse_args()
    app_dir = options.data.expanduser().resolve()
    app_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=app_dir/"desktop.log", level=logging.INFO, encoding="utf-8")
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox
    from window import run
    application = QApplication([sys.argv[0]])
    application.setApplicationName("Ton3K Standalone")
    lock = QLockFile(str(app_dir/"instance.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if not options.smoke_test:
            QMessageBox.information(None, "Ton3K Standalone", "Ton3K is already using this data directory.")
        return 1
    try:
        if options.smoke_test:
            exe = ROOT/"build-rpi"/("rpit3k.exe" if os.name == "nt" else "rpit3k")
            subprocess.run([str(exe), "--bypass", "--verify"], check=True, timeout=15)
            subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "anullsrc",
                            "-t", "0.1", "-af", "rubberband=tempo=0.8:pitch=1.2", "-f", "null", "-"],
                           check=True, timeout=15)
        with desktop_session(app_dir/"data", app_dir, options.device) as session:
            return run(application, session, app_dir, options.smoke_test)
    except (OSError, subprocess.SubprocessError) as error:
        logging.exception("Desktop launch failed")
        if not options.smoke_test:
            QMessageBox.critical(None, "Ton3K Standalone", str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
