#!/usr/bin/env python3
"""Capture the public psychology news homepage and compose its profile card.

Install Pillow with `python3 -m pip install Pillow`. Supply a Chrome executable
with --chrome, or pass an existing public homepage screenshot with --source.
"""

import argparse
from pathlib import Path
from shutil import copyfile, which
from subprocess import run
import sys
from tempfile import TemporaryDirectory

from PIL import Image


PUBLIC_URL = "https://hot.zhiyuxing.life/"
ROOT = Path(__file__).resolve().parents[1]
TITLE = "AI 心理学热点站"


def capture_homepage(chrome, destination, profile):
    result = run([
        chrome,
        "--headless=new",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-sync",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        "--window-size=640,448",
        "--timeout=18000",
        "--dump-dom",
        f"--screenshot={destination}",
        PUBLIC_URL,
    ], capture_output=True, text=True, encoding="utf-8", timeout=50, check=True)
    if (
        "<title>AI × 心理学｜" not in result.stdout
        or f'href="{PUBLIC_URL}"' not in result.stdout
        or "AI × 心理学热点" not in result.stdout
        or not destination.is_file()
    ):
        raise SystemExit("Chrome did not show the expected public homepage.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", help="Path to Chrome or Chromium.")
    parser.add_argument("--source", type=Path, help="Reuse a public homepage screenshot.")
    parser.add_argument("--screenshot", type=Path, help="Save the verified raw browser screenshot here.")
    parser.add_argument("--font", type=Path, required=True, help="Medium-weight font covering Chinese and Latin.")
    parser.add_argument("--font-index", type=int, default=0, help="Font collection index. PingFang SC Medium is 7.")
    parser.add_argument("--output", type=Path, default=ROOT / "assets" / "psychhot-preview.png")
    args = parser.parse_args()
    chrome = args.chrome or which("google-chrome") or which("chromium")
    if args.source is None and not chrome:
        parser.error("provide --chrome or --source")
    if args.source and args.screenshot:
        parser.error("--screenshot is available when capturing a fresh browser screenshot")

    with TemporaryDirectory(prefix="psychhot-preview-") as directory:
        temporary = Path(directory)
        screenshot = args.source or temporary / "homepage.png"
        if args.source is None:
            capture_homepage(chrome, screenshot, temporary / "profile")
        with Image.open(screenshot) as image:
            width, height = image.size
        run([
            sys.executable, str(ROOT / "scripts" / "render_yourself_preview.py"),
            "--source", str(screenshot), "--crop", "0", "0", str(width), str(height),
            "--title", TITLE, "--font", str(args.font), "--font-index", str(args.font_index),
            "--output", str(args.output),
        ], check=True)
        if args.screenshot:
            copyfile(screenshot, args.screenshot)


if __name__ == "__main__":
    main()
