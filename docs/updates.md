# Updates

The sealed system is a second disk layout: two read-only system partitions, each verified block
by block. A signed update is written to the one that is not running. If the new system does not
come up healthy, the tablet starts the previous one again.

Where this stands today: the [releases](https://github.com/aalmi/Aludra/releases/latest) carry the
sealed system and signed updates. All of it is tested in a virtual machine, and an update from a
USB stick has run on the Winpad X9. `build/run.sh` still builds the older layout with one system
partition unless you ask for `sealed`. A tablet with the older layout takes no updates and is
updated by a new installation from the stick.

## Layout on the device

`build/run.sh sealed` builds the system and an image to install it from (`build/sealed.sh`).
Write it to a stick with the word `sealed` and install it as described in
[getting-started.md](getting-started.md#write-the-stick):

```sh
build/run.sh sealed
sudo ./write-stick.sh diskN sealed install
```

The installer of the sealed system erases a tablet that already holds Aludra only when the stick
also holds a backup of it (made with `aludra-backup`, which arms the stick itself) or the file
`aludra-no-backup.txt`.

The photo volume of the stick is called `ALUDRA`. An `aludra-backup` installed on a frame
before the volume got this name knows only the old name `FOTOS` and stops with "no stick of the
sealed system". Before you save, run the version of the project once over SSH instead, from the
folder of the project:

```sh
ssh root@<frame> sh -s < rootfs/usr/local/bin/aludra-backup
```

| Partition | Size | Content |
|---|---|---|
| `efi` | 128 MiB | GRUB and its environment block `grubenv` |
| `system-a` | 4 GiB | a system with kernel and initrd, the hash tree behind it |
| `system-b` | 4 GiB | the second slot, same layout |
| `data` | the rest | settings, secrets, Wi-Fi, uploaded photos, plugin state, logs, the clock |

- The system is an uncompressed ext4 image, built reproducibly. dm-verity checks every block
  that is read against a hash tree stored behind the file system in the same partition. A
  changed byte is a read error, and the device restarts.
- The root hash lies outside the slot, in `grubenv`. GRUB passes it to the kernel.
- RAUC writes updates and GRUB chooses the slot. The small configuration embedded in GRUB only
  picks a slot and then loads `/boot/grub/aludra.cfg` from it, so start logic comes with updates.
  GRUB itself is never replaced.
- `data` is mounted at `/srv/aludra` and never touched by an update. Everything the device knows
  about itself lives there, including the machine ID and the SSH host keys. Wiping `data` gives a
  factory-fresh device. A newer version must keep reading the data of an older one, and changes to
  data formats are additive so that falling back works.

Sealing protects against storage errors and accidental changes. It does not protect against
someone with root access or with a USB stick at the device, because there is no Secure Boot.
Forged updates are stopped by the signature of the bundle, not by the sealing.

## Bundle and versions

An update is a RAUC bundle in the `verity` format (`build/bundle.sh`). It holds the whole system
image with a block hash index and the root hash. With the index RAUC streams over HTTP only the
blocks that neither slot already has, so a small change is a small download. The whole slot is
written every time.

A bundle names the kind of device it is for (`compatible`, today `aludra-baytrail`) and a
version. Versions compare like Debian upstream versions: `1.3~beta1` < `1.3` < `1.3.1` < `1.10`.

RAUC checks the signature and `compatible`. The `pre-install` handler then refuses a project
bundle whose version is older than the floor or that failed on this device before
(`build/sealed/rootfs/usr/local/lib/aludra/update/versions.py`). The floor is the highest of

- the highest project version that ran healthy on this device,
- the version of the running system,
- the minimum version the channel named last.

The same version may be written again, an older one may not.

## Flow on the device

1. **Daily check.** A timer runs `build/sealed/rootfs/usr/local/lib/aludra/update/check.py` once a
   day at a random time. It waits until the clock was set from the network, because RAUC checks
   certificates against the clock.
2. **Channel.** The device fetches `stable.json` or `beta.json` from the update source. A channel
   file is only a pointer: `version`, `url`, `security`, `notes`, `min_version`, `expires`. The
   device reads manifest and signature of the bundle itself with `rauc info`. A channel past
   `expires` is not used, so a frozen channel cannot pass as "up to date".
3. **Installation.** With automatic updates on (the default) RAUC writes the bundle into the free
   slot in the background. With "Notify only" the device asks first. RAUC does not activate the
   slot yet.
4. **Question.** The frame asks when to install: tonight, now or later. The phone page shows the
   same under Software update. "Later" holds for seven days, then it counts as tonight.
5. **Switch.** The service activates the slot and restarts during the sleep hours (or between 2 and
   5 o'clock without them), the charger is plugged in, the battery has at least 50 % and nobody
   has touched the frame for two minutes (`service/frame_service/system/update_switch.py`).
6. **Health report.** After the start `build/sealed/rootfs/usr/local/lib/aludra/update/health.py`
   marks the slot good once the data partition is mounted, taking over the data did not fail, the
   service answers and the display has drawn its first frame. The first start after an update has
   three minutes for this.
7. **Fallback.** If the new system is not healthy in time, the device restarts and GRUB starts
   the previous slot. A hang ends the same way through the hardware watchdog. A start that ended
   by a hang or a power cut gets one more try the next night. After that the version is noted as
   failed and not taken again. A slot that was healthy before gets three starts in a row.

![The frame asks whether to install a new version tonight, now or later](images/update.webp)

**From the card.** Without Wi-Fi, put the same `.raucb` file into the top folder of the photo
card or a USB stick. The device reads up to four bundles, shows the newest one for this device
in the settings and installs it on request. Signature, device and version are checked exactly as
for an update from the network (`build/sealed/rootfs/usr/local/lib/aludra/update/card.py`).

The settings page also offers the mode (Automatic, Notify only, Off), "Check now" and the choice
of the channel, which is hidden until the version is tapped seven times.

## Keys

RAUC verifies bundles with X.509 certificates. `build/update-keys.sh` makes them.

| Key | Where it is kept | Lifetime |
|---|---|---|
| root key | offline with the publisher | 30 years |
| signing key | secret of the GitHub release environments | 5 years |
| root certificate and CRL (public) | in every system, `build/sealed/rootfs/usr/local/share/aludra/rauc/` | as the root |

The device trusts only the root certificate, so a new signing key changes nothing on it. A stolen
signing key is revoked with `build/update-keys.sh revoke`, and the new CRL reaches devices with the
next update. Every certificate is valid from 1 January 2000, so a device whose clock fell back still
accepts a bundle. `build/check-update-keys.sh` stops a build whose certificate or CRL runs out
within two years, and a `PUBLIC=1` build that carries none.

**Your own systems.** Put the root certificate and CRL of your own root as `.pem` files into
`/srv/aludra/update/own-keys/` and run `systemctl restart rauc`
(`build/sealed/rootfs/usr/local/lib/aludra/update/trust.py`). Bundles signed under your own root may
have any version. Your own channel address goes into `/srv/aludra/update/own-source`. Both need
root on the device, which only a system you built yourself gives. The whole way, for a tablet
that runs a release, is in [own-software.md](own-software.md).

## Releasing

Two workflows publish updates as GitHub releases and maintain the channel files.

- `.github/workflows/release.yml` runs on a version tag such as `v1.3`. It runs `./check` and
  `build/vm-check.sh`, then waits for a reviewer in the environment `release`. After approval it
  builds with `PUBLIC=1`, signs the bundle, checks it against the root certificate and points
  `beta.json` at it. Started by hand with `action=promote` and approved in `release-stable`, it
  moves the beta version to `stable.json`.
- `.github/workflows/security-updates.yml` runs daily. It compares the released package list with
  the Debian security archive and builds a security update at most once a week, at once for
  urgent or exploited issues. Such a build takes the code of the branch `released`, never that
  of `main`, and changes only the Debian snapshot. It runs in the environment
  `release-security`. The update goes to beta and moves to stable by itself after three days
  unless stopped with `action=stop`. A stopped security update is not built again until Debian has
  something newer than it held, or until you start the run with `force`. The same run renews
  `expires` of both channels (30 days). While beta holds a newer release than stable, its security
  updates stay on beta until the publisher promotes them with `action=promote` of `release.yml`.
  Stable gets no security updates during that time, so promote such a beta soon. If you stop it,
  `released` has to go back as well (see below).

The branch `released` holds the code of the last release and the repairs its build needs, so new
features on `main` reach a device with a release only. The publisher keeps it up to date:

- Before setting the tag of a release, merge `released` into `main`. Once the release is
  published, move `released` forward to that tag.
- These go to both branches, onto `released` with `git cherry-pick`: every change below
  `.github/workflows`, a repair the build or its checks need, and new certificates or a new
  revocation list in `build/sealed/rootfs/usr/local/share/aludra/rauc`.
- Never merge `main` into `released` between releases, that would bring the new features along.
- After a new release was stopped on beta, `released` is ahead of stable, and the security run
  refuses to build. Go back with `git revert` of the new commits and publish the result as a new
  version, or publish a repaired one.

Before it builds, the security run checks that `released` belongs to the release it continues and
has the workflow files of `main` (GitHub refuses the release otherwise). It lists the commits
since that release in its log.

Nothing is published when a build or check fails. `build/release-dry-run.sh` runs the same
scripts locally with throwaway keys and no network traffic.

Before the first release the publisher makes the keys (`update-keys.sh root`, then `signing`),
commits the public root certificate and CRL, and stores the signing key and certificate as the
secrets `UPDATE_SIGNING_KEY` and `UPDATE_SIGNING_CERT` of the environments `release` and
`release-security`, never as repository secrets.

## Moving an older device

This is for a tablet that still runs the software from before the rename. It answers as
`fotorahmen.local` and its units are called `fotorahmen-*`. The migration tool
(`migration/aludra_migrate`) moves it to Aludra in place and keeps settings, Wi-Fi, photos and
plugin state. The result is the older layout with one system partition, not the sealed system.
You need SSH access as root and the tablet on its charger.

```sh
# on your computer: build the bundle, back up the data, copy the bundle
python3 build/migration_bundle.py
ssh root@fotorahmen.local 'tar -C / -czf - etc/fotorahmen srv/fotorahmen' > backup.tar.gz
scp out/aludra-migration.tar.gz out/aludra-migration.tar.gz.sha256 root@fotorahmen.local:/tmp/

# on the tablet
cd /tmp && sha256sum -c aludra-migration.tar.gz.sha256
tar -xzf aludra-migration.tar.gz && cd aludra-migration
python3 aludra-migrate check      # says what the next step would do, changes nothing
python3 aludra-migrate prepare    # puts the new state beside the old one
python3 aludra-migrate commit     # switches
systemctl reboot
```

After the restart the tablet answers as `aludra.local`. Every phone has to pair once more,
because the new address is a different site for its browser. Check the frame. Then either go
back or finish:

```sh
aludra-migrate rollback    # back to the old state (then systemctl reboot), possible until cleanup
aludra-migrate cleanup     # removes the old state for good
```

`aludra-migrate status` tells where the device stands. Every step can be repeated. The steps run
as the unit `aludra-migration`, so a lost SSH connection does not stop them, and their output is
in `/run/aludra-migration.log`. A switch interrupted by a power cut is finished at the next start.
