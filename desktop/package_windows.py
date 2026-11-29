"""Build the Windows host, bundled audio service, and verified installer."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from package import ROOT, stage_application

WINDOWS = ROOT/"desktop/windows"


def build(stage, payload):
    subprocess.run(["dotnet", "publish", str(WINDOWS/"Ton3K.Windows.csproj"), "-c", "Release",
                    "--runtime", "win-x64", "--self-contained", "true", "-o", str(payload)], check=True)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
            "--name", "Ton3K.Engine", "--contents-directory", "Runtime", "--exclude-module", "PySide6",
            "--paths", str(ROOT/"rpi"), "--distpath", str(payload.parent/"service")]
    for name in ("rpi", "build-rpi", "bin", "licenses"):
        args.extend(("--add-data", f"{stage/name}:{name}"))
    subprocess.run([*args, str(ROOT/"desktop/windows_backend.py")], cwd=ROOT, check=True)
    shutil.move(payload.parent/"service/Ton3K.Engine", payload/"Engine")


def verify(installer, directory):
    installed = directory/"Installed Ton3K"
    data = directory/"Ton3K user files"
    data.mkdir()
    library = data/"Library"
    library.mkdir()
    (library/"Demo.nam").write_text("{}", encoding="utf-8")
    (data/"library.json").write_text(json.dumps(str(library)), encoding="utf-8")
    setup_log = directory/"setup.log"
    try:
        subprocess.run([str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                        f"/DIR={installed}", f"/LOG={setup_log}"], check=True, timeout=360)
        with socket.socket() as occupied:
            occupied.bind(("127.0.0.1", 0))
            occupied.listen()
            (data/"local-port.json").write_text(str(occupied.getsockname()[1]), encoding="utf-8")
            subprocess.run([str(installed/"Ton3K.exe"), "--smoke-test", str(data)],
                           cwd=directory, check=True, timeout=90)
    finally:
        for log in (data/"desktop.log", data/"windows-host.log", setup_log):
            if log.is_file():
                lines = log.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                print(f"{log.name}:\n" + "\n".join(lines[-55:]), flush=True)
        uninstaller = installed/"unins000.exe"
        if uninstaller.is_file():
            subprocess.run([str(uninstaller), "/VERYSILENT", "/NORESTART"], timeout=90, check=True)
        assert (library/"Demo.nam").is_file(), "Uninstall removed user files"


def main():
    output = ROOT/"packages"
    output.mkdir(exist_ok=True)
    iscc = Path(os.environ["ProgramFiles(x86)"])/"Inno Setup 6/ISCC.exe"
    runtime = Path(os.environ["TON3K_WEBVIEW2_RUNTIME"]).resolve(strict=True)
    with TemporaryDirectory(prefix="Ton3K Windows ") as temporary:
        directory = Path(temporary)
        stage, payload = directory/"stage", directory/"payload"
        stage.mkdir()
        stage_application(stage, version="0.51~standalone3")
        build(stage, payload)
        subprocess.run([str(iscc), f"/O{output}", f"/DAppSource={payload}",
                        f"/DWebViewRuntime={runtime}", str(WINDOWS/"Ton3K.iss")], check=True)
        verify(output/"Ton3K-Standalone-Windows-x64-Setup.exe", directory)


if __name__ == "__main__":
    main()
