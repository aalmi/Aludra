# Contributing to Aludra

Aludra is small on purpose and has to run for months without anyone looking after it. That
shapes how changes are made. Everyone takes part under the [Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Report a bug** as a GitHub issue: what you did, what you expected, what happened, the version
  (*Settings → General → Software version*) and the device. A diagnosis report helps: put an empty file
  `aludra-diagnosis.txt` on the photo card, restart the frame and attach the report it writes.
  Read it first. It lists the network addresses of the frame, the names of the Wi-Fi networks in
  range and lines of the system log. Remove what you do not want in public.
- **A new device:** describe it in an issue (model, processor, screen, Wi-Fi chip) and, if you
  can, add its description to [`service/devices/`](service/devices/). See
  [docs/getting-started.md](docs/getting-started.md#tested-on).
- **A plugin:** start from [`plugins/example/`](plugins/example/) and follow
  [docs/plugins.md](docs/plugins.md). `./check-plugin <id>` checks it.
- **A translation:** see [docs/translations.md](docs/translations.md). Ask in an issue before you
  start a language, so that work is not done twice.
- **Security problems** go privately to the contact in [SECURITY.md](SECURITY.md), never into a
  public issue.

Issues and pull requests in English or German are both fine.

## Before you write code

Read [docs/architecture.md](docs/architecture.md) for the part you are going to touch. For
anything larger than a fix, open an issue first and say what you plan. The rules:

- Stable before new. A feature that puts months of unattended running at risk does not go in.
- **Three parts with fixed borders.** The service holds the state and talks to the network and the
  system. The display and the phone page only call the API of the service. A changed or removed
  field of the API raises its version, and both surfaces change in the same commit.
- Every widget is a plugin. A plugin is added or removed without changing a file outside its
  folder. The core knows no plugin by name. A broken plugin affects only itself.
- **Size.** A file has at most 400 lines, a function at most 40 and at most three levels of
  indentation. `./check size` checks the lengths.
- Dependencies. The service uses only the Python standard library, the display only Qt from
  Debian, the phone page no library at all. A new dependency needs a good reason in the pull
  request and a licence that fits.
- **English code.** Names, comments, file names and commit messages are English. Visible texts
  live in one file per language and part, never in the code
  ([docs/translations.md](docs/translations.md)).
- Design values live in one place: `Style` of the display, `css/tokens.css` of the phone page. No
  colour, spacing, radius or duration as a number in a component.
- **Errors.** No error is swallowed. An empty `except` or `catch` is not allowed. Every network
  request has a timeout, a size limit and backoff after errors. Files are written completely or
  not at all.
- Performance. Nothing waits in the UI thread. Nothing is redrawn without a change. Anything
  that moves for longer than a second needs a measurement on the device in the commit message.
- **Security.** Every input is checked in the service. External programs get an argument list,
  never a shell string. A file name from outside is never used as a path. Only sources whose terms
  allow automated requests are asked ([docs/data-sources.md](docs/data-sources.md)).
- **Nothing private** in the repository: no addresses, places, keys, passwords or real photos,
  not in tests or examples either.
- Comments say why, not what. No commented-out code, no `TODO` without an issue (`TODO(#12)`).

## Making a change

1. Fork the repository and work on a branch of your own.
2. Install the tools once: `npm ci` for eslint. `./check` names everything else that is missing.
3. Write the change **with its tests**. A fixed bug gets a test that fails without the fix. A new
   function gets tests for the good case, the error case and the limits.
4. Run `./check`. It has to pass without a single message. While you work, `./check --changed` is
   quicker. Before the pull request run the whole `./check` once more. More in
   [docs/testing.md](docs/testing.md), also on the Safari check and the VM check that are not part
   of `./check`.
5. Commit in small steps, each one complete and passing. The first line says what changes for the
   user or the code, the lines below say why. The last line is `Contribution-Grant: yes`
   ([licence of contributions](#licence-of-contributions)).
6. Open a pull request. Say what you changed, how you checked it and what you could not check
   (for example on the device: touch, brightness, load).

Contributions written with the help of an AI assistant are welcome, as the project itself is made
that way. You have to understand what you send, you answer for it like for any other change, and
`./check` has to pass.

## Licence of contributions

Aludra is licensed under the GNU General Public License, version 3 or later
([`LICENSE`](LICENSE)). By sending a contribution you agree to two things:

1. Your contribution is published under the same licence, with the notice in [`NOTICE`](NOTICE).
2. In addition, you grant the copyright holder named in [`NOTICE`](NOTICE) a non-exclusive,
   perpetual, irrevocable, worldwide and royalty-free right to use, change and distribute your
   contribution and to license it to others, under other licence terms as well, commercial ones
   included. This covers any patent claims of yours that your contribution would otherwise infringe.
   You keep your copyright and may do with your contribution whatever you like.

You confirm this, and that the contribution is yours to give, with a line of its own at the end
of every commit message (`git commit --trailer "Contribution-Grant: yes"` writes it):

```text
Contribution-Grant: yes
```

It means: "This contribution is mine to give, and I agree to the licence of contributions in
CONTRIBUTING.md, both points." The pull request template asks you to tick the same, with a link
to this section. There is no separate agreement to sign and no tool that collects signatures.

A `Signed-off-by:` line is welcome and keeps its usual meaning, the
[Developer Certificate of Origin](https://developercertificate.org/): it says where the
contribution comes from. It is not the grant above, and it does not replace
`Contribution-Grant: yes`.

Third-party material (fonts, pictures, data) needs a licence that allows this, its source in
[`THIRD-PARTY.md`](THIRD-PARTY.md) and an entry in [`REUSE.toml`](REUSE.toml). `./check licences` tells
you when one is missing. It has to be compatible with the GPL-3.0-or-later, or a separate work
that only lies beside the program, like the fonts.

The name "Aludra" and the logo are not licensed with the code
([`TRADEMARKS.md`](TRADEMARKS.md)). A plugin or a fork may say what it is for or based on.
