# Your own software on the device

The images of a release are locked. Root has no password, the image holds no SSH key, the SSH
server is off, and the system is read-only and checked block by block. Nobody can log in to a
tablet that runs such an image, its owner included, so no software can be copied onto it
either.
That is on purpose: a published image must not carry a password or a key that would open every
device.

The licences still give you the right to run a changed version on your tablet: the GPL-3.0 of
Aludra, the LGPL-3.0 of Qt and the licences of the other programs in the image. The way to do it
is to build a system yourself, with your own access and your own keys, and to install it from a
USB stick. Aludra does not use Secure Boot, it has to be off in the UEFI setup, so the tablet
starts any stick you give it. This page goes through it.

| | Image of a release | Your own build |
|---|---|---|
| Log in as root | no | with your SSH key, or on the console with your password |
| Plugins of your own | no, only the shipped ones | yes, on the data area |
| Updates | those of the project | yours, signed with your own keys, and those of the project if you keep its certificate |
| Changed program, changed Qt | no | yes, it is your build |

## 1. Build your own system

Check out the source of the release you want to start from (the notes of each release name its
tag) and follow [getting-started.md](getting-started.md#or-build-the-image-yourself), with these additions:

- **Access.** Put your SSH public key into `build/authorized_keys`. Then the SSH server runs and
  takes that key for root. `ROOT_PW=…` sets a password for root on the console as well. The key
  file stays out of git (`.gitignore`). A build with `PUBLIC=1`, which is only for images to give
  away, leaves the key out and refuses `ROOT_PW`.
- **Keys for your own updates (optional).** Make a root and a signing key of your own with
  OpenSSL 3. macOS ships LibreSSL, so name an OpenSSL 3 with `OPENSSL=…` there:

  ```sh
  build/update-keys.sh root ~/own-keys owner
  build/update-keys.sh signing ~/own-keys build
  ```

  Copy `root.pem` and `root.crl.pem` from `~/own-keys` into
  `build/sealed/rootfs/usr/local/share/aludra/rauc/` before you build, under names of your own,
  for example `owner.pem` and `owner.crl.pem`, so that they do not replace the files of the
  project of the same name. Every `.pem` file there counts. The system then takes bundles signed
  under your root. `root.key` stays offline with you. If that folder also holds
  the certificate of the project, your system takes the project's bundles too, and installing
  one of them replaces your system with the project's.
- **Your changes.** Change the source as you like. The display links Qt dynamically
  (`display/CMakeLists.txt`) from the Debian packages of the image (`build/build.sh`), so a
  changed Qt with the same interface can take their place in your image.

Then build the sealed system:

```sh
build/run.sh sealed
```

A name of your own belongs to a changed version that you pass on to others
([TRADEMARKS.md](../TRADEMARKS.md), [renaming.md](renaming.md)).

## 2. Install it

Write the stick as in [getting-started.md](getting-started.md#write-the-stick):

```sh
sudo ./write-stick.sh diskN sealed install
```

A tablet that already runs Aludra is erased by the installer of the sealed system only when the
stick also holds a backup of the frame or the file `aludra-no-backup.txt`. A backup is made on
the frame as root (`aludra-backup`, [updates.md](updates.md#layout-on-the-device)), which an image
of a release does not allow. So create an empty file `aludra-no-backup.txt` in the top folder of
the stick.

This erases the data area of the tablet: settings, Wi-Fi, paired phones, photos uploaded from a
phone and the state of the plugins. Photos on the micro-SD card stay where they are. Put your
Wi-Fi into `aludra-wifi.txt` on the stick, so that the new system finds it at its first start.
Then start the tablet from the stick as described in
[getting-started.md](getting-started.md#install-on-the-tablet).

## 3. Use your access

```sh
ssh root@aludra.local
```

- **Plugins of your own** go to `/srv/aludra/plugins/<id>/`, see
  [plugins.md](plugins.md#onto-the-device).
- **Keys of your own after the installation.** If you did not build your root into the system,
  copy it onto the data area. Bundles signed under it may have any version.

  ```sh
  ssh root@aludra.local mkdir -p /srv/aludra/update/own-keys
  scp ~/own-keys/root.pem ~/own-keys/root.crl.pem root@aludra.local:/srv/aludra/update/own-keys/
  ssh root@aludra.local systemctl restart rauc
  ```

## 4. Updates of your own

Sign a system you built with your signing key. `build/bundle.sh` needs `rauc` and `mksquashfs`
(Debian packages `rauc` and `squashfs-tools`). The tools container of the project has both, but
it sees only the project folder, so copy the signing certificate and key into `out/` first, which
git ignores:

```sh
mkdir -p out/keys && cp ~/own-keys/signing-build.pem ~/own-keys/signing-build.key out/keys/
display/tools/container.sh bash build/bundle.sh out/aludra-system.img out/aludra-system.roothash \
  1.0-own1 out/keys/signing-build.pem out/keys/signing-build.key out/aludra-own.raucb
```

Then either put the `.raucb` file into the top folder of the photo card, where the settings offer
it, or serve it from a channel of your own. Its address goes into
`/srv/aludra/update/own-source`, or into the system with `UPDATE_SOURCE=https://… build/run.sh
sealed`. What a channel file holds is in [updates.md](updates.md#flow-on-the-device).

## Back to the project's release

Install the image of a release from a stick in the same way. Your own build allows a backup
first, with `aludra-backup` over SSH ([updates.md](updates.md#layout-on-the-device)), so that the
tablet keeps its photos and settings. Without one, `aludra-no-backup.txt` on the stick erases it.
