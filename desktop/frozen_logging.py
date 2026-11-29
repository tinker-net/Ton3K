"""Capture windowed-bootloader diagnostics during the packaged smoke test."""
import os
import sys

diagnostic_path = os.environ.get("TON3K_SMOKE_LOG")
if diagnostic_path:
    diagnostic_stream = open(diagnostic_path, "a", buffering=1, encoding="utf-8")
    sys.stdout = diagnostic_stream
    sys.stderr = diagnostic_stream
