"""Exercise the desktop controller, persistence and package-facing API."""
import base64
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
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
        request(session, "/api/practice/import?name=Smoke.wav", body)
        waveform = json.loads(request(session, "/api/practice/waveform?name=Smoke.wav"))
        assert len(waveform["peaks"]) == 1200
        backup = request(session, "/api/backup/export", b"")
        (parent/"data/practice-tracks/Smoke.wav").unlink()
        request(session, "/api/backup/restore", backup, **{"X-TON3K-Restore": "replace"})
        assert (parent/"data/practice-tracks/Smoke.wav").read_bytes() == body
        assert isinstance(session.controller, DesktopController)
        assert json.loads(request(session, "/api/status"))["running"] is False
    with desktop_session(parent/"data", parent) as session:
        assert session.server_port == port
        assert session.password != baseline
        assert json.loads(request(session, "/api/practice"))["files"] == ["Smoke.wav"]


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ton3k-desktop-api-") as temp:
        run(Path(temp))
