# Renaming the project

`build/rename-project.py` replaces the name Aludra in every file git tracks and moves the files
and folders that carry it (`git mv`). It is meant for a fork that needs a name of its own
(TRADEMARKS.md) and for a rename of the project itself.

```sh
build/rename-project.py --name Newname              # dry run: report only
build/rename-project.py --name Newname --apply      # move the files, write them
./check                                             # then the checks, as for any change
```

The new name is 2 to 11 ASCII letters or digits, starting with a letter: the photo volume
carries it in capitals, and FAT allows 11. It must not contain the old name or a name of an
earlier state (Fotos, Fotorahmen, Fotablet, Frintern), which the migration and restore code
still recognize, and it must not be a word that stands in paths and commands already (root,
data, system, ssh and a few more). If the new name stands in the tree already, the report says
where: a later rename could not tell those places from the renamed ones.

## Before and after a run

`--apply` works only on a clean checkout: with changes to tracked files not committed it stops
before writing anything, so that `git reset --hard` can undo the whole rename. `--force` skips
that check, and then there is no simple way back. The root has to be the top of the checkout.

The tool plans everything first. If a target path exists already, or a folder on the way to a
target exists as a file or a link, nothing is written. A link is moved as a link but never read
or written through, and no file whose real place lies outside the tree is touched. If a run
stops halfway all the same, the tool says so: `git reset --hard` restores the checkout.

After writing, the tool runs `ruff format` over the rewritten Python files and lists the
Python lines that ruff still finds too long (E501, typically a string or a comment that grew by
the longer name). Nothing else is checked for length, so run `./check` afterwards. `--apply`
exits with 1 while such a line or a place of the old name in an unusual spelling (`ALudra`) is
left, and a second run changes nothing.

## What it replaces

The spellings `Aludra`, `ALUDRA` and `aludra`, also inside longer names: texts in all six
languages, the website, the docs, units, paths such as `/srv/aludra`, `aludra.local`, scripts
such as `aludra-backup`, variables such as `ALUDRA_TEST`, the Python package `aludra_migrate`,
Docker images, the repository URL, NOTICE and REUSE.toml. Any other mix of capitals is left
and reported.

## What it keeps, and why

Every exception is listed in `build/rename_rules.py` with its reason, and the report names
every kept place with file and line:

- the tool, its tests and this page, which have to name the old name
- any file that holds the line `rename-project: keep this file`, such as records of the history
  of the names
- the private working notes, unless `--with-internal` is given
- binary files, `node_modules/`, `out/`, `.workdir/`, checksums in `package-lock.json`, and the
  reference QR symbols of the service tests, which encode their text
- names an installed tablet carries where an update does not reach: the RAUC compatible
  `aludra-baytrail`, `/boot/grub/aludra.cfg` that the GRUB on the EFI partition loads, and the
  grubenv variable `ALUDRA_STICK`
- the two labels, unless `--rename-labels` is given
- `.gitignore` keeps the pattern of the old name beside the new one: an own
  `card-template/aludra-wifi.txt` holds a Wi-Fi password and has to stay ignored

## The labels

The photo volume of the stick is called `ALUDRA` (FAT or exFAT label and GPT name), and the
system partition of the sealed system has the ext4 label `aludra`. Sticks, cards and tablets
made before a rename keep their labels. With `--rename-labels` the images and `write-stick.sh`
write the new labels, and the places that recognize a volume name the new label in front of
the old ones (`NEWNAME|ALUDRA|FOTOS`). The tool warns on such a run and lists every line where
a label changed.

The other direction is not covered: an `aludra-backup` installed on a tablet before the rename
looks only for `ALUDRA` and `FOTOS` and does not find a stick with the new label, and
`write-stick.sh` after the rename refuses a stick head built before it. The tests of the old
labels (photo mount, backup tool, old sticks) then test the new label and `FOTOS`: add a case
for `ALUDRA` by hand. The sentences about the history of the volume in `docs/updates.md` and
`docs/getting-started.md` need new words by hand as well.

## What the report lists for you

- **Ambiguous grammar.** The tool replaces the name and leaves the words around it. French
  elides before a vowel (`d’Aludra`, `qu’Aludra`), Italian writes `ad Aludra`, English `an
  Aludra`, German glues endings on. Sentences about an earlier rename ("renamed to Aludra")
  would claim the new name was given back then. These lines are listed. Words that agree with
  the name (masculine today: connecté, aggiornato, conectado) are not found by the tool: read
  the texts of fr, it, es and ar once.
- **Names known out there.** The data area (`/srv/aludra`, `/etc/aludra`), the users, the
  files on sticks (`aludra-install.txt`, `aludra-wifi.txt`, `aludra-backup/`), the address
  `aludra.local` and the UEFI boot entries `Aludra` and `Aludra Stick` change in the source,
  but installed tablets, sticks and phones know the old ones. A release under the new name
  needs a migration step for them, as `migration/` did for the name before. For the boot
  entries: add the old name to `OLD_ENTRY` in `aludra-install`, so that a new installation
  removes the old entries.
- **Manual work.** Texts in pictures and videos cannot be changed by the tool: the logo
  (lettering, and the star Aludra it shows), screenshots in `docs/images`, pictures and videos
  of the website. Also outside the files: the repository on GitHub, domains, the update
  source, a legal look at NOTICE and TRADEMARKS.md, and untracked files such as an own
  `card-template/aludra-wifi.txt`, which keeps its old name until it is renamed by hand.
