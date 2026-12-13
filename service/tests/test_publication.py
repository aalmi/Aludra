"""The documents a visitor reads first: links that work, one place for each placeholder.

The placeholders themselves and the check before publishing are in tests/static/release.py.
"""

from __future__ import annotations

import re
import unittest

from tests.static import release
from tests.static.files import REPO, project_files

FRONT_DOCUMENTS = (
    "README.md",
    "README.de.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
)
# A Markdown link or picture: [text](target) or ![text](target), the target without its #part.
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s#]*)(?:#[^)]*)?\)")
# A Markdown picture alone.
PICTURE = re.compile(r"!\[[^\]]*\]\(([^)\s#]*)\)")
# Links that point at GitHub's pages of the repository, not at a file.
GITHUB_PAGES = ("../../security/advisories/new",)


def notice_of(name: str, address: str) -> str:
    """Return a NOTICE as it is published: the holder, the address if any, the licence."""
    end = f" ({address})" if address else ""
    line = f"Copyright (C) 2026 {name} and the Aludra authors{end}"
    return f"{line}\n\nAludra is free software under the {release.LICENCE_NAME}.\n"


class FrontDocumentsTest(unittest.TestCase):
    """README, SECURITY, CONTRIBUTING and the code of conduct exist and link to what exists."""

    def test_documents_exist(self) -> None:
        missing = [name for name in FRONT_DOCUMENTS if not (REPO / name).is_file()]
        self.assertEqual(missing, [])

    def test_relative_links_reach_a_file(self) -> None:
        broken = []
        pages = sorted(f"docs/{path.name}" for path in (REPO / "docs").glob("*.md"))
        for name in (*FRONT_DOCUMENTS, *pages):
            for target in LINK.findall((REPO / name).read_text(encoding="utf-8")):
                local = target and "://" not in target and target not in GITHUB_PAGES
                if local and not (REPO / name).parent.joinpath(target).exists():
                    broken.append(f"{name}: {target}")
        self.assertEqual(broken, [])

    def test_both_readmes_say_the_same(self) -> None:
        # Not a translation check: the same sections, commands, tables, pictures and links, so
        # that a change to one that is missing in the other shows. The pictures are counted
        # only: the German README shows the German ones.
        def shape(name: str) -> dict[str, object]:
            text = (REPO / name).read_text(encoding="utf-8")
            other = {"README.md": "README.de.md", "README.de.md": "README.md"}[name]
            pictures = PICTURE.findall(text)
            return {
                "sections": len(re.findall(r"^## ", text, re.M)),
                "code blocks": len(re.findall(r"^```", text, re.M)),
                "table rows": len(re.findall(r"^\|", text, re.M)),
                "pictures": len(pictures),
                "links": {
                    target
                    for target in LINK.findall(text)
                    if target not in (name, other, *pictures)
                },
            }

        self.assertEqual(shape("README.md"), shape("README.de.md"))

    def test_each_placeholder_stands_in_one_place(self) -> None:
        # bytes: pictures and fonts are searched too, a marker is plain ASCII
        texts = {name: (REPO / name).read_bytes() for name in project_files()}
        for marker, home in release.PLACEHOLDERS.items():
            found = [name for name, text in texts.items() if marker.encode() in text]
            copies = set(release.GENERATED.get(home, ()))
            elsewhere = set(found) - {home, *copies, *release.NAMING_THE_MARKERS}
            self.assertEqual(sorted(elsewhere), [], marker)


class NoticeTest(unittest.TestCase):
    """NOTICE names the holder of the rights and the licence. LICENSE is the GPL, version 3."""

    def test_the_holder_with_the_address_of_the_project_if_any_then_the_notice(self) -> None:
        lines = (REPO / "NOTICE").read_text(encoding="utf-8").splitlines()
        found = release.COPYRIGHT_LINE.match(lines[0])
        self.assertIsNotNone(found, lines[0])
        if found and found.group(2):
            self.assertEqual(found.group(2), release.project_url(), "one address of the project")
        rest = "\n".join(lines[1:])
        for words in (release.LICENCE_NAME, "WITHOUT ANY WARRANTY", "TRADEMARKS.md"):
            self.assertIn(words, rest)

    def test_licence_is_the_gpl_version_3(self) -> None:
        licence = (REPO / "LICENSE").read_text(encoding="utf-8")
        self.assertEqual(
            licence, (REPO / "LICENSES/GPL-3.0-or-later.txt").read_text(encoding="utf-8")
        )
        self.assertTrue(licence.startswith("GNU GENERAL PUBLIC LICENSE\nVersion 3, 29 June 2007\n"))
        self.assertFalse((REPO / "LICENSES/PolyForm-Noncommercial-1.0.0.txt").exists())

    def test_the_whole_project_is_under_one_licence(self) -> None:
        reuse = (REPO / "REUSE.toml").read_text(encoding="utf-8")
        first = reuse.split("[[annotations]]")[1]
        self.assertIn('path = "**"', first)
        self.assertIn('SPDX-License-Identifier = "GPL-3.0-or-later"', first)
        self.assertNotIn("PolyForm", reuse)


class ReleaseCheckTest(unittest.TestCase):
    """`./check --release` fails while a placeholder is open and passes once all are filled."""

    def test_every_open_placeholder_of_the_project_is_reported(self) -> None:
        files = project_files()
        reported = {m.split(":")[0] for m in release.check_release(files) if "placeholder" in m}
        required = release.required_placeholders()
        holding = {
            name
            for name in set(files) - set(release.NAMING_THE_MARKERS)
            if any(marker.encode() in (REPO / name).read_bytes() for marker in required)
        }
        self.assertEqual(reported, holding)

    def test_the_legal_notice_of_the_website_counts_only_once_it_is_published(self) -> None:
        texts = {release.SITE: b'"name": "PLACEHOLDER-IMPRINT-NAME"'}
        unpublished = release.required_placeholders(website_published=False)
        published = release.required_placeholders(website_published=True)
        self.assertEqual(release.open_placeholders(texts, unpublished), [])
        self.assertEqual(len(release.open_placeholders(texts, published)), 1)
        self.assertEqual(sorted(published), sorted(release.PLACEHOLDERS))
        self.assertIn("PLACEHOLDER-LICENSOR-NAME", unpublished)
        self.assertIn("PLACEHOLDER-PROJECT-ADDRESS", unpublished)

    def test_filled_values_pass(self) -> None:
        address = "https://example.org/aludra"
        texts = {"SECURITY.md": b"mail to frame@example.org", "NOTICE": b"x"}
        self.assertEqual(release.open_placeholders(texts), [])
        self.assertEqual(
            release.notice_problems(notice_of("Erika Mustermann", address), address), []
        )

    def test_a_placeholder_anywhere_is_reported(self) -> None:
        texts = {"docs/a.md": b"see PLACEHOLDER-LICENSOR-NAME", "tests/static/release.py": b""}
        found = release.open_placeholders(texts)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("docs/a.md: PLACEHOLDER-LICENSOR-NAME"), found)

    def test_notice_without_address_or_with_another_one_is_reported(self) -> None:
        address = "https://example.org/aludra"
        for notice in (
            notice_of("Erika Mustermann", ""),
            notice_of("Erika Mustermann", "https://example.org/other"),
            f"Copyright Erika Mustermann ({address})\n\n{release.LICENCE_NAME}\n",
            notice_of("Erika Mustermann", address).split("\n")[0],
        ):
            self.assertEqual(len(release.notice_problems(notice, address)), 1, notice)

    def test_the_working_notes_and_every_pointer_into_them_are_reported(self) -> None:
        texts = {
            "internal/PLAN.md": b"notes",
            "docs/architecture.md": b"see internal/PLAN.md",
            "README.md": b"nothing internal",
            "tests/static/release.py": b'INTERNAL = "internal/"',
        }
        found = release.internal_notes(texts)
        self.assertEqual(len(found), 2, found)
        self.assertTrue(found[0].startswith("internal/: still there"), found)
        self.assertTrue(found[1].startswith("docs/architecture.md: points into internal/"), found)

    def test_every_decision_named_by_its_number_is_reported(self) -> None:
        texts = {
            "docs/a.md": b"Entscheidung 0042 and mode 0640 and 0.0005",
            "docs/b.md": b"see decision 0010 and docs/entscheidungen/0010-pairing.md",
            "docs/c.md": b"a fixed PIN (`0005`), version 10005, built (2026) and (1039)",
            "docs/d.md": b"like the project (0039) and (0012, 0013)",
        }
        found = release.decisions_named(texts)
        self.assertEqual(
            found,
            [
                "docs/a.md: names decision 0042, which is not published",
                "docs/b.md: names decision 0010, which is not published",
                "docs/d.md: names decision 0012, which is not published",
                "docs/d.md: names decision 0039, which is not published",
            ],
        )

    def test_a_document_that_is_not_in_the_tree_is_reported(self) -> None:
        texts = {
            "docs/architecture.md": b"see docs/plugins.md, docs/images/ and CONTRIBUTING.md",
            "docs/plugins.md": b"",
            "docs/images/home.webp": b"",
            "CONTRIBUTING.md": b"",
            "service/README.md": b"docs/GESTALTUNG.md, section 4, and NOTES.md",
            "plugins/rain/README.md": b"<https://brightsky.dev/docs/> and example.org/docs/x",
        }
        self.assertEqual(
            release.stale_documents(texts),
            [
                "service/README.md: names NOTES.md, which is not in the tree",
                "service/README.md: names docs/GESTALTUNG.md, which is not in the tree",
            ],
        )

    def test_a_stage_of_the_plan_is_reported(self) -> None:
        texts = {
            "docs/A.md": b"Erg\xc3\xa4nzt in Phase 2 (siehe Projektplan)",
            "service/README.md": b"a week without anything unusual (project plan, phase 2)",
            "docs/B.md": b"Welle 3 der Plugins",
            "docs/C.md": b"Mondphase 2, next_phase(after, 180), Fahrplaene der Bahn",
        }
        found = release.internal_notes(texts)
        self.assertEqual(
            [message.split(":")[0] for message in found],
            ["docs/A.md", "docs/B.md", "service/README.md"],
        )

    def test_without_the_working_notes_nothing_is_reported(self) -> None:
        self.assertEqual(release.internal_notes({"README.md": b"docs/ is public"}), [])

    def test_the_working_notes_stop_a_release_of_this_copy(self) -> None:
        files = project_files()
        reported = release.check_release(files)
        notes_here = any(name.startswith(release.INTERNAL) for name in files)
        reported_here = any(m.startswith(f"{release.INTERNAL}:") for m in reported)
        self.assertEqual(reported_here, notes_here, reported)

    def test_the_placeholder_address_is_no_address_to_publish(self) -> None:
        address = "https://PLACEHOLDER-PROJECT-ADDRESS.invalid"
        problems = release.notice_problems(notice_of("Erika Mustermann", address), address)
        self.assertEqual(len(problems), 1, problems)

    def test_no_file_of_the_project_points_into_the_working_notes(self) -> None:
        # Kept true on every run, so that the tree of build/publish-tree.sh passes this part.
        texts = {name: (REPO / name).read_bytes() for name in project_files()}
        kinds = ("points into", "plan of the notes", "names decision", "not in the tree")
        pointers = [m for m in release.internal_notes(texts) if any(k in m for k in kinds)]
        self.assertEqual(pointers, [])
