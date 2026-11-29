"""Save a button from the emulator screen as a template image.

Usage:  python -m tgbot.capture <name> [--folder popups]
Draw a box around the button with the mouse, then press ENTER (or C to cancel).
The image is saved to data/templates/<folder>/<name>.png; a rule can then
use it as "template": "<name>".
"""
import argparse
import os

import cv2

from . import paths
from .device import Device


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m tgbot.capture")
    parser.add_argument("name", help="template name, e.g. ok_popup3")
    parser.add_argument("--folder", default="",
                        help="subfolder of data/templates: battle, popups, story, territory, ...")
    parser.add_argument("--device", default="127.0.0.1:5555")
    args = parser.parse_args(argv)

    img = Device(args.device).screenshot()
    h, w = img.shape[:2]
    scale = min(1.0, 900 / h)  # shrink the preview so it fits on screen
    preview = cv2.resize(img, (int(w * scale), int(h * scale)))

    x, y, bw, bh = cv2.selectROI(f"Select '{args.name}' then press ENTER", preview, showCrosshair=False)
    cv2.destroyAllWindows()
    if bw == 0 or bh == 0:
        raise SystemExit("Nothing selected.")

    x, y, bw, bh = (int(v / scale) for v in (x, y, bw, bh))
    folder = os.path.join(paths.TEMPLATES, args.folder)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{args.name}.png")
    cv2.imwrite(path, img[y:y + bh, x:x + bw])
    print(f"Saved {os.path.relpath(path, paths.ROOT)} ({bw}x{bh})")


if __name__ == "__main__":
    main()
