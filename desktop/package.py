"""Freeze and test the desktop application against the staged runtime."""
import json
import os
from pathlib import Path
import platform
import plistlib
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
BASE_COMMIT = "5ed128028d06a40f62beb6eb1d7a79396685f9d6"
VERSION = "0.51~standalone2"
WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
ARCH = platform.machine().lower()
ENGINE = "rpit3k.exe" if WINDOWS else "rpit3k"


def command(*args, **kwargs):
    subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def stage_application(stage):
    for name in ("rpi", "build-rpi", "bin", "licenses"):
        (stage/name).mkdir()
    for name in ("server.py", "practice.py", "tonecloud.py", "data_backup.py", "release_update.py",
                 "calibration.py", "capture_info.py", "ir_info.py", "web.html", "ton3k.svg"):
        shutil.copy2(ROOT/"rpi"/name, stage/"rpi"/name)
    shutil.copytree(ROOT/"rpi/vendor/alphatab", stage/"rpi/vendor/alphatab")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    (stage/"rpi/build-info.json").write_text(json.dumps({
        "edition": f"Ton3K Standalone {platform.system()}",
        "version": VERSION, "commit": commit, "base_commit": BASE_COMMIT,
    }), encoding="utf-8")
    engine_dir = ROOT/"build-rpi"/"Release" if WINDOWS else ROOT/"build-rpi"
    shutil.copy2(engine_dir/ENGINE, stage/"build-rpi"/ENGINE)
    library = {"win32": "rpit3k-daisysp.dll", "darwin": "librpit3k-daisysp.dylib"}.get(
        sys.platform, "librpit3k-daisysp.so")
    shutil.copy2(engine_dir/library, stage/"build-rpi"/library)
    for name in ("LICENSE", "UI-TONE3000-LICENSE.txt"):
        shutil.copy2(ROOT/name, stage/"licenses"/name)
    shutil.copytree(ROOT/"rpi/vendor/daisysp", stage/"licenses/daisysp")
    for license_file in (ROOT/"NeuralAmpModelerCore").glob("LICENSE*"):
        shutil.copy2(license_file, stage/"licenses"/f"NAM-{license_file.name}")
    for license_file in (ROOT/"build-rpi/_deps/portaudio-src").glob("LICENSE*"):
        shutil.copy2(license_file, stage/"licenses"/f"PortAudio-{license_file.name}")
    if WINDOWS or MAC:
        tools = {}
        if WINDOWS:
            chocolatey = Path(os.environ.get("ChocolateyInstall", r"C:\ProgramData\chocolatey"))
            candidates = sorted((chocolatey/"lib/ffmpeg/tools").rglob("bin/ffmpeg.exe"))
            if len(candidates) != 1:
                raise RuntimeError("Expected one real FFmpeg distribution inside the Chocolatey package")
            ffmpeg_root = candidates[0].parent.parent
            tools = {name: ffmpeg_root/"bin"/(name+".exe") for name in ("ffmpeg", "ffprobe")}
            for license_file in ffmpeg_root.glob("LICENSE*"):
                shutil.copy2(license_file, stage/"licenses"/f"FFmpeg-{license_file.name}")
        else:
            tools = {tool: shutil.which(tool) for tool in ("ffmpeg", "ffprobe")}
        for tool, source in tools.items():
            if source is None or not Path(source).is_file():
                raise RuntimeError(f"{tool} must be available to package the app")
            name = tool+".exe" if WINDOWS else tool
            shutil.copy2(source, stage/"bin"/name)
            if MAC:
                command("dylibbundler", "-od", "-b", "-x", str(stage/"bin"/name),
                        "-d", str(stage/"bin/lib"), "-p", "@executable_path/lib/")
    ffmpeg = stage/"bin"/("ffmpeg.exe" if WINDOWS else "ffmpeg") if WINDOWS or MAC else "ffmpeg"
    command(str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "anullsrc",
            "-t", "0.1", "-af", "rubberband=tempo=0.8:pitch=1.2", "-f", "null", "-")
    command(str(stage/"build-rpi"/ENGINE), "--bypass", "--verify")


def freeze(stage):
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
            "--windowed", "--name", "Ton3K", "--paths", str(ROOT/"rpi"),
            "--runtime-hook", str(ROOT/"desktop/frozen_logging.py")]
    if MAC:
        args.extend(("--osx-bundle-identifier", "net.tinker.ton3k"))
    for name in ("rpi", "build-rpi", "bin", "licenses"):
        args.extend(("--add-data", f"{stage/name}:{name}"))
    command(*args, str(ROOT/"desktop/app.py"))


def smoke(executable):
    with tempfile.TemporaryDirectory(prefix="ton3k smoke ") as data, socket.socket() as occupied:
        runner = ["xvfb-run", "-a"] if not (MAC or WINDOWS) else []
        if WINDOWS:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            (Path(data)/"local-port.json").write_text(str(occupied.getsockname()[1]), encoding="utf-8")
        diagnostic = Path(data)/"startup.log"
        env={**os.environ, "TON3K_SMOKE_LOG": str(diagnostic)}
        if runner:
            env["QT_DEBUG_PLUGINS"]="1"
        try:
            subprocess.run([*runner, str(executable), "--smoke-test", "--data", data],
                           check=True, cwd=data, timeout=75, env=env)
        finally:
            for log in (diagnostic, Path(data)/"desktop.log"):
                if log.exists():
                    print(log.read_text(errors="replace"), flush=True)


def distribute(output):
    if WINDOWS:
        directory = ROOT/"dist/Ton3K"
        archive = shutil.make_archive(str(output/"Ton3K-Standalone-Windows-x64"), "zip", directory.parent, directory.name)
        with tempfile.TemporaryDirectory(prefix="Ton3K extracted ") as extracted:
            shutil.unpack_archive(archive, extracted)
            smoke(Path(extracted)/"Ton3K/Ton3K.exe")
    elif MAC:
        app = ROOT/"dist/Ton3K.app"
        plist = app/"Contents/Info.plist"
        info = plistlib.loads(plist.read_bytes())
        info["NSMicrophoneUsageDescription"] = "Ton3K uses your audio input to process your instrument."
        info["CFBundleShortVersionString"] = "0.51.0"
        plist.write_bytes(plistlib.dumps(info))
        command("codesign", "--force", "--deep", "--sign", "-", str(app))
        smoke(app/"Contents/MacOS/Ton3K")
        command("hdiutil", "create", "-volname", "Ton3K Standalone", "-srcfolder", str(app),
                "-format", "UDZO", str(output/f"Ton3K-Standalone-macOS-{ARCH}.dmg"))
    else:
        directory = ROOT/"dist/Ton3K"
        smoke(directory/"Ton3K")
        arch = {"x86_64": "amd64", "aarch64": "arm64"}[ARCH]
        with tempfile.TemporaryDirectory(prefix="ton3k-deb-") as data:
            root = Path(data)
            destination = root/"usr/lib/ton3k-standalone"
            destination.parent.mkdir(parents=True)
            shutil.copytree(directory, destination, symlinks=True)
            launcher = root/"usr/bin/ton3k-standalone"
            launcher.parent.mkdir(parents=True)
            launcher.symlink_to("../lib/ton3k-standalone/Ton3K")
            desktop_file = root/"usr/share/applications/ton3k-standalone.desktop"
            desktop_file.parent.mkdir(parents=True)
            desktop_file.write_text("[Desktop Entry]\nName=Ton3K Standalone\nExec=ton3k-standalone\n"
                                    "Type=Application\nIcon=audio-card\nCategories=AudioVideo;Audio;\n")
            (root/"DEBIAN").mkdir()
            (root/"DEBIAN/control").write_text(
                f"Package: ton3k-standalone\nVersion: {VERSION}\nArchitecture: {arch}\n"
                "Maintainer: Ton3K contributors\nDepends: libc6, libstdc++6, libasound2t64, "
                "alsa-utils, ffmpeg, libgl1, libegl1, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libminizip1t64, libxkbcommon-x11-0, "
                "libnss3, libdbus-1-3, libfontconfig1, libx11-xcb1, libxcursor1, libxcomposite1\n"
                "Section: sound\nPriority: optional\nDescription: Ton3K desktop guitar processor\n")
            command("dpkg-deb", "--root-owner-group", "--build", str(root),
                    str(output/f"ton3k-standalone_0.51.standalone2_{arch}.deb"))


if __name__ == "__main__":
    output = ROOT/"packages"
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ton3k-runtime-") as temporary:
        stage = Path(temporary)
        stage_application(stage)
        freeze(stage)
        distribute(output)
