"""Exercise the desktop controller, persistence and package-facing API."""
import base64
import io
import json
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import wave

from app import DesktopController, desktop_session


def request(session, route, data=None, authenticated=True, **headers):
    if authenticated:
        password = f"{session.username}:{session.password}".encode()
        headers.update(Authorization="Basic "+base64.b64encode(password).decode())
    if data is not None:
        headers["X-RPiT3K"] = "1"
    try:
        with urlopen(Request(f"http://127.0.0.1:{session.server_port}"+route,
                             data=data, headers=headers), timeout=15) as response:
            return response.read()
    except HTTPError as error:
        error.add_note(error.read().decode(errors="replace"))
        raise


def run(parent):
    with desktop_session(parent/"data", parent) as session:
        baseline = session.password
        port = session.server_port
        try:
            request(session, "/api/status", authenticated=False)
        except HTTPError as error:
            assert error.code == 401
        else:
            raise AssertionError("Unexpected unauthenticated access")
        status = json.loads(request(session, "/api/status"))
        assert status["running"] is False
        track = io.BytesIO()
        with wave.open(track, "wb") as writer:
            writer.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            writer.writeframes(bytes(4800*2))
        body = track.getvalue()
        library = parent/"Existing Music"
        media = library/"Practice files"
        media.mkdir(parents=True)
        track_path = media/"Smoke #1.wav"
        track_path.write_bytes(body)
        score_path = media/"Song.gp"
        score_path.write_bytes(b"score fixture")
        for name, level in (("pedal.nam", -17), ("amplifier.nam", -6)):
            (library/name).write_text(json.dumps(dict(metadata=dict(input_level_dbu=level))))
        session.controller.select_library(library)
        catalog = json.loads(request(session, "/api/status"))
        assert set(catalog["catalog"]) == {"pedal.nam", "amplifier.nam", "Practice files/Smoke #1.wav", "Practice files/Song.gp"}
        assert Path(catalog["library_root"]) == library.resolve()
        favorite = json.dumps(dict(path="Practice files/Song.gp", enabled=True)).encode()
        assert json.loads(request(session, "/api/favorite", favorite))["favorites"] == ["Practice files/Song.gp"]
        assert b"<svg" in request(session, "/favicon.ico")
        assert json.loads(request(session, "/api/scores"))["files"] == ["Practice files/Song.gp"]
        name = track_path.relative_to(library).as_posix()
        waveform = json.loads(request(session, "/api/practice/waveform?"+urlencode(dict(name=name))))
        assert len(waveform["peaks"]) == 1200
        slot = status["settings"]["last"]
        enabled = status["presets"][slot]["nam1_enabled"]
        pedal = json.loads(request(session, "/api/pedal-state", json.dumps(dict(slot=slot, enabled=not enabled)).encode()))
        assert pedal["presets"][slot]["nam1_enabled"] is not enabled
        preset = dict(pedal["presets"][slot], model="pedal.nam", second="amplifier.nam", hiz=1)
        edited = json.loads(request(session, "/api/edit", json.dumps(dict(slot=slot, preset=preset)).encode()))
        assert edited["presets"][slot]["hiz"] == 0
        result = json.loads(request(session, "/api/calibrate", json.dumps(dict(slot=slot, model="pedal.nam")).encode()))
        assert result["model_dbu"] == -6
        backup = request(session, "/api/backup/export", b"")
        request(session, "/api/pedal-state", json.dumps(dict(slot=slot, enabled=enabled)).encode())
        request(session, "/api/backup/restore", backup, **{"X-TON3K-Restore": "replace"})
        assert track_path.read_bytes() == body
        assert isinstance(session.controller, DesktopController)
        restored = json.loads(request(session, "/api/status"))
        assert restored["running"] is False
        assert restored["presets"][slot]["nam1_enabled"] is not enabled
    with desktop_session(parent/"data", parent) as session:
        assert session.server_port == port
        assert session.password != baseline
        assert json.loads(request(session, "/api/practice"))["files"] == [name]
        assert json.loads(request(session, "/api/status"))["favorites"] == ["Practice files/Song.gp"]

    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        busy_port = occupied.getsockname()[1]
        (parent/"local-port.json").write_text(str(busy_port), encoding="utf-8")
        with desktop_session(parent/"data", parent) as session:
            assert session.server_port != busy_port
            assert json.loads((parent/"local-port.json").read_text()) == session.server_port
            assert json.loads(request(session, "/api/status"))["running"] is False



if __name__ == "__main__":
    with TemporaryDirectory(prefix="ton3k-desktop-api-") as temp:
        run(Path(temp))
