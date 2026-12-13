"""The secret search of `./check secrets` (tests/static/secret_scan.py) finds what it is for.

Every example is put together at run time, so that this file itself holds nothing the search
would find.
"""

from __future__ import annotations

import unittest

from tests.static import secret_scan


def joined(*parts: str) -> str:
    """Return the parts as one text (keeps the whole example out of this file)."""
    return "".join(parts)


FINDS = {
    "private key": joined("-----BEGIN OPENSSH ", "PRIVATE KEY-----"),
    "SSH public key": joined("ecdsa-sha2-nistp256 ", "AAAA", "E2VjZHNh" * 6),
    "Wi-Fi key (psk)": joined("psk=", '"', "erfundenes-passwort", '"'),
    "Wi-Fi password (aludra-wifi.txt)": joined("password=", "erfunden-1234"),
    "GitHub token": joined("ghp_", "a1B2" * 10),
    "AWS key": joined("AKIA", "ABCDEFGHIJKLMNOP"),
    "Google API key": joined("AIza", "x" * 35),
    "Slack token": joined("xoxb-", "1234567890-abc"),
    "API secret key": joined("sk-", "a" * 24),
    "token in an address": joined("https://api.example.org/?token=", "a1b2c3d4e5f6g7h8"),
    "key or password in an assignment": joined('api_key = "', "A" * 24, '"'),
    "home folder of a computer": joined("/Users/", "erika/projekte"),
    "e-mail address": joined("erika.mustermann", "@", "mail.de"),
}
LEFT_ALONE = {
    "SSH public key": "ssh-ed25519 (invented, not a key) test@example",
    "Wi-Fi password (aludra-wifi.txt)": "password=Passwort des Netzes",
    "Wi-Fi key (psk)": 'psk="kurz"',
    "home folder of a computer": "/Users/Shared/Fotos",
    "e-mail address": "aludra@localhost, root@aludra.local, getty@tty1.service, a@example.org",
}


class PatternTest(unittest.TestCase):
    """Each pattern finds its example and leaves the harmless look-alike alone."""

    def test_the_wifi_file_of_earlier_versions_is_found_too(self) -> None:
        line = joined("passwort=", "erfunden-1234")
        self.assertEqual(len(secret_scan.scan_text("wlan.txt", line)), 1)

    def test_every_pattern_has_an_example_it_finds(self) -> None:
        self.assertEqual(set(FINDS), set(secret_scan.PATTERNS))
        for kind, line in FINDS.items():
            with self.subTest(kind=kind):
                self.assertEqual(
                    secret_scan.scan_text("x.txt", f"first line\n{line}\n"),
                    [f"x.txt:2: looks like a {kind}"],
                )

    def test_look_alikes_are_left_alone(self) -> None:
        for kind, line in LEFT_ALONE.items():
            with self.subTest(kind=kind):
                self.assertEqual(secret_scan.scan_text("x.txt", line), [])

    def test_third_party_licence_files_may_name_their_authors(self) -> None:
        address = FINDS["e-mail address"]
        kept = secret_scan.KEPT_AS_THEY_ARE[0]
        self.assertEqual(secret_scan.scan_text(kept, address), [])
        self.assertEqual(
            secret_scan.scan_text(kept, FINDS["private key"]),
            [f"{kept}:1: looks like a private key"],
        )


class ForbiddenNamesTest(unittest.TestCase):
    """The files a frame or a developer keeps for themselves are named, whatever they hold."""

    def test_the_files_of_today_and_of_before(self) -> None:
        for name in (
            "aludra-wifi.txt",
            "wlan.txt",
            "authorized_keys",
            "secrets.json",
            "id_ecdsa",
        ):
            self.assertIn(name, secret_scan.FORBIDDEN_NAMES)

    def test_a_forbidden_file_is_reported_without_being_read(self) -> None:
        found = secret_scan.check_secrets(["card-template/aludra-wifi.txt"])
        self.assertEqual(
            found,
            ["card-template/aludra-wifi.txt: is not ignored by git (holds the Wi-Fi password)"],
        )


if __name__ == "__main__":
    unittest.main()
