# Files for the photo card

The photos go on the photo card (or the stick). Next to them Aludra understands a few files that tell
the device something. Each starts with `aludra-` so that it stands out among the photos. The full
description, including the files the device writes to the card itself, is in
[`docs/getting-started.md`](../docs/getting-started.md#files-on-the-card).

| File | Effect |
|---|---|
| `aludra-wifi.txt` | a Wi-Fi network the device does not know yet |
| `aludra-install.txt` | starting from this stick installs the system on the internal storage |
| `aludra-diagnosis.txt` | a minute after every start the device writes a report to the card, as long as the file is there |
| `aludra-no-backup.txt` | the installer of the sealed system may erase a tablet that already holds Aludra without a backup |

## In this folder

This folder is the template for what the image build and `write-stick.sh` put on the card. In the
repository it holds only this description.

If you build an image for yourself, you can put your Wi-Fi file here, named `aludra-wifi.txt`:

```text
ssid=Name of the network
password=Password of the network
```

It is never committed (`.gitignore`). In an own build (`PUBLIC=0`) the build adds the network to the
known networks of the image, and `write-stick.sh` copies the file to the card. An image to publish
(`PUBLIC=1`) gets neither.

Settings do not belong on the card. They are set on the device or on the phone page and stored in the
device.
