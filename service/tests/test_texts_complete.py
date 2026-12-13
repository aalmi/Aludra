"""Every text in every language, and none in the code (docs/translations.md).

tests/static/texts.py and tests/static/fixed_texts.py, against the project and against small
made-up ones.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from tests.lib.temp import temp_dir
from tests.static import fixed_texts, texts

LANGUAGES = [
    {
        "code": "de",
        "name": "Deutsch",
        "direction": "ltr",
        "numbering": "latn",
        "plural": "one_other",
        "clock": "country",
    },
    {
        "code": "ar",
        "name": "العربية",
        "direction": "rtl",
        "numbering": "arab",
        "plural": "arabic",
        "clock": "24",
    },
]
META = {language["code"]: {key: language[key] for key in texts.META} for language in LANGUAGES}
ARABIC_COUNT = dict.fromkeys(("zero", "one", "two", "few", "many", "other"), "{count} صور")
GERMAN = {
    "title": "Fotos von {name}",
    "count": {"one": "1 Foto", "other": "{count} Fotos"},
    "errors": {"internal": "Das hat nicht geklappt."},
}
ARABIC = {"title": "صور {name}", "count": ARABIC_COUNT, "errors": {"internal": "لم ينجح ذلك."}}


class TextsTest(unittest.TestCase):
    """A small project with a display folder in German and Arabic."""

    def project(self, arabic: dict[str, Any]) -> Path:
        root = temp_dir(self)
        (root / "service/frame_service").mkdir(parents=True)
        (root / texts.LANGUAGES).write_text(json.dumps(LANGUAGES), encoding="utf-8")
        for folder in texts.FOLDERS:
            (root / folder).mkdir(parents=True, exist_ok=True)
            for code, content in (("de", GERMAN), ("ar", arabic)):
                (root / folder / f"{code}.json").write_text(
                    json.dumps({**content, "meta": META[code]}), encoding="utf-8"
                )
        return root

    def test_the_languages_of_the_project_are_complete(self) -> None:
        self.assertEqual(texts.findings(), [])

    def test_a_complete_translation(self) -> None:
        self.assertEqual(texts.findings(self.project(ARABIC)), [])

    def test_a_missing_text(self) -> None:
        found = texts.findings(self.project({**ARABIC, "title": ""}))
        self.assertTrue(any("ar.json.title: no text" in message for message in found), found)

    def test_a_missing_key_and_a_stale_one(self) -> None:
        arabic = {key: value for key, value in ARABIC.items() if key != "title"} | {"old": "x"}
        found = texts.findings(self.project(arabic))
        self.assertTrue(any("ar.json.title: missing" in message for message in found), found)
        self.assertTrue(any("ar.json.old: not in German" in message for message in found), found)

    def test_placeholders_must_agree(self) -> None:
        found = texts.findings(self.project({**ARABIC, "title": "صور {place}"}))
        self.assertTrue(
            any("placeholders ['place'], German has ['name']" in message for message in found),
            found,
        )

    def test_a_declared_choice_of_placeholders(self) -> None:
        root = self.project({**ARABIC, "title": "صور {whole}"})
        choices = root / texts.FOLDERS[0] / texts.CHOICES
        choices.write_text(json.dumps({"title": {"name": ["whole"]}}), encoding="utf-8")
        found = [message for message in texts.findings(root) if texts.FOLDERS[0] in message]
        self.assertEqual(found, [])
        both = self.project({**ARABIC, "title": "صور {name} {whole}"})
        (both / texts.FOLDERS[0] / texts.CHOICES).write_text(choices.read_text(), "utf-8")
        found = texts.findings(both)
        self.assertTrue(any("ar.json.title: placeholders" in message for message in found), found)

    def test_a_choice_for_a_placeholder_german_does_not_name(self) -> None:
        root = self.project(ARABIC)
        choices = root / texts.FOLDERS[0] / texts.CHOICES
        choices.write_text(json.dumps({"title": {"place": ["whole"]}}), encoding="utf-8")
        found = texts.findings(root)
        self.assertTrue(any("placeholders.json.title: no text" in message for message in found))

    def test_a_file_name_in_arabic_stands_in_an_isolate(self) -> None:
        torn = {**ARABIC, "errors": {"internal": "ضع الملف (.raucb) هنا."}}
        found = texts.findings(self.project(torn))
        self.assertTrue(any("“(.raucb)” needs an isolate" in message for message in found), found)
        host = "\u2039" + "المعرّف" + "\u203a" + "-app.example.org"
        mixed = {**ARABIC, "errors": {"internal": "العنوان " + host + "."}}
        found = texts.findings(self.project(mixed))
        self.assertTrue(any(host in message for message in found), found)
        kept = {**ARABIC, "errors": {"internal": "ضع الملف (\u2066.raucb\u2069) و" + "Python."}}
        self.assertEqual(texts.findings(self.project(kept)), [])

    def test_the_variants_of_the_keys_are_the_languages_own(self) -> None:
        where = "ar.json.keyboardVariants"
        self.assertEqual(texts.compare_variants(["اأإ", "وؤ"], where), [])
        self.assertEqual(
            texts.compare_variants(["وؤ", "و"], where),
            [f"{where}: not a list of a key and its variants"],
        )
        self.assertEqual(texts.compare_variants(["eé", "eè"], where), [f"{where}: the key e twice"])

    def test_arabic_needs_six_plural_forms(self) -> None:
        found = texts.findings(
            self.project({**ARABIC, "count": {"one": "صورة", "other": "{count} صور"}})
        )
        self.assertTrue(any("ar.json.count.zero: missing" in message for message in found), found)

    def test_meta_must_agree_with_the_list_of_languages(self) -> None:
        root = self.project(ARABIC)
        path = root / texts.FOLDERS[0] / "ar.json"
        path.write_text(json.dumps({**ARABIC, "meta": META["de"]}), encoding="utf-8")
        found = texts.findings(root)
        self.assertTrue(any("meta is not" in message for message in found), found)

    def test_every_error_code_of_the_service_has_a_sentence(self) -> None:
        root = self.project(ARABIC)
        (root / "service/frame_service/routes.py").write_text(
            'request.send_error_json(404, "gone_away", None)\n', encoding="utf-8"
        )
        found = texts.findings(root)
        self.assertTrue(any("errors.gone_away missing" in message for message in found), found)

    def test_a_plugin_description_in_every_language(self) -> None:
        root = self.project(ARABIC)
        (root / "plugins/clock").mkdir(parents=True)
        described = {"name": {"de": "Uhr", "ar": "ساعة"}, "summary": {"de": "Die Zeit."}}
        (root / "plugins/clock/plugin.json").write_text(json.dumps(described), encoding="utf-8")
        found = texts.findings(root)
        self.assertEqual(found, ["plugins/clock/plugin.json.summary: no text in ar"])


class FixedTextsTest(unittest.TestCase):
    """Texts written in the code."""

    def test_the_project_has_none(self) -> None:
        self.assertEqual(fixed_texts.findings(), [])

    def test_a_text_in_qml_and_in_a_data_part(self) -> None:
        root = temp_dir(self)
        (root / "display/qml/app").mkdir(parents=True)
        (root / "plugins/rain").mkdir(parents=True)
        qml = (
            "Item {\n    // Keine Fotos: a comment\n"
            '    Text { text: "Keine Fotos gefunden" }\n    Text { text: "Aludra" }\n}\n'
        )
        (root / "display/qml/app/Empty.qml").write_text(qml, encoding="utf-8")
        (root / "plugins/rain/source.py").write_text(
            'SETUP_PLACE = "Bitte einen Ort wählen."\nSETUP_KEY = "place"\n', encoding="utf-8"
        )
        found = fixed_texts.findings(root)
        self.assertEqual(len(found), 2, found)
        self.assertIn("display/qml/app/Empty.qml:3: text in the code: Keine Fotos gefunden", found)

    def test_a_marked_line_and_a_text_file_are_left_alone(self) -> None:
        root = temp_dir(self)
        (root / "display/qml/Frame/texts").mkdir(parents=True)
        (root / "display/qml/Frame/Font.qml").write_text(
            'Item { property string a: "für" // fixed text: a font name\n}\n', encoding="utf-8"
        )
        (root / "display/qml/Frame/TextsMore.qml").write_text(
            'Item { property string a: "Keine Fotos" }\n', encoding="utf-8"
        )
        self.assertEqual(fixed_texts.findings(root), [])
