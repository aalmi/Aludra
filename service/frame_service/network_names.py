"""Names of Wi-Fi networks, between the bytes on air and the text the surfaces show.

A name is up to 32 bytes, in most networks UTF-8. wpa_supplicant prints every byte outside
printable ASCII as an escape (`printf_encode`). `decoded_ssid` undoes that for the surfaces.
A name that is no UTF-8 (an older router with a name in Latin-1) has no text of its own: it is
shown as wpa_supplicant printed it, and `ssid_bytes` turns exactly that text back into the
bytes of the network, so that the frame can still get into it.
"""

from __future__ import annotations

import re

# What printf_encode of wpa_supplicant writes behind a backslash: " \ e n r t, and xHH for
# every other byte that is not printable ASCII.
ONE_ESCAPE = rb'\\(x[0-9a-fA-F]{2}|[nrte"\\])'
ESCAPE = re.compile(ONE_ESCAPE)
PRINTED_NAME = re.compile(rb"(?:[^\\]|" + ONE_ESCAPE + rb")*", re.DOTALL)
NAMED_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"e": b"\x1b", b'"': b'"', b"\\": b"\\"}


def _escaped_byte(match: re.Match[bytes]) -> bytes:
    code = match.group(1)
    return bytes([int(code[1:], 16)]) if len(code) > 1 else NAMED_ESCAPES[code]


def decoded_ssid(raw: str) -> str:
    """Turn a name as wpa_supplicant prints it (bytes outside ASCII as hex escapes) into text.

    Exactly the escapes its `printf_encode` writes are undone. A name with anything else
    behind a backslash, or one that is no UTF-8, is shown as it came.
    """
    try:
        printed = raw.encode("utf-8")
        if not PRINTED_NAME.fullmatch(printed):
            return raw
        return ESCAPE.sub(_escaped_byte, printed).decode("utf-8")
    except UnicodeError:
        return raw  # an unusual name: as it came


def ssid_bytes(name: str) -> bytes:
    """Return the bytes of a network name as wpa_supplicant has to be given them.

    Usually the name as UTF-8. A name that is shown the way wpa_supplicant printed it,
    because its bytes are no UTF-8 (`decoded_ssid`), stands for those bytes: sent as the
    text with its backslashes it would name a network that does not exist. The price: a
    network whose name really is such a text (a backslash, `x` and two hex digits that are
    no UTF-8 as a byte) cannot be told from it and is not reached.
    """
    plain = name.encode()
    if "\\x" not in name or not PRINTED_NAME.fullmatch(plain):
        return plain
    meant = ESCAPE.sub(_escaped_byte, plain)
    try:
        meant.decode("utf-8")
    except UnicodeDecodeError:
        return meant
    return plain
