"""The text a phone reads from the code to join a Wi-Fi network.

The common form, as phones and scanner apps understand it (README.md names the descriptions):

    WIFI:T:WPA;S:<name>;P:<password>;;        secured, also WPA3
    WIFI:T:WPA;S:<name>;P:<password>;H:true;; the network does not announce its name
    WIFI:T:nopass;S:<name>;;                  open

`T` is WPA for every network with a password: the same word stands for WPA2 and WPA3.
"""

from __future__ import annotations

import re

SECURED = "wpa"  # the values of the setting `security`
OPEN = "nopass"
TYPE_SECURED = "WPA"  # what the code calls them
TYPE_OPEN = "nopass"
MAX_NAME_BYTES = 32  # of a network name in UTF-8
PASSWORD = re.compile(r"[ -~]{8,63}")  # a passphrase: 8 to 63 printable ASCII characters
# These would end or split a field. A backslash before them says they belong to the value.
SPECIAL = re.compile(r'([\\;,":])')
# A value of hexadecimal digits alone could be taken for bytes written in hexadecimal:
# quotation marks say that it is text.
HEXADECIMAL = re.compile(r"[0-9A-Fa-f]+")
ASCII_LIMIT = 128


def field(value: str) -> str:
    """Return a name or a password as it stands in the text of the code."""
    if HEXADECIMAL.fullmatch(value):
        return f'"{value}"'
    return SPECIAL.sub(r"\\\1", value)


def is_tricky(value: str) -> bool:
    """Tell whether phones may disagree on how to read this value.

    They do about quotation marks, escaped characters and anything outside ASCII.
    """
    return field(value) != value or any(ord(character) >= ASCII_LIMIT for character in value)


def text(name: str, password: str | None, hidden: bool) -> str:
    """Return the text of the code. `password` None means an open network."""
    parts = [f"T:{TYPE_OPEN if password is None else TYPE_SECURED}", f"S:{field(name)}"]
    if password is not None:
        parts.append(f"P:{field(password)}")
    if hidden:
        parts.append("H:true")
    return "WIFI:" + ";".join(parts) + ";;"
