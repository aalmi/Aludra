#!/usr/bin/env -S python3 -B
"""Writes one self-contained preview of a built page: style, font, pictures, videos, script.

Usage: python3 website/tools/preview.py <output.html> [language, default de]

Build first (website/tools/build.py. Pictures and videos: images.py, videos.sh). The file has no
<!doctype>, <html>, <head> or <body>: it starts with <title>, then <style>, then the content and
the script, so that it can be placed into a page skeleton of its own (for example to publish it
as a preview). Each video is embedded once, as H.264 in its largest width. The smaller widths and
the AV1 versions are left out. Links between the language pages point to the top of the preview.
Stops with an error when the file would be larger than 12 MB.
"""

from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

WEBSITE = Path(__file__).resolve().parents[1]
ASSETS = WEBSITE / "assets"
STYLES = ("base.css", "sections.css", "motion.css")
TYPES = {
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".woff": "font/woff",
    ".png": "image/png",
    ".mp4": "video/mp4",
}
LIMIT = 12 * 1024 * 1024
SMALL_SOURCE = re.compile(r'\s*<source [^>]*(?:media="[^"]*"|type="video/webm[^"]*")[^>]*>')
LOCAL = re.compile(r'(src|poster)="\.\./(assets/[^"]+)"')


def data_uri(path: Path) -> str:
    """Return the file as a data URI."""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{TYPES[path.suffix]};base64,{encoded}"


def embed_style() -> str:
    """Return the style sheets with the font embedded."""
    css = "\n".join((ASSETS / name).read_text(encoding="utf-8") for name in STYLES)
    return re.sub(
        r'url\("(font/[^"]+)"\)', lambda match: f'url("{data_uri(ASSETS / match.group(1))}")', css
    )


def embed_body(page: str) -> str:
    """Return the content of the body with every local file embedded."""
    body = page.split("<body>", 1)[1].rsplit("</body>", 1)[0]
    body = re.sub(r'\s(srcset|sizes)="[^"]*"', "", body)
    body = re.sub(r'\sloading="lazy"', "", body)
    body = SMALL_SOURCE.sub("", body)
    body = LOCAL.sub(lambda match: f'{match.group(1)}="{data_uri(WEBSITE / match.group(2))}"', body)
    return re.sub(r'href="\.\./[a-z]{2}/"', 'href="#"', body)


def main() -> int:
    """Write the preview. Return the exit code."""
    if len(sys.argv) < 2:  # noqa: PLR2004
        print(__doc__, file=sys.stderr)
        return 2
    language = sys.argv[2] if len(sys.argv) > 2 else "de"  # noqa: PLR2004
    page = (WEBSITE / language / "index.html").read_text(encoding="utf-8")
    script = (ASSETS / "site.js").read_text(encoding="utf-8")
    content = (
        f"<title>Aludra</title>\n<style>\n{embed_style()}</style>\n"
        '<script>document.documentElement.classList.add("js");</script>\n'
        f"{embed_body(page).strip()}\n<script>\n{script}</script>\n"
    )
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    size = target.stat().st_size
    print(f"wrote {target} ({size / 1024 / 1024:.2f} MB)")
    if size > LIMIT:
        print("larger than 12 MB", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
