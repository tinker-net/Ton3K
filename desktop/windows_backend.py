"""Local engine service for the Windows desktop host."""
import argparse
import json
import logging
import os
from pathlib import Path
import sys

from app import desktop_session


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=args.data/"desktop.log", level=logging.INFO, encoding="utf-8")
    os.environ["TON3K_WINDOWS_HOST"] = "1"
    try:
        with desktop_session(args.data/"data", args.data) as session:
            print(json.dumps(dict(port=session.server_port, username=session.username,
                                  password=session.password)), flush=True)
            # Closing the host's pipe also shuts down the service after a host crash.
            sys.stdin.read()
    except Exception:
        logging.exception("Windows audio service failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
