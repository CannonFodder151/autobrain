#!/usr/bin/env python3
"""
Verify App Store screenshots meet Apple requirements.
Checks:
1. All 10 screenshots exist (5 devices × 2 screens)
2. Dimensions match Apple App Store requirements
3. Screenshots are not solid colors (have actual app UI content)
"""

import os
import sys
from pathlib import Path
from PIL import Image

# Find screenshots directory relative to this script
SCRIPT_DIR = Path(__file__).parent
SCREENSHOTS_DIR = SCRIPT_DIR / "frontend" / "playwright" / "tests" / "visual" / "screenshots"

# Required Apple App Store dimensions (portrait)
REQUIRED_DIMENSIONS = {
    "iphone-6-9-pro-max": (1320, 2868),
    "iphone-6-5-pro-max": (1242, 2688),
    "iphone-6-7-plus": (1290, 2796),
    "iphone-5-5-plus": (1242, 2208),
    "ipad-12-9": (2048, 2732),
}

SCREENS = ["login", "server-setup"]

def check_real_content(image_path):
    """Reject placeholders: must contain dark UI text and brand-color pixels."""
    try:
        img = Image.open(image_path).convert("RGB")
        small = img.resize((min(400, img.width), int(min(400, img.width) * img.height / img.width)))
        px = list(small.getdata())
        dark = sum(1 for r, g, b in px if r < 90 and g < 90 and b < 90)
        blue = sum(1 for r, g, b in px if b > 140 and b - r > 60 and b - g > 60)
        teal = sum(1 for r, g, b in px if g > 120 and g - r > 40 and b - r > 40)
        return dark > 20 and (blue + teal) > 20, len(px), dark, blue + teal
    except Exception:
        return False, 0, 0, 0


def check_solid_color(image_path, threshold=10):
    """Check if image is essentially a solid color."""
    try:
        img = Image.open(image_path)
        pixels = list(img.getdata())
        unique_colors = set(pixels)
        return len(unique_colors) <= threshold, len(unique_colors), unique_colors
    except Exception as e:
        return True, 0, set()  # Treat errors as solid

def verify_screenshots():
    errors = []
    warnings = []
    
    # Check each device directory
    for device, (req_w, req_h) in REQUIRED_DIMENSIONS.items():
        device_dir = SCREENSHOTS_DIR / device
        if not device_dir.exists():
            errors.append(f"Missing device directory: {device}")
            continue
            
        for screen in SCREENS:
            screenshot_path = device_dir / f"{screen}.png"
            if not screenshot_path.exists():
                errors.append(f"Missing screenshot: {device}/{screen}.png")
                continue
                
            # Check dimensions
            try:
                img = Image.open(screenshot_path)
                w, h = img.size
                if (w, h) != (req_w, req_h):
                    errors.append(
                        f"{device}/{screen}.png: dimensions {w}x{h} != required {req_w}x{req_h}"
                    )
            except Exception as e:
                errors.append(f"{device}/{screen}.png: failed to read - {e}")
                continue
                
            # Check for real UI content (not a placeholder image)
            real, npx, dark, brand = check_real_content(screenshot_path)
            if not real:
                errors.append(
                    f"{device}/{screen}.png: no real UI content detected "
                    f"(dark_px={dark}, brand_px={brand})"
                )

            # Check for solid color
            is_solid, num_colors, colors = check_solid_color(screenshot_path)
            if is_solid:
                errors.append(
                    f"{device}/{screen}.png: appears to be solid color (only {num_colors} unique colors)"
                )
            elif num_colors < 100:
                warnings.append(
                    f"{device}/{screen}.png: low color variety ({num_colors} unique colors) - may be placeholder"
                )
    
    # Check for extra device directories (like iphone-6-7-plus)
    if SCREENSHOTS_DIR.exists():
        for device_dir in SCREENSHOTS_DIR.iterdir():
            if device_dir.is_dir() and device_dir.name not in REQUIRED_DIMENSIONS:
                warnings.append(f"Extra device directory (not in Apple requirements): {device_dir.name}")
    else:
        errors.append(f"Screenshots directory not found: {SCREENSHOTS_DIR}")
    
    # Summary
    total_expected = len(REQUIRED_DIMENSIONS) * len(SCREENS)
    print(f"Expected screenshots: {total_expected}")
    print(f"Errors: {len(errors)}")
    print(f"Warnings: {len(warnings)}")
    
    if errors:
        print("\nERRORS:")
        for e in errors:
            print(f"  ❌ {e}")
    
    if warnings:
        print("\nWARNINGS:")
        for w in warnings:
            print(f"  ⚠️  {w}")
    
    if not errors and not warnings:
        print("\n✅ All screenshots verified successfully!")
        return 0
    elif not errors:
        print("\n⚠️  Screenshots pass but with warnings")
        return 0
    else:
        print("\n❌ Verification failed")
        return 1

if __name__ == "__main__":
    sys.exit(verify_screenshots())