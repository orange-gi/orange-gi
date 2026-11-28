#!/usr/bin/env python3
"""Render the profile card with Pillow (`python3 -m pip install Pillow`)."""

import argparse
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

from PIL import Image, ImageDraw, ImageFont


PUBLIC_SOURCE = 'https://zhiyuxing.life/assets/yourself-21/mac-grid.webp'
DEFAULT_OUTPUT = Path(__file__).resolve().parents[1] / 'assets' / 'yourself-preview.png'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Local image file. Uses the public website image if omitted.')
    parser.add_argument('--crop', type=int, nargs=4, default=(109, 42, 1308, 882),
                        metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    parser.add_argument('--title', default='知与行 Yourself')
    parser.add_argument('--font', type=Path, required=True, help='Medium-weight font covering Chinese and Latin.')
    parser.add_argument('--font-index', type=int, default=0, help='Font index for a collection. PingFang SC Medium is 7.')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    source = args.source
    if source is None:
        with urlopen(PUBLIC_SOURCE, timeout=20) as response:
            source = BytesIO(response.read())
    with Image.open(source) as image:
        left, top, right, bottom = args.crop
        if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
            parser.error('--crop must describe an area within the source image')
        screenshot = image.crop(args.crop).convert('RGB')

    scale = 2
    width, height = 936, 640
    card = Image.new('RGBA', (width * scale, height * scale))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((0, 0, card.width - 1, card.height - 1), radius=96 * scale, fill='#f8f8f8')

    # Keep the crop proportional within the area above the title.
    factor = min(670 / screenshot.width, 470 / screenshot.height)
    window_width = round(screenshot.width * factor)
    window_height = round(screenshot.height * factor)
    if min(window_width, window_height) <= 4:
        parser.error('--crop must fit the card with room for its border')
    left = (width - window_width) // 2
    top = 53 + (470 - window_height) // 2
    bounds = (left * scale, top * scale, (left + window_width) * scale - 1, (top + window_height) * scale - 1)
    draw.rounded_rectangle(bounds, radius=46 * scale, fill='#ebebe9')

    inset = 2 * scale
    screenshot = screenshot.resize((window_width * scale - 2 * inset, window_height * scale - 2 * inset),
                                   Image.Resampling.LANCZOS)
    mask = Image.new('L', screenshot.size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius=44 * scale, fill=255)
    card.paste(screenshot, (left * scale + inset, top * scale + inset), mask)

    font = ImageFont.truetype(str(args.font), 48 * scale, index=args.font_index)
    label_left, label_top, label_right, label_bottom = draw.textbbox((0, 0), args.title, font=font)
    label_x = (card.width - label_left - label_right) // 2
    label_y = 575 * scale - (label_top + label_bottom) // 2
    draw.text((label_x, label_y), args.title, fill='#424749', font=font)

    card.resize((width, height), Image.Resampling.LANCZOS).save(args.output, optimize=True)


if __name__ == '__main__':
    main()
