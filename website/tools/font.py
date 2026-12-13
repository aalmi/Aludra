#!/usr/bin/env -S python3 -B
"""Makes the web fonts of the website from the fonts of the display.

Usage: python3 website/tools/font.py      (needs fontTools: pip install fonttools)

Keeps all weights of the variable Inter, but only the Latin letters the pages use (Basic Latin,
Latin-1, Latin Extended-A and the usual punctuation), and Noto Sans Arabic in its two weights with
the Arabic letters, Arabic-Indic digits and the marks of direction. Writes them as WOFF next to
their licences. Both are under the SIL Open Font License 1.1 without a reserved name. A subset
stays under it, so the licence texts go along (website/assets/font/*-LICENSE.txt). The pages load
the Arabic font only where an Arabic letter is shown (unicode-range in base.css).
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from fontTools import subset  # type: ignore[import-not-found,unused-ignore]

REPO = Path(__file__).resolve().parents[2]
FONTS = REPO / "rootfs/usr/local/share/aludra/fonts"
TARGET = REPO / "website/assets/font"
UNICODES = (
    "U+0020-007E,U+00A0-017F,U+2010-2027,U+202F,U+2030-203A,U+20AC,U+2122,U+2153,U+2190-2193,U+2212"
)
FEATURES = "kern,liga,calt,tnum,cv11,ss03,ccmp,locl,mark,mkmk"
# Arabic, its digits, the marks of joining and direction. The base.css range of the face.
ARABIC_UNICODES = "U+0600-06FF,U+200C-200F,U+2066-2069"
ARABIC_FEATURES = "kern,liga,calt,ccmp,locl,mark,mkmk,init,medi,fina,isol,rlig"
# file of the display -> file on the website
ARABIC = {
    "NotoSansArabic-Regular.ttf": "notosansarabic-regular.woff",
    "NotoSansArabic-Bold.ttf": "notosansarabic-bold.woff",
}


def write_subset(source: str, unicodes: str, features: str, target: str) -> None:
    """Write the subset of one font of the display as WOFF into the folder of the website."""
    subset.main(
        [
            str(FONTS / source),
            f"--unicodes={unicodes}",
            f"--layout-features={features}",
            "--flavor=woff",
            "--no-hinting",
            f"--output-file={TARGET / target}",
        ]
    )
    print(f"wrote {TARGET / target}")


def main() -> int:
    """Write the subset and copy the licence. Return the exit code."""
    TARGET.mkdir(parents=True, exist_ok=True)
    write_subset("Inter.ttf", UNICODES, FEATURES, "inter-latin.woff")
    for source, target in ARABIC.items():
        write_subset(source, ARABIC_UNICODES, ARABIC_FEATURES, target)
    for licence in ("Inter-LICENSE.txt", "NotoSansArabic-LICENSE.txt"):
        shutil.copyfile(FONTS / licence, TARGET / licence)
    return 0


if __name__ == "__main__":
    sys.exit(main())
