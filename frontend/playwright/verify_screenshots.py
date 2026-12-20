#!/usr/bin/env python3
"""Verify App Store screenshots: exist, exact Apple dimensions, non-placeholder content."""
import sys
from pathlib import Path
from PIL import Image

SCREENSHOTS_DIR = Path(__file__).parent / "tests" / "visual" / "screenshots"

REQUIRED_DIMENSIONS = {
    "iphone-6-9-pro-max": (1320, 2868),
    "iphone-6-7-plus": (1290, 2796),
    "iphone-6-5-pro-max": (1242, 2688),
    "iphone-5-5-plus": (1242, 2208),
    "ipad-12-9": (2048, 2732),
}
SCREENS = ["login", "signup"]
MIN_COLORS = 100


def verify():
    errors = []
    for device, (req_w, req_h) in REQUIRED_DIMENSIONS.items():
        for screen in SCREENS:
            path = SCREENSHOTS_DIR / device / f"{screen}.png"
            if not path.exists():
                errors.append(f"missing: {device}/{screen}.png")
                continue
            im = Image.open(path).convert("RGB")
            if im.size != (req_w, req_h):
                errors.append(f"{device}/{screen}.png: {im.size} != {(req_w, req_h)}")
            colors = im.getcolors(maxcolors=MIN_COLORS)
            if colors is not None:
                errors.append(
                    f"{device}/{screen}.png: only {len(colors)} unique colors (placeholder?)"
                )
    total = len(REQUIRED_DIMENSIONS) * len(SCREENS)
    if errors:
        print(f"FAIL ({len(errors)} errors, {total} expected)")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"OK: {total}/{total} screenshots have required dimensions and real UI content")
    return 0


if __name__ == "__main__":
    sys.exit(verify())
