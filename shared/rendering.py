"""Isaac launch and capture parameters. Safe to import before SimulationApp."""
import json
from pathlib import Path

STANDARD = json.loads(Path(__file__).with_name("standard.json").read_text())
CAPTURE = STANDARD["capture"]


def app_settings(headless=True, width=None, height=None):
    return {
        **STANDARD["renderer"],
        "headless": headless,
        "hide_ui": headless,
        "width": width or CAPTURE["width"],
        "height": height or CAPTURE["height"],
        "extra_args": ["--/app/asyncRendering=false"],
    }
