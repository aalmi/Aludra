"""Every text exists in every language the frame ships, in the same form as in German.

Usage: python3 -m tests.static.texts         (from the project directory)

The languages are those of service/frame_service/languages.json. German is the source. Checked
(docs/translations.md):

- Every part has a file per language: the display (display/qml/Frame/texts), the page for phone
  and computer (remote/page/js/texts), each plugin with texts (plugins/<id>/texts) and the page
  "Über Aludra" (service/frame_service/about).
- Such a file has the keys of the German one and no other, each value of the same kind (text,
  map, list of the same length, plural forms), and every text names the same placeholders
  (`{name}`). Plural forms are those the language needs (`languages.PLURAL_FORMS`). The rows
  and the variants of the keys of the keyboard are the language's own (`keyboardRows`,
  `keyboardVariants`).
- Where the code fills in more than one form of a value, a language may name another of them
  than German: `placeholders.json` beside the files declares them by key, as
  `{"span": {"fromHour": ["from"]}}` ("von 23 bis 3 Uhr" needs the bare hour, "from 11 PM to
  3 AM" the whole one). A text names one of each such set and nothing else.
- `meta` of the display and the page agrees with languages.json.
- Every text of a plugin description (`{"de": ..., "en": ...}` in plugin.json) has every
  language.
- Every error code the service sends has a sentence in the display and on the page.
- In a language written from right to left, a file name or an address that starts with a dot or
  a slash (".raucb", "/usr/share/doc") or joins letters of both directions (an Arabic name
  before "-abfallapp.regioit.de") stands in an isolate (U+2066 ... U+2069) or after a
  left-to-right mark: without it the dot moves to the other end, or the parts change places.
  Values put into a sentence are isolated by `Texts.format` and js/texts.js already.

A key the page and the display both have says the same on both (tests/static/texts_shared.py).

Run by the unit tests (service/tests/test_texts_complete.py). That no visible text is written in
the code is checked by tests/static/fixed_texts.py.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from service.frame_service.languages import PLURAL_FORMS
from tests.static import texts_shared
from tests.static.files import REPO

LANGUAGES = "service/frame_service/languages.json"
FOLDERS = ("display/qml/Frame/texts", "remote/page/js/texts", "service/frame_service/about")
WITH_META = ("display/qml/Frame/texts", "remote/page/js/texts")
# The folders with the texts of an error code: both surfaces show every error by its code.
WITH_ERRORS = WITH_META
PLUGIN_TEXTS = "plugins/*/texts"
PLUGIN_DESCRIPTIONS = "plugins/*/plugin.json"
SERVICE = "service/frame_service"
PLACEHOLDER = re.compile(r"\{(\w+)\}")
# Beside the files of a folder: the placeholders a language may name instead of those of German.
CHOICES = "placeholders.json"
# What `meta` of the display and the page repeats of languages.json.
META = ("direction", "numbering", "plural", "clock")
# The keys of the on-screen keyboard: rows of signs, as many as the language needs.
KEYBOARD = "keyboardRows"
# What a held key offers, each language its own: "eéèêë" is the key e and its variants.
VARIANTS = "keyboardVariants"
CATEGORIES = {"zero", "one", "two", "few", "many", "other"}
# How the service names the code of an error it answers with.
ERROR_CODE = re.compile(
    r"(?:send_error_json|reject)\(\s*[\w.]+,\s*\"([a-z0-9_]+)\"|RefusedError\(\s*\"([a-z0-9_]+)\""
)
# A word (up to a space or an isolate) that the bidirectional algorithm tears apart in a sentence
# from right to left: one with Latin letters that begins with a dot or a slash, or Latin and
# right-to-left letters joined by a dot, slash or hyphen. Fine right after LRI, FSI or LRM.
SET_APART = "\u2066\u2068\u200e"
WORD = re.compile(rf"[^\s{SET_APART}]+")
RIGHT_TO_LEFT = (
    "\u05d0-\u05ea\u0620-\u064a\u066e-\u06d3\u06fa-\u06ff\u0750-\u08ff\ufb50-\ufdff\ufe70-\ufefc"
)
TORN = re.compile(
    rf"^\W*[./].*[A-Za-z]|[{RIGHT_TO_LEFT}].*[-./].*[A-Za-z]|[A-Za-z].*[-./].*[{RIGHT_TO_LEFT}]"
)
# Answers no surface ever shows: refused before the page could run, or the API in the wrong
# hands (`not_paired` makes the page pair, `foreign_*` reach no page of the frame).
NOT_SHOWN = {"not_paired", "foreign_name", "foreign_origin"}
# Where a plugin speaks: the service sends its sentence in the language of the frame already.
PLUGIN_SPOKEN = {"setup", "faulty_plugin"}
# Answers only the page gets: the display never pairs.
PAGE_ONLY = {
    "no_code",
    "no_link",
    "pairing_paused",
    "too_many_devices",
    "too_many_tries",
    "wrong_code",
}
Findings = list[str]


def shipped(root: Path) -> list[dict[str, Any]]:
    """Return the entries of languages.json."""
    entries: list[dict[str, Any]] = json.loads((root / LANGUAGES).read_text(encoding="utf-8"))
    return entries


def is_plural(value: Any) -> bool:
    """Tell plural forms ({"one": ..., "other": ...}) from other maps."""
    return isinstance(value, dict) and "other" in value and set(value) <= CATEGORIES


def placeholders(text: str) -> set[str]:
    """Return the names of the placeholders of a text."""
    return set(PLACEHOLDER.findall(text))


def compare(
    source: Any, other: Any, where: str, forms: tuple[str, ...], choices: Any = None
) -> Findings:
    """Compare a value of a translation with the German one. `forms`: plural forms needed.

    `choices`: what CHOICES declares for this value ({key: ...} for a map, {placeholder:
    [others]} for a text).
    """
    if is_plural(source):
        return compare_plural(source, other, where, forms)
    if isinstance(source, dict):
        return compare_map(source, other, where, forms, choices or {})
    if isinstance(source, list):
        if not isinstance(other, list) or len(other) != len(source):
            return [f"{where}: a list of {len(source)} in German"]
        pairs = enumerate(zip(source, other))
        return [
            found
            for index, (first, second) in pairs
            for found in compare(first, second, f"{where}[{index}]", forms)
        ]
    if isinstance(source, str):
        return compare_text(source, other, where, choices or {})
    return [] if type(source) is type(other) else [f"{where}: of another kind than in German"]


def compare_map(
    source: dict[str, Any],
    other: Any,
    where: str,
    forms: tuple[str, ...],
    choices: dict[str, Any],
) -> Findings:
    """A map: the keys of German, no other, each value compared."""
    if not isinstance(other, dict):
        return [f"{where}: a map in German"]
    if where.endswith(f".{KEYBOARD}"):
        return compare_keyboard(source, other, where)
    found = [f"{where}.{key}: missing" for key in source if key not in other]
    found += [f"{where}.{key}: not in German" for key in other if key not in source]
    for key in source.keys() & other.keys():
        if key == VARIANTS:
            found += compare_variants(other[key], f"{where}.{key}")
            continue
        found += compare(source[key], other[key], f"{where}.{key}", forms, choices.get(key))
    return found


def compare_keyboard(source: dict[str, Any], other: dict[str, Any], where: str) -> Findings:
    """The rows of the keyboard: every layer of German with as many rows, the signs free.

    A language with letters of its own adds the layer `own` (display/qml/Frame/KeyboardLayout).
    """
    found = [f"{where}.{layer}: missing" for layer in source if layer not in other]
    found += [f"{where}.{layer}: not a layer" for layer in other if layer not in [*source, "own"]]
    count = len(next(iter(source.values()), []))
    for layer, rows in other.items():
        texts = isinstance(rows, list) and all(isinstance(row, str) and row for row in rows)
        if not texts or len(rows) != count:
            found.append(f"{where}.{layer}: not {count} rows of keys")
    return found


def compare_variants(other: Any, where: str) -> Findings:
    """The variants of the keys: a list of texts, a key and its variants each, no key twice."""
    entries = (
        [entry for entry in other if isinstance(entry, str)] if isinstance(other, list) else []
    )
    if not entries or len(entries) != len(other) or any(len(entry) <= 1 for entry in entries):
        return [f"{where}: not a list of a key and its variants"]
    keys = [entry[0] for entry in entries]
    return [f"{where}: the key {key} twice" for key in sorted(set(keys)) if keys.count(key) > 1]


def compare_text(source: str, other: Any, where: str, choices: dict[str, list[str]]) -> Findings:
    """A text: there, unless German is empty too, with the placeholders of German.

    Of a placeholder with choices (CHOICES) it names the one of German or one of the others.
    """
    if not isinstance(other, str) or (source != "" and other == ""):
        return [f"{where}: no text"]
    named = placeholders(other)
    sets = [{name, *choices.get(name, [])} for name in placeholders(source)]
    if any(len(named & choice) != 1 for choice in sets) or named - set().union(*sets):
        german = sorted(placeholders(source))
        return [f"{where}: placeholders {sorted(named)}, German has {german}"]
    return []


def choice_findings(name: str, choices: Any, source: Any) -> Findings:
    """What CHOICES declares: texts of German that name each placeholder it gives others for."""
    found = []
    for key, given in choices.items() if isinstance(choices, dict) else []:
        text = source.get(key) if isinstance(source, dict) else None
        if isinstance(text, dict) and not is_plural(text):
            found += choice_findings(f"{name}.{key}", given, text)
            continue
        valid = isinstance(text, str) and isinstance(given, dict)
        alone = set(given) - placeholders(text) if isinstance(text, str) and valid else set()
        if not valid or alone or not all(isinstance(names, list) for names in given.values()):
            found.append(f"{name}.{key}: no text of German with these placeholders")
    return found


def compare_plural(
    source: dict[str, str], other: Any, where: str, forms: tuple[str, ...]
) -> Findings:
    """Plural forms: those of the language, each with no placeholder German does not know."""
    if not is_plural(other):
        return [f"{where}: plural forms in German"]
    found = [f"{where}.{form}: missing" for form in forms if form not in other]
    found += [f"{where}.{form}: not a form of the language" for form in other if form not in forms]
    known = set().union(*(placeholders(text) for text in source.values())) | {"count"}
    named = set().union(*(placeholders(text) for text in other.values() if isinstance(text, str)))
    if named - known:
        found.append(f"{where}: placeholders {sorted(named - known)} German does not have")
    if (known - {"count"}) - named:
        found.append(f"{where}: lacks the placeholders {sorted((known - {'count'}) - named)}")
    return found


def read(path: Path) -> Any:
    """Return the content of a JSON file."""
    return json.loads(path.read_text(encoding="utf-8"))


def folder_findings(root: Path, folder: Path, languages: list[dict[str, Any]]) -> Findings:
    """Compare every language of one folder with its German file."""
    name = folder.relative_to(root).as_posix()
    source_file = folder / f"{languages[0]['code']}.json"
    if not source_file.is_file():
        return [f"{name}: no German file"]
    source = read(source_file)
    choices = read(folder / CHOICES) if (folder / CHOICES).is_file() else {}
    found = choice_findings(f"{name}/{CHOICES}", choices, source)
    for language in languages:
        path = folder / f"{language['code']}.json"
        if not path.is_file():
            found.append(f"{name}/{path.name}: missing")
            continue
        texts = read(path)
        forms = PLURAL_FORMS[language["plural"]]
        found += compare(source, texts, f"{name}/{path.name}", forms, choices)
        if name in WITH_META:
            wanted = {key: language[key] for key in META}
            if texts.get("meta") != wanted:
                found.append(f"{name}/{path.name}: meta is not {wanted}")
    known = {f"{language['code']}.json" for language in languages} | {CHOICES}
    found += [
        f"{name}/{path.name}: no language of languages.json"
        for path in sorted(folder.glob("*.json"))
        if path.name not in known
    ]
    return found


def described_texts(value: Any, where: str) -> list[tuple[str, dict[str, Any]]]:
    """Every per-language text of a plugin description: an object that has a German text."""
    if isinstance(value, dict):
        if isinstance(value.get("de"), str):
            return [(where, value)]
        return [
            found
            for key, item in value.items()
            for found in described_texts(item, f"{where}.{key}")
        ]
    if isinstance(value, list):
        return [
            found
            for index, item in enumerate(value)
            for found in described_texts(item, f"{where}[{index}]")
        ]
    return []


def description_findings(root: Path, codes: list[str]) -> Findings:
    """Every text of every plugin description in every language, with German placeholders."""
    found = []
    for path in sorted(root.glob(PLUGIN_DESCRIPTIONS)):
        name = path.relative_to(root).as_posix()
        for where, texts in described_texts(read(path), name):
            missing = [
                code for code in codes if not isinstance(texts.get(code), str) or not texts[code]
            ]
            found += [f"{where}: no text in {', '.join(missing)}"] if missing else []
            german = placeholders(texts["de"])
            found += [
                f"{where}.{code}: placeholders differ from German"
                for code in codes
                if isinstance(texts.get(code), str) and placeholders(texts[code]) != german
            ]
    return found


def error_codes(root: Path) -> set[str]:
    """The codes of the errors the service answers with."""
    codes = set()
    for path in (root / SERVICE).rglob("*.py"):
        for match in ERROR_CODE.finditer(path.read_text(encoding="utf-8")):
            codes.add(match.group(1) or match.group(2))
    return codes - NOT_SHOWN - PLUGIN_SPOKEN


def error_findings(root: Path) -> Findings:
    """A sentence for every error code of the service, in German (the rest: `compare`)."""
    codes = error_codes(root)
    found = []
    for folder in WITH_ERRORS:
        errors = read(root / folder / "de.json").get("errors", {})
        wanted = codes - PAGE_ONLY if folder.startswith("display/") else codes
        found += [
            f"{folder}/de.json: errors.{code} missing (the service sends it)"
            for code in sorted(wanted - set(errors))
        ]
    return found


def strings(value: Any) -> list[str]:
    """Every text in a value of a text file."""
    if isinstance(value, str):
        return [value]
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else []
    return [text for item in items for text in strings(item)]


def torn(text: str) -> list[str]:
    """The words of a text that would be torn apart (TORN) and are not set apart."""
    return [
        word.group()
        for word in WORD.finditer(text)
        if TORN.search(word.group())
        and (word.start() == 0 or text[word.start() - 1] not in SET_APART)
    ]


def torn_findings(root: Path, folders: list[Path], languages: list[dict[str, Any]]) -> Findings:
    """Words of the languages from right to left that the reading order would tear apart."""
    found = []
    for code in [entry["code"] for entry in languages if entry["direction"] == "rtl"]:
        texts = [
            (path.relative_to(root).as_posix(), read(path))
            for path in [folder / f"{code}.json" for folder in folders]
            if path.is_file()
        ]
        texts += [
            (path.relative_to(root).as_posix(), [texts.get(code) for _, texts in described])
            for path in sorted(root.glob(PLUGIN_DESCRIPTIONS))
            for described in [described_texts(read(path), "")]
        ]
        found += [
            f"{name}: “{word}” needs an isolate (U+2066 ... U+2069) in {code}"
            for name, content in texts
            for text in strings(content)
            for word in torn(text)
        ]
    return found


def findings(root: Path = REPO) -> Findings:
    """Return what is missing or differs. Empty if every language is complete."""
    languages = shipped(root)
    folders = [root / folder for folder in FOLDERS] + sorted(root.glob(PLUGIN_TEXTS))
    found = [message for folder in folders for message in folder_findings(root, folder, languages)]
    found += description_findings(root, [language["code"] for language in languages])
    found += torn_findings(root, folders, languages)
    found += texts_shared.unexplained(root)
    return found + error_findings(root)


def main() -> int:
    """Print the findings. Exit status 1 if there are any."""
    found = findings()
    print("\n".join(found) if found else "texts: every language is complete")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
