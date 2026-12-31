"""Addresses and passwords of the services. Imports nothing heavy: the control centre uses it too."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def settings():
    """Environment variables, completed by the .env file."""
    values, file = {}, ROOT / ".env"
    if file.exists():
        for line in file.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            if separator and not name.lstrip().startswith("#"):
                values[name.strip()] = value.strip()
    return {**values, **os.environ}
