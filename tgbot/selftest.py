"""Offline checks of a built exe:  TokyoGhoulBot.exe --self-test <report.json>

Used by the updater (a downloaded update must pass before it replaces the
running exe) and by CI after each build. Nothing here touches BlueStacks, the
game or your files. The windowed exe has no console, so the outcome goes to
the report file: {"ok": true, "version": "1.2.3", "updates": true, ...}.
"""
import json
import os
import sys
import traceback

from . import __version__


def checks():
    """Raise if the exe would not work; return a few counts for the report."""
    import cv2  # noqa: F401  (the packed libraries load)
    import numpy  # noqa: F401
    import win32api  # noqa: F401

    from . import bot, paths, updater, wards
    from .vision import load_numbered, load_templates

    templates = load_templates()
    if not templates or any(image is None for image in templates.values()):
        raise RuntimeError("button images are missing or unreadable")
    modes = bot.modes()
    for mode in modes:
        cfg = bot.load_rules(paths.RULES, mode)
        if not cfg["rules"]:
            raise RuntimeError(f"no rules for mode {mode}")
    info = wards.load_info()
    labels, headers = load_numbered(paths.WARD_LABELS), load_numbered(paths.WARD_HEADERS)
    if not info or not labels or not headers:
        raise RuntimeError("ward pictures or names are missing")
    if set(wards.digits()) != set("#0123456789"):
        raise RuntimeError("the digits the ward numbers are read with are missing")
    if not os.path.exists(paths.ICON):
        raise RuntimeError("the icon is missing")
    from . import release_notes
    if not release_notes.for_version(__version__):
        raise RuntimeError(f"CHANGELOG.md with notes for {__version__} is missing")
    updater.verify_signature  # noqa: B018  (the update code imports)
    from cryptography.hazmat.primitives import serialization
    serialization.load_pem_public_key(updater.PUBLIC_KEY)
    return {"templates": len(templates), "modes": modes, "wards": len(info)}


def main(report):
    outcome = {"ok": False, "version": __version__, "updates": True}
    try:
        outcome.update(checks())
        outcome["ok"] = True
    except Exception:
        outcome["error"] = traceback.format_exc(limit=3)
    with open(report, "w", encoding="utf-8") as f:
        json.dump(outcome, f, indent=2)
    sys.exit(0 if outcome["ok"] else 1)
