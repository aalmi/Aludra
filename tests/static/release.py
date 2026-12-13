"""The values that are filled in only when the project is published, and the check for them.

Until then each value is a placeholder that stands in exactly one file, its home
(service/tests/test_publication.py makes sure of it). Files generated from a home carry the
placeholder too: the pages of the website take the address of the project from
`frame_kit/identity.py`, and name, address and e-mail of their legal notice and privacy notice
from `website/src/site.json` (website/tools/build.py, service/tests/test_website.py keeps them
fresh).

`./check --release` runs `check_release`. It fails as long as a placeholder is open, so that
nothing is published with one (those of the legal notice only once the website is published, see
`WEBSITE_PUBLISHED`), as long as the working notes are still there or a file points
into them, names a decision by its number or a document that is not in the tree, or names a
stage of the plan in the notes ("Phase 3", "Welle 2", "project plan"), and unless the repository
is the fresh one of `build/publish-tree.sh` (tests/static/history.py).
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

from tests.static.files import REPO
from tests.static.history import history_problems

IDENTITY = "service/frame_service/kit/frame_kit/identity.py"
NOTICE = "NOTICE"
SITE = "website/src/site.json"
# Marker -> its home, the one file where the value is set.
PLACEHOLDERS = {
    "PLACEHOLDER-LICENSOR-NAME": NOTICE,
    "PLACEHOLDER-PROJECT-ADDRESS": IDENTITY,
    "PLACEHOLDER-IMPRINT-NAME": SITE,
    "PLACEHOLDER-IMPRINT-ADDRESS": SITE,
    "PLACEHOLDER-IMPRINT-EMAIL": SITE,
}
# The project starts without a website: .github/workflows/pages.yml runs only by hand, and the
# legal notice and privacy notice of the website are filled in only together with it. Until then
# the markers of website/src/site.json do not keep the project from being published. The one switch:
# set it to True when the website is to be published (and add the push trigger of pages.yml again).
WEBSITE_PUBLISHED = False
WEBSITE_PLACEHOLDERS = frozenset(marker for marker, home in PLACEHOLDERS.items() if home == SITE)
# The languages of the website (website/src/site.json, `languages`).
LANGUAGES = ("de", "en", "es", "it", "fr", "ar")
LEGAL_PAGES = tuple(
    f"website/{lang}/{page}.html" for lang in LANGUAGES for page in ("imprint", "privacy")
)
# Home -> the files website/tools/build.py writes from it, which carry its placeholders too.
GENERATED = {
    IDENTITY: (
        "website/index.html",
        "website/404.html",
        *(f"website/{lang}/index.html" for lang in LANGUAGES),
        *LEGAL_PAGES,
    ),
    SITE: LEGAL_PAGES,
}
# Files that name the markers to look for them.
NAMING_THE_MARKERS = (
    "tests/static/release.py",
    "service/tests/test_publication.py",
    "service/tests/test_kit_identity.py",
)
# Working notes that are removed before publishing, and the files that name the folder for that.
INTERNAL = "internal/"
NAMING_THE_INTERNAL = (
    "build/publish-tree.sh",
    "tests/build/test_publish_tree.py",
    "tests/static/release.py",
    "service/tests/test_publication.py",
)
# A reference to a decision by its number, in the words the documents and comments use for it,
# or the bare number in brackets, as in "(0039)". Decision numbers start with 00, a year does not.
# The decisions stay in the working notes, so no published file may name one.
DECISION_REFERENCE = re.compile(
    rb"(?:Entscheidung(?:en)?|[Dd]ecisions?|entscheidungen/) ?`?(\d{4})|\((00\d\d)[,)]"
)
# A document named in a text: a file name in capitals (`NOTES.md`) or a path below docs/. Not
# right behind `/`, `.` or a letter, so that addresses of other sites do not count.
DOCUMENT_REFERENCE = re.compile(rb"(?<![\w./-])(?:[A-Z][A-Z0-9_-]{2,}\.md|docs/[\w./-]*[\w/])")
# Files that name decisions, plan words or documents that are not there as data for their checks.
NAMING_FOR_THEIR_CHECKS = ("tests/static/release.py", "service/tests/test_publication.py")
NAMING_OLD_DOCUMENTS = (
    *NAMING_FOR_THEIR_CHECKS,
    "tests/build/test_publish_tree.py",
    "rootfs/usr/local/share/aludra/fonts/Inter-LICENSE.txt",
    "website/assets/font/Inter-LICENSE.txt",
)
# Words that point into the plan in the notes: its stages, its waves of plugins and its name
# ("Fahrplan" is left out: it is an ordinary word in the news of a test).
PLAN_WORDS = re.compile(rb"\b(?:[Pp]hases? ?\d|Wellen? \d|Projektplan|[Pp]roject plan)")
NAMING_THE_PLAN_WORDS = NAMING_FOR_THEIR_CHECKS
# The first line of NOTICE: who holds the rights. Until the project is published
# it may leave out the address of the project. When published it has it. Below it stands the
# notice the licence suggests for every program (LICENSE, "How to Apply These Terms").
COPYRIGHT_LINE = re.compile(
    r"^Copyright \(C\) \d{4} (\S.*?\S) and the Aludra authors(?: \((https://\S+)\))?$"
)
LICENCE_NAME = "GNU General Public License"
PUBLISHED_ADDRESS = re.compile(r"^https://[a-z0-9.-]+/[A-Za-z0-9._/-]+$")


def project_url(root: Path = REPO) -> str:
    """Return `PROJECT_URL` of the identity below `root`, loaded from its file."""
    spec = importlib.util.spec_from_file_location("identity", root / IDENTITY)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {root / IDENTITY}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module.PROJECT_URL)


def required_placeholders(website_published: bool = WEBSITE_PUBLISHED) -> list[str]:
    """Return the markers that keep the project from being published.

    Those of the legal notice of the website only while the website is published.
    """
    return [
        marker for marker in PLACEHOLDERS if website_published or marker not in WEBSITE_PLACEHOLDERS
    ]


def open_placeholders(texts: dict[str, bytes], markers: list[str] | None = None) -> list[str]:
    """Return a message for every file that still holds one of the markers (the required ones)."""
    return [
        f"{name}: {marker} is still a placeholder (its home is {PLACEHOLDERS[marker]})"
        for name, text in sorted(texts.items())
        if name not in NAMING_THE_MARKERS
        for marker in (required_placeholders() if markers is None else markers)
        if marker.encode() in text
    ]


def internal_notes(texts: dict[str, bytes]) -> list[str]:
    """Return a message while the working notes are there or a file points into them."""
    notes = [name for name in texts if name.startswith(INTERNAL)]
    problems = [f"{INTERNAL}: still there, but it stays in the private copy"] if notes else []
    published = {name: text for name, text in texts.items() if name not in notes}
    return (
        problems
        + [
            f"{name}: points into {INTERNAL}, which is not published"
            for name, text in sorted(published.items())
            if name not in NAMING_THE_INTERNAL and INTERNAL.encode() in text
        ]
        + decisions_named(published)
        + plan_references(published)
        + stale_documents(published)
    )


def plan_references(published: dict[str, bytes]) -> list[str]:
    """Return a message for every file that names a stage of the plan in the working notes.

    Without the notes such a word tells a reader nothing. The text has to say what was done.
    """
    return [
        f"{name}: names the plan of the notes ({found.group().decode()}), which is not published"
        for name, text in sorted(published.items())
        if name not in NAMING_THE_PLAN_WORDS and (found := PLAN_WORDS.search(text))
    ]


def decisions_named(published: dict[str, bytes]) -> list[str]:
    """Return a message for every reference to a decision by its number."""
    problems = []
    for name, text in sorted(published.items()):
        if name in NAMING_FOR_THEIR_CHECKS:
            continue
        found = DECISION_REFERENCE.finditer(text)
        named = sorted({(match[1] or match[2]).decode() for match in found})
        problems += [f"{name}: names decision {number}, which is not published" for number in named]
    return problems


def stale_documents(published: dict[str, bytes]) -> list[str]:
    """Return a message for every document a published text names that is not in the tree."""
    there = set(published) | {
        str(Path(name).parents[index])
        for name in published
        for index in range(len(Path(name).parents) - 1)
    }
    names = {name.rsplit("/", 1)[-1] for name in published}
    problems = []
    for name, text in sorted(published.items()):
        if name in NAMING_OLD_DOCUMENTS:
            continue
        for found in sorted({match.decode() for match in DOCUMENT_REFERENCE.findall(text)}):
            known = found.rstrip("/") in there if "/" in found else found in names
            if not known:
                problems.append(f"{name}: names {found}, which is not in the tree")
    return problems


def notice_problems(notice: str, address: str) -> list[str]:
    """Return what keeps NOTICE and the address of the project from being published."""
    problems = []
    if not PUBLISHED_ADDRESS.match(address):
        problems.append(f"{IDENTITY}: PROJECT_URL is not the address of a repository: {address}")
    first, _, rest = notice.strip().partition("\n")
    found = COPYRIGHT_LINE.match(first)
    if found is None or LICENCE_NAME not in rest:
        line = "Copyright (C) <year> <name> and the Aludra authors (<url>)"
        problems.append(f"{NOTICE}: not the line `{line}` with the notice of the licence below")
    elif found.group(2) != address:
        problems.append(
            f"{NOTICE}: its first line has to end in ({address}), the project's address"
        )
    return problems


def check_release(files: list[str]) -> list[str]:
    """Return everything that has to be done before the project may be published."""
    texts = {name: (REPO / name).read_bytes() for name in files}
    notice = (REPO / NOTICE).read_text(encoding="utf-8")
    problems = open_placeholders(texts) + internal_notes(texts)
    return problems + notice_problems(notice, project_url()) + history_problems()
