# Security

Aludra runs on a device in people's homes, in their Wi-Fi, with their photos. Reports of security
problems are welcome and are taken seriously.

## Contact

This is the one place where the project names how to reach its maintainers privately. The
[Code of Conduct](CODE_OF_CONDUCT.md) and [CONTRIBUTING.md](CONTRIBUTING.md) refer to it.

- **Preferred:** a private report through GitHub: *Security → Report a vulnerability* in this
  repository ([direct link](../../security/advisories/new)). Only the maintainers can read it.
- **Without a GitHub account:** the project has no e-mail address for reports. Create a free GitHub
  account for the private report, or open a public issue that says only that you have a security
  problem and asks for a private way to send it, without any detail.

Please do **not** open a public issue for a security problem.

## What to send

- What an attacker can do, and what they need for it (in the same Wi-Fi, a card in the frame, …).
- The steps to reproduce it, the version (*Settings → General → Software version* on the frame) and the
  commit if you built it yourself.
- Whether you want to be named when the fix is published.

You get an answer within a week. Once the problem is understood we agree on a date for the fix and
its publication. Usually that is within 90 days. Fixes are announced in the release notes and, for
serious problems, as a GitHub security advisory.

## Supported versions

Until the first release only the current state of `main` is supported. After that, the newest
release gets security fixes.

## Known limitations

These are known and not yet solved. Reporting them again is not needed, ideas for them are welcome.

- **Pairing is the only lock of the page for phone and computer.** A browser has to enter a code
  shown on the frame once, or scan a QR code the owner opens in the settings on the frame.
  The QR code holds a random token that is valid for one phone
  and five minutes at most, and only while it is shown. Whoever photographs the screen in that
  time and is in the same network can pair instead of the owner, who then sees the device in
  the list on the frame. A paired device keeps its cookie for
  400 days and can change settings, delete photos and switch the frame off. Pairing happens over
  plain HTTP in the local network: whoever can read that traffic can take the cookie. The cookie
  belongs to the address the page was opened with (`aludra.local` and the IP address are paired
  separately, and the QR code pairs under the IP address). Pairing is tested against the real service, not yet on the tablet itself.
- **Updates only in the sealed system.** A device with the older layout takes no updates and is
  updated by installing it again from the stick. The sealed system
  ([`docs/updates.md`](docs/updates.md)) takes only bundles signed under the root certificate of
  the project (or an own one its owner put onto the device), from the update channel or as a
  `.raucb` file on the photo card, checks a revocation list and never goes back to an older
  version of the project. Whoever steals the signing key can sign bundles every device takes
  until it got the update with the new revocation list: the key is to live in a protected
  release environment on GitHub.
- **The data part of a plugin is confined, its display part is trusted.** On the device the
  kernel confines every run of a data part: its own user, a network namespace without network
  (connections only through a broker in the service, only to the hosts the plugin names and only
  to addresses on the internet. The connection stays in the service, which passes the bytes on),
  and photos, settings, the card and other plugins' files are
  covered (limits
  and what stays open: [`service/README.md`](service/README.md#how-far-data-parts-are-confined)).
  This is tested in a Debian container like the device, not yet measured on the tablet. The
  display part of a plugin runs inside the display and can reach what the display reaches. The
  public image has no way to add plugins other than the bundled ones: the only way so far is
  copying a plugin onto the device over SSH, and the public image has no SSH. Whoever wants a
  plugin of their own builds an image with their SSH key (`build/authorized_keys`, see
  [`docs/getting-started.md`](docs/getting-started.md)) and so trusts that plugin with the frame
  ([`docs/plugins.md`](docs/plugins.md)).
- **Physical access is full access.** Whoever has the tablet in hand can start it from a stick of
  their own (Secure Boot is off on the supported device).
- **Images are not yet bit-for-bit reproducible.** Package versions and dates are pinned
  (`build/pins.env`), identical bytes are not verified yet.
