# Plugin `guests`: the guest Wi-Fi as a QR code

Visitors point the camera of their phone at the frame and are on the guest Wi-Fi, without
typing a password. This is the first part of the guest mode. Uploading photos as a guest comes
later and is not part of this plugin yet (see „What may come").

The plugin asks nobody: `"network": []`. It only calculates, and only when a setting changes
(no `interval_s`, no `next_s`).

## The password and where it goes

The code **is** the password in readable form: whoever sees it can read it with any phone.
`plugin.json` therefore names the setting under `"reveals": ["password"]`. What follows from
that is the frame's doing, and
`tests/test_service.py` checks it against the running service:

- Only the display on the device (a request from 127.0.0.1) gets `data`. A phone or a computer
  gets the plugin with `data: null` and `local_only: true`, and the page there says that the
  widget is only to be seen on the frame.
- The settings page says at the field that the value becomes visible in the widget.
- `data` holds the password as text only while the user has switched „Passwort anzeigen" on.
  The display hides it at once when the switch goes off, before new `data` arrives.
- The data part prints nothing, so nothing reaches the log of the service.

For the owner: enter the password of a **guest network** only. Whoever stands in front of the
frame can join the network the code describes.

## What the code says

The common form that phones and scanner apps read, described by the ZXing project („Barcode
Contents", <https://github.com/zxing/zxing/wiki/Barcode-Contents>):

```
WIFI:T:WPA;S:<name>;P:<password>;;           secured (WPA, WPA2, WPA3)
WIFI:T:WPA;S:<name>;P:<password>;H:true;;    the network does not announce its name
WIFI:T:nopass;S:<name>;;                     open
```

- `T:WPA` stands for every network with a password, WPA3 included. `T:SAE` is not used, and no
  `R:` field (a guest network should let old phones in). WEP is not offered. This follows
  the grammar of the WPA3 specification of the Wi-Fi Alliance (section 7.1), quoted at second hand
  (https://stevetech-me.pages.dev/posts/wifi-qr-codes-are-broken). The specification itself was
  not read.
- `\ ; , " :` in name and password get a backslash in front.
- A name or password of hexadecimal digits alone (`12345678`, `cafe`) is set in quotation
  marks, as the ZXing description asks, so that no reader takes it for bytes in hexadecimal.
- Characters outside ASCII are written as UTF-8.
- `data.tricky` is true whenever one of the last three applies: phones may then disagree on
  how to read the code, and the large view adds a sentence on joining by hand.

## How the code is made

The encoder was written for this plugin, with the standard library only. It lies in the kit
for data parts now (`from frame_kit import qr`, `service/frame_service/kit/frame_kit/qr/`),
because the frame itself shows a code as well (pairing a phone). The plugin
keeps `wifi.py`. No code of others was taken over.
The method is the one of ISO/IEC 18004 (the standard itself costs money and was not read). It
was written from the freely available descriptions of the method (the „QR Code Tutorial" at
<https://www.thonky.com/qr-code-tutorial/>, „Creating a QR Code step by step" by Project
Nayuki (<https://www.nayuki.io/page/creating-a-qr-code-step-by-step>) and the Wikipedia
articles „QR code" and „Reed-Solomon error correction"), as the author knew them. Their texts
and tables are not copied here. The numbers in `encoding.BLOCKS` (error correction codewords
and blocks per version) are values of the standard.

| Module | What it does |
|---|---|
| `wifi.py` | the text of the code: the three forms, backslashes, quotation marks |
| `qr/encoding.py` | byte mode: mode, length, bytes, terminator, padding. Splitting into blocks. Weaving data and error correction codewords. Which version and level fit |
| `qr/reed_solomon.py` | GF(256) modulo x⁸+x⁴+x³+x²+1, generator polynomials, the remainder that is the error correction |
| `qr/layout.py` | finder patterns, separators, timing lines, alignment patterns, the dark module, format information (BCH 15,5) and version information (BCH 18,6), and the zigzag in which the codewords are laid |
| `qr/masks.py` | the eight masks and the four rules that rate a symbol. The mask with the fewest points is taken |
| `qr/__init__.py` | the one entry: `encode(bytes) -> Code(version, level, mask, rows)` |

Limits, on purpose: byte mode only. Versions 1 to 11 (21 to 61 modules a side). Error
correction level M, or Q where that needs no larger version (versions 1 to 4). The longest
text the settings allow (a name of 32 bytes and a password of 63 characters, every one with a
backslash, hidden) has 215 bytes and fits version 11 at level M (251). A usual network
(`Gaeste-Beispiel` with a password of 17 characters) gives version 4, 33 × 33 modules.

One choice the descriptions leave open: what counts as „looks like a finder pattern" when the
masks are rated. Here it is the pattern dark-light-dark×3-light-dark with four light modules
on one side, each occurrence inside the symbol. Other implementations also count the edge of
the symbol as light. The choice only decides which of the eight valid masks is taken.

## How it was checked

In the project, without anything foreign (`service/tests/test_kit_qr*.py` for the encoder,
`tests/test_*.py` here for the rest):

- Reed-Solomon against published values: the generator polynomials for 7 and 10 codewords, the
  error correction codewords of the symbol 1-M for „HELLO WORLD" (alphanumeric mode: the plugin
  itself only writes byte mode, the codewords are given to the division directly) and of the
  symbol 1-M for „01234567", the example of the standard. And by a second calculation: every
  block with its error correction has syndromes of zero.
- Layout against published values: codewords per version (26 … 404) and left-over modules,
  format information for all four levels, version information of versions 7 to 11, bytes per
  version at M and Q. The patterns themselves module by module.
- Masks and rating on matrices small enough to count by hand.
- Whole symbols: `service/tests/data/qr_reference_codes.json` holds five symbols (versions 1, 4, 4, 7, 11) that
  the encoder has to reproduce exactly, and every length from 0 to 251 bytes is read back by a
  small reader of the tests (`service/tests/qr_reading.py`: format, mask, zigzag, blocks, syndromes, text).

Outside the project, while it was written (26 November 2026, nothing of this is a dependency):

- **Other encoders:** for 753 contents of 1 to 251 bytes and each of the eight masks, every
  module equal to python-qrcode 8.2. Equal to segno 1.6.6 as well once its one difference is
  allowed for (segno adds a zero codeword after the terminator where the stream already ends on
  a codeword boundary, and readers ignore what follows the terminator). The five reference symbols
  were written only after python-qrcode gave the same modules.
- **Readers:** thirteen codes (short and long names and passwords, `\ ; , " :`, umlauts and
  other UTF-8, digits only, 63 characters, the longest possible text, open, hidden), drawn as
  pictures with 3 and with 6 pixels per module and read back with zxing-cpp 2.3.0 and with the
  QR reader of OpenCV 5.1. The pictures `./check-plugin` takes of the large view (both shapes,
  every example) were read back the same way.
- **Not checked: a real phone.** Whether an iPhone and an Android phone join a real network
  from the code: with a plain password, with special characters, with a password of digits
  only (the quotation marks), with umlauts in the name, with a hidden network and with WPA3,
  has to be tried on the device.

## Settings

| Key | Type | Values | Meaning |
|---|---|---|---|
| `ssid` | `text` | up to 32 characters (and 32 bytes in UTF-8), default `""` | name of the network |
| `security` | `choice` | `wpa` (default: WPA, WPA2, WPA3), `nopass` | whether the network asks for a password |
| `password` | `secret`, under `reveals` | 8 to 63 printable ASCII characters, or empty | the password. Ignored for an open network |
| `hidden` | `switch` | default `false` | the network does not announce its name (`H:true`) |
| `greeting` | `text`, display only | up to 60 characters, default `""` | a sentence for the guests in the large view |
| `show_password` | `switch` | default `false` | the large view also shows the password as text (then, and only then, `data` holds it) |

Context used: none.

`setup` (then `data` is `null`): the key of the sentence under `messages` in `plugin.json`

- `name`, no name: „Für das Gäste-WLAN in den Einstellungen den Namen des Netzes eintragen.“
- `password`, secured, no password: „Für das Gäste-WLAN in den Einstellungen das Passwort des Netzes
  eintragen.“
- `name_length`, name longer than 32 bytes: „Der Name des Gäste-WLANs ist zu lang: Ein WLAN-Name hat
  höchstens 32 Bytes.“
- `password_form`, a password that is none: „Das Passwort des Gäste-WLANs braucht 8 bis 63 Zeichen
  ohne Umlaute.“
- `too_long`, name and password do not fit one code (cannot happen within the limits above).

## `data`

| Field | Type | Meaning |
|---|---|---|
| `wifi.ssid` | string | name of the network |
| `wifi.security` | string | `wpa` or `nopass` |
| `wifi.hidden` | boolean | the network does not announce its name |
| `wifi.password` | string or `null` | the password as text, only with `show_password`. Otherwise `null` |
| `qr.version`, `qr.level` | integer, string | version 1 to 11, level `M` or `Q` |
| `qr.size` | integer | modules a side (21 to 61) |
| `qr.rows` | list of strings | the modules without the quiet zone: `size` strings of `size` characters, `1` dark, `0` light, the form the building block `QrCode` draws |
| `tricky` | boolean | name or password are written in a way not every phone may read alike |

Example: `tests/data/example.json` (what the data part makes of `tests/request.json`). The
largest `data` is under 8 kB. Nothing is kept across restarts (`keep`), no files are written.

## Notes for the display part

- The card is quiet: a Wi-Fi sign, „Gäste-WLAN", the name, „Für den Code antippen". It never
  shows the code or the password. Narrow, it leaves the sign out. Low, the hint.
- The large view shows the code on the one light surface a view may have (`QrCode`):
  next to the words when the view is wider than high, above them
  otherwise. On the device (1.42 pixels per point) a module of the usual code (version 4) has
  10 screen pixels in landscape and about 15 in portrait. One of the largest code (version 11)
  has 6 in landscape and, in portrait, 8 with few words below it and never fewer than 4: there
  the code keeps a side of 210 points whatever the words need, which is 3 pixels per module
  even at one pixel per point.
- A matrix that is none (or a view too small) gives a sentence instead of a code.
- Nothing moves, and the view has no buttons of its own.

## What may come

Uploading photos as a guest (a second code with the address of the frame and a time-limited
access) needs things of the frame that do not exist yet. The plugin is built for it to join:
`data` groups what belongs to the Wi-Fi under `wifi` and its code under `qr`, the QR modules
know nothing about Wi-Fi (`qr.encode` takes any bytes), and the large view lays out one code
with its words.

## Tests

`./check-plugin guests` runs everything and takes pictures. Singly:
`./check unit --only plugins/guests` and
`display/tools/run-test.sh plugins/guests/tests/tst_guests.qml`. `tests/views.json` lists the
views that are checked and photographed, `tests/data/` holds their example `data` (an invented
network „Gaeste-Beispiel" with an invented password), `tests/request.json` the request the data
part is tried with in the starter of the service.

QR Code is a registered trademark of DENSO WAVE INCORPORATED.
