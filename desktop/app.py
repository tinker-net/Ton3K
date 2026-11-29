"""Desktop entry point for the Base 0.51 application."""
import argparse
import errno
from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from threading import Condition, Thread
from types import SimpleNamespace
from urllib.parse import urlsplit

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT / "rpi"))
os.environ["PATH"] = str(ROOT / "bin") + os.pathsep + os.environ.get("PATH", "")
import server as base
from ipc import launch_engine, readable
from practice import ffmpeg

TRACK_EXTENSIONS = (".wav", ".mp3", ".flac", ".m4a", ".ogg")
SCORE_EXTENSIONS = (".gp", ".gp3", ".gp4", ".gp5", ".gpx", ".gp8")
RELEASES = "https://github.com/tinker-net/Ton3K/releases"
base.ROOT = ROOT


def user_data():
    if sys.platform == "win32":
        parent = Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")
    elif sys.platform == "darwin":
        parent = Path.home() / "Library/Application Support"
    else:
        parent = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return parent / "ton3k-standalone"


class DesktopController(base.Controller):
    def __init__(self, args):
        super().__init__(args)
        self.media_snapshot = None
        if not self.settingsfile.exists():
            self.settings.update(buffer=256, reference_dbu=None)

    def select_library(self, folder):
        folder = Path(folder).resolve(strict=True)
        if not folder.is_dir():
            raise ValueError("Choose an existing folder.")
        if self.proc and self.proc.poll() is None:
            raise ValueError("Turn audio off before changing the library folder.")
        self.write_json(self.args.library_file, str(folder))
        self.args.library_root = folder
        self.library = folder
        self.media_snapshot = None

    def folder(self, name):
        if not isinstance(name, str) or len(name) > 4096:
            raise ValueError("Invalid library path")
        if not name:
            return self.library
        path = self.library
        for part in name.split("/"):
            if not part or part.startswith(".") or any(c in "\\:" or not c.isprintable() for c in part):
                raise ValueError("Invalid library path")
            path = path / part
            if path.is_symlink():
                raise ValueError("Library links are not followed")
        if not path.resolve().is_relative_to(self.library):
            raise ValueError("Outside the library folder")
        return path

    def file(self, name, extensions):
        path = self.folder(name)
        if path.suffix.lower() not in extensions:
            raise ValueError("Unsupported file format")
        return path

    def media_index(self):
        now = time.monotonic()
        if self.media_snapshot and now - self.media_snapshot[0] < 3:
            return self.media_snapshot[1:]
        folders, files = [], []
        for root, dirs, names in os.walk(self.library, followlinks=False):
            allowed = []
            for name in dirs:
                relative = (Path(root)/name).relative_to(self.library).as_posix()
                try:
                    self.folder(relative)
                except (OSError, ValueError):
                    continue
                allowed.append(name)
                folders.append(relative)
            dirs[:] = allowed
            for name in names:
                path = Path(root)/name
                if name.startswith(".") or path.is_symlink() or path.suffix.lower() not in (".nam", *TRACK_EXTENSIONS, *SCORE_EXTENSIONS):
                    continue
                relative = path.relative_to(self.library).as_posix()
                try:
                    if self.file(relative, (path.suffix.lower(),)).is_file():
                        files.append(relative)
                except (OSError, ValueError):
                    continue
        self.media_snapshot = (now, sorted(folders,key=str.casefold), sorted(files,key=str.casefold))
        return self.media_snapshot[1:]

    def library_folders(self):
        return self.media_index()[0]

    def media_files(self, extensions):
        return [name for name in self.media_index()[1] if Path(name).suffix.lower() in extensions]

    def library_files(self):
        return self.media_files((".nam", ".wav"))

    def status(self):
        return dict(super().status(), catalog=self.media_index()[1], library_root=str(self.library))

    def set_favorite(self, path, enabled):
        extensions = (".nam", *TRACK_EXTENSIONS, *SCORE_EXTENSIONS)
        if type(enabled) is not bool or not self.file(path, extensions).is_file():
            raise ValueError("Invalid favorite")
        updated = self.favorites | {path} if enabled else self.favorites - {path}
        self.write_json(self.favoritesfile, sorted(updated))
        self.favorites = updated

    def validate(self, preset):
        preset = super().validate(preset)
        preset["hiz"] = 0
        return preset

    def command(self, preset):
        return super().command(self.validate(preset))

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
    def score_path(self, name):
        return self.server.controller.file(name, SCORE_EXTENSIONS)

    def practice_path(self, name):
        return self.server.controller.file(name, TRACK_EXTENSIONS)

    def handle_get(self):
        path = urlsplit(self.path).path
        if path == "/desktop/api/devices" and os.environ.get("TON3K_WINDOWS_HOST") == "1":
            if self.authorized():
                controller = self.server.controller
                try:
                    with controller.lock:
                        devices = controller.devices()
                        self.send(200, dict(current=controller.args.device, devices=devices))
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    self.send(400, dict(error=str(error)))
            return
        if path in ("/api/practice", "/api/scores", "/favicon.ico"):
            if not self.authorized():
                return
            if path == "/favicon.ico":
                self.send(200, (ROOT/"rpi/ton3k.svg").read_bytes(), "image/svg+xml")
            else:
                extensions = TRACK_EXTENSIONS if path == "/api/practice" else SCORE_EXTENSIONS
                self.send(200, dict(files=self.server.controller.media_files(extensions)))
            return
        if path == "/api/update/check":
            if self.authorized():
                self.send(200, dict(available=False, message="Install desktop updates from the Releases page.",
                                    releases=RELEASES))
            return
        super().handle_get()

    def handle_post(self):
        path = urlsplit(self.path).path
        if path in ("/desktop/api/library", "/desktop/api/devices") and os.environ.get("TON3K_WINDOWS_HOST") == "1":
            if not self.authorized():
                return
            if self.headers.get("X-RPiT3K") != "1":
                self.send(403, dict(error="Missing request header"))
                return
            controller = self.server.controller
            try:
                value = json.loads(self.body(65536))
                with controller.lock:
                    if path == "/desktop/api/library":
                        controller.select_library(value["folder"])
                    else:
                        controller.change_device(value["device"])
                self.send(200, dict(ok=True))
            except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                self.send(400, dict(error=str(error)))
            return
        if path in ("/api/update/install", "/api/poweroff", "/api/reboot",
                                          "/api/upload", "/api/practice/import", "/api/scores/import",
                                          "/api/move", "/api/rename", "/api/delete", "/api/folder"):
            if self.authorized():
                self.send(403, dict(error="This action belongs to the operating system on desktop."))
            return
        super().handle_post()


class DesktopServer(base.ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def open_desktop_server(port_file):
    try:
        port = json.loads(port_file.read_text(encoding="utf-8"))
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("Expected a TCP port")
    except FileNotFoundError:
        port = 0
    except ValueError as error:
        logging.warning("Ignoring invalid local port preference: %s", error)
        port = 0

    try:
        return DesktopServer(("127.0.0.1", port), DesktopHandler), port
    except OSError as error:
        recoverable = error.errno in (errno.EADDRINUSE, errno.EACCES) or getattr(error, "winerror", None) in (10013, 10048)
        if not port or not recoverable:
            raise
        logging.warning("Saved local port %d is unavailable. Choosing another port.", port)
        return DesktopServer(("127.0.0.1", 0), DesktopHandler), port


@contextmanager
def desktop_session(data, app_dir, device=None):
    device_file = app_dir / "device.json"
    current = device or (json.loads(device_file.read_text()) if device_file.is_file() else "default")
    port_file = app_dir / "local-port.json"
    library_file = app_dir / "library.json"
    if library_file.is_file():
        library_root = Path(json.loads(library_file.read_text())).resolve()
    elif (data/"library").is_dir():
        library_root = (data/"library").resolve()
    else:
        library_root = (Path.home()/"Music").resolve()
        if not library_root.is_dir():
            library_root = (data/"library").resolve()
    args = SimpleNamespace(data=str(data), device=current, device_file=device_file, disable_cloud=False,
                           library_root=library_root, library_file=library_file)
    os.environ.pop("RPIT3K_ENABLE_POWEROFF", None)
    server, saved_port = open_desktop_server(port_file)
    with server:
        server.controller = DesktopController(args)
        if saved_port != server.server_port:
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
    if sys.platform == "win32":
        # Keep WebEngine independent of the installed GPU driver.
        flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " --disable-gpu").strip()
    application = None
    try:
        from PySide6.QtCore import QLockFile
        from PySide6.QtNetwork import QNetworkProxy
        from PySide6.QtWidgets import QApplication, QMessageBox
        from window import run

        application = QApplication([sys.argv[0]])
        application.setApplicationName("Ton3K Standalone")
        QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        lock = QLockFile(str(app_dir/"instance.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            if not options.smoke_test:
                QMessageBox.information(None, "Ton3K Standalone", "Ton3K is already using this data directory.")
            return 1
        if options.smoke_test:
            exe = ROOT/"build-rpi"/("rpit3k.exe" if os.name == "nt" else "rpit3k")
            subprocess.run([str(exe), "--bypass", "--verify"], check=True, timeout=15)
            subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "anullsrc",
                            "-t", "0.1", "-af", "rubberband=tempo=0.8:pitch=1.2", "-f", "null", "-"],
                           check=True, timeout=15)
        with desktop_session(app_dir/"data", app_dir, options.device) as session:
            return run(application, session, app_dir, ROOT, options.smoke_test)
    except Exception as error:
        logging.exception("Desktop launch failed")
        if not options.smoke_test:
            message = f"{error}\n\nStartup log: {app_dir / 'desktop.log'}"
            if application is not None:
                QMessageBox.critical(None, "Ton3K could not start", message)
            elif sys.platform == "win32":
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, message, "Ton3K could not start", 0x10)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
