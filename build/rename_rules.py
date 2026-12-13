"""The rules of build/rename-project.py: what keeps the old name, and why.

Every place the tool leaves alone is an entry here, with the reason. Three kinds:

- KEPT_PATHS: files the tool neither reads nor renames, and any file that holds KEEP_MARKER.
- DEVICE_CONTRACT: names an installed tablet carries where an update does not reach. They stay
  whatever the options say: changing them would lock installed tablets out.
- LABELS: the names of two partitions. They stay unless --rename-labels is given.

The two labels are sensitive:

- `ALUDRA` in capitals is the photo volume of the stick: the name of its file system (FAT,
  exFAT) and of its partition in the GPT. build/build.sh and build/sealed.sh write it,
  write-stick.sh formats and checks it, aludra-mount-card finds the card by it (blkid) and
  aludra-backup finds the stick by it (lsblk PARTLABEL).
- `aludra` in small letters is the ext4 label of the system partition of the sealed system
  (build/sealed.sh, mke2fs -L). The photo volume is told apart from it by the capitals.

A stick or card written before a rename keeps its old label, and so does a tablet installed
before it. So with --rename-labels the producers (mkfs, sfdisk, diskutil) get the new name,
while the places that recognize a volume get the new name in front of the old one
(LABEL_COMPAT): `ALUDRA|FOTOS` becomes `NEW|ALUDRA|FOTOS`. FOTOS is the name before ALUDRA
and is recognized the same way already. The tool warns about this on every run that renames
labels, and lists the recognizing places it could not rewrite on its own.

The other direction breaks all the same: an aludra-backup installed on a tablet before the
rename looks only for ALUDRA and FOTOS and does not find a stick with the new label, and
write-stick.sh after the rename refuses a stick head built before it (its partition is ALUDRA).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

OLD = "Aludra"
# Names of earlier states of the project. A new name must not be one of them: migration and
# restore code tells the old states apart by these names (migration/, aludra-backup, FOTOS).
LEGACY = ("fotos", "fotorahmen", "fotablet", "frintern", "frboot", "frroot", "rahmen")
# The photo volume carries the name in capitals: FAT allows 11 letters in a label.
MOST_LETTERS = 11
NAME_FORM = re.compile(r"[A-Za-z][A-Za-z0-9]{1,10}")
# Words that stand in paths, units and commands already: the lowercase name would be lost
# among them (/srv/data, root, ssh), and a second rename could no longer find it.
TAKEN_WORDS = (
    "root",
    "frame",
    "system",
    "data",
    "ssh",
    "local",
    "tmp",
    "boot",
    "etc",
    "efi",
    "card",
    "media",
    "srv",
    "usr",
    "var",
    "home",
    "run",
    "test",
    "service",
    "display",
    "plugin",
    "update",
    "photo",
    "photos",
    "stick",
    "install",
    "backup",
)
# A file that holds this text is left whole: its content and its path. For records of the
# history of the names, which have to keep naming them.
KEEP_MARKER = "rename-project: keep this file"


@dataclass(frozen=True)
class Rule:
    """A pattern that keeps the old name, and why it does."""

    pattern: str
    reason: str


KEPT_PATHS = (
    Rule(".workdir/*", "local working folders, not part of the project"),
    Rule("node_modules/*", "installed by npm ci from package-lock.json, never tracked"),
    Rule("out/*", "built images and bundles, build/run.sh makes them again"),
    Rule("build/rename-project.py", "the tool itself: it names the old name to find it"),
    Rule("build/rename_*.py", "the parts of the tool, for the same reason"),
    Rule("tests/build/test_rename_project*.py", "write the old name into their sample tree"),
    Rule("tests/build/rename_sample.py", "the sample tree of those tests, with the old name"),
    Rule("docs/renaming.md", "says which old names stay, so it has to name them"),
    Rule(
        "service/tests/data/qr_reference_codes.json",
        "reference QR symbols checked against another encoder: a new text needs new symbols",
    ),
)
KEEP_REASON = f"the file says so ({KEEP_MARKER}): history of the names"
# The folder of the private working notes, never published. Renamed only with --with-internal.
PRIVATE = "internal"
PRIVATE_REASON = "private working notes, renamed only with --with-internal"

DEVICE_CONTRACT = (
    Rule(
        r"aludra-baytrail",
        "RAUC compatible: an installed tablet takes only bundles that name its own (pre-install)",
    ),
    Rule(
        r"aludra\.cfg",
        "the GRUB on the EFI partition loads /boot/grub/aludra.cfg from the slot, and an update"
        " does not replace that GRUB (build/grub.sh)",
    ),
    Rule(
        r"ALUDRA_STICK",
        "a variable of grubenv on the EFI partition, which an update does not replace",
    ),
)

LABELS = (
    Rule(r"\bALUDRA\b", "photo volume: FAT label and GPT name on sticks and cards out there"),
    Rule(r"-L aludra(?![\w/-]|\.\w)", "ext4 label of the system partition (build/sealed.sh)"),
    Rule(
        r"\bsda aludra(?![\w/-]|\.\w)",
        "that label in the lsblk samples of tests/system/test_photo_mount.py",
    ),
    Rule(
        r"\b(?:named|partition) `?aludra(?![\w/-]|\.\w)",
        "that label named in a sentence",
    ),
)


def label_compat(upper: str) -> tuple[tuple[str, str], ...]:
    """Return (pattern, replacement) for the places that recognize a photo volume.

    The new name goes in front of the old one, which stays. A second run finds the new name
    already there (the optional group) and writes the same again.
    """
    new = re.escape(upper)
    return (
        (rf"(?:{new}\|)?\bALUDRA\|FOTOS\b", f"{upper}|ALUDRA|FOTOS"),
        (rf"(?:{new} )?\bALUDRA FOTOS\b", f"{upper} ALUDRA FOTOS"),
        (rf"(?:{new}, )?\bALUDRA or FOTOS\b", f"{upper}, ALUDRA or FOTOS"),
    )


# Places that change, but that an installed tablet, a stick or a phone knows by the old name.
# A release with the new name needs a migration step for them (like migration/ for fotorahmen).
DEVICE_WARNINGS = (
    Rule(r"/srv/aludra\b|/etc/aludra\b", "data area and settings of an installed tablet"),
    Rule(r"\baludra\.local\b", "address phones have bookmarked and paired"),
    Rule(r"\baludra-[a-z-]+\.txt\b|aludra-backup/", "files on sticks and cards people have"),
    Rule(r"\buseradd\b.*\baludra\b|\bUser=aludra\b", "users that own files on the data area"),
    Rule(
        r"""-L "?Aludra\b|\} Aludra\b|entr(?:y|ies) named "?Aludra""",
        "UEFI boot entries: an installed tablet keeps its entries Aludra and Aludra Stick. On a"
        " real rename add the old name to OLD_ENTRY in aludra-install, so that they are removed",
    ),
)

# Tests of the old labels: with --rename-labels they test the new label and FOTOS, and the old
# label drops out. Every label line in them is reported, for a case of the old label by hand.
LABEL_COMPAT_TESTS = (
    "tests/system/test_photo_mount.py",
    "tests/system/test_backup_tool.py",
    "tests/build/test_write_stick_old.py",
)
# Sentences about the history of the label. They say "the volume is called ALUDRA, before
# that FOTOS" and are wrong once the label has another name.
LABEL_HISTORY = ("docs/updates.md", "docs/getting-started.md")

# Grammar the tool does not touch but reports: it replaces the name and leaves the words around
# it. The French texts use the typographic apostrophe, so both are matched.
AMBIGUOUS = (
    Rule(
        r"(?:\b(?i:[dlnmst]|qu|dell|all|dall|nell|sull|un|quell))['\u2019]Aludra",
        "elision before the name: right only if the new name starts with a vowel",
    ),
    Rule(r"\b(?:ad|ed|Ad|Ed) Aludra", "Italian ad/ed before a vowel: check for the new name"),
    Rule(r"\b(?:an|An) Aludra", "English article an: right only before a vowel"),
    Rule(r"Aludra[a-zß-ÿ]", "an ending glued to the name (German genitive, plural)"),
    Rule(
        r"(?i)\brenam(?:e|ed|ing)\b[^.]{0,40}\b(?:to|into) `?Aludra|before the rename",
        "history of a rename: the sentence would claim the new name was given back then",
    ),
    Rule(r"(?i)\b(?:star|stern|étoile|stella|estrella|canis)\b.{0,40}Aludra", "the star"),
    Rule(r"(?i)Aludra.{0,40}\b(?:star|stern|canis)\b", "the name explained by the star"),
)

# Lines of lock files that hold checksums and download addresses: never rewritten, a checksum
# could hold the letters by chance, and an address names a package of someone else.
LOCK_LINE = Rule(r'"(?:integrity|resolved)":', "checksum or address in a lock file")
LOCK_FILES = ("package-lock.json",)

# Texts in pictures and videos: the tool cannot change them. Listed for manual work.
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".svg", ".mp4", ".webm", ".mov")

# Follow-ups outside the files of the repository.
FOLLOW_UPS = (
    "Rename the repository on GitHub (aalmi/Aludra) before the new URL in the files works.",
    "Logo: the lettering and the star in branding/ stand for the old name, draw them anew.",
    "Pictures and videos of the website and docs show the old name on screen: record again.",
    "NOTICE, TRADEMARKS.md and REUSE.toml are legal texts: have the new name checked.",
    "Domains, the update source and aludra.local bookmarks of users do not move by themselves.",
    "Untracked files keep the old name (an own card-template/aludra-wifi.txt with its Wi-Fi"
    " password): .gitignore keeps ignoring the old name, rename such a file by hand.",
)


def name_problem(name: str, old: str = OLD) -> str:
    """Return why `name` cannot be the new name, or an empty text if it can."""
    if not NAME_FORM.fullmatch(name):
        return f"use 2 to {MOST_LETTERS} ASCII letters or digits, starting with a letter"
    lower = name.lower()
    if old.lower() in lower:
        return f"the new name must not contain the old one ({old})"
    if any(legacy in lower for legacy in LEGACY):
        return "the new name must not contain a name of an earlier state: " + ", ".join(LEGACY)
    if lower in TAKEN_WORDS:
        return f"{lower} stands in paths and commands already, choose a name of its own"
    return ""
