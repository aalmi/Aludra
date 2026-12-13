"""The languages of the frame, the question at the first start and the sentences of plugins.

languages.py, the setting `language` and `messages` of a plugin description.
"""

from __future__ import annotations

import unittest

from service.frame_service import context, languages, settings
from service.frame_service.api_v2.settings import accepted
from service.frame_service.plugins.manifest import ManifestError
from service.tests.plugin_support import parsed

MESSAGES = {"place": {"de": "Einen Ort wählen.", "en": "Choose a place.", "ar": "اختر مكانًا."}}


class LanguagesTest(unittest.TestCase):
    """The list of languages and the choice of a text."""

    def test_six_languages_german_first(self) -> None:
        self.assertEqual(languages.codes(), ("de", "en", "es", "it", "fr", "ar"))
        self.assertEqual(languages.source(), "de")
        names = [entry["name"] for entry in languages.shipped()]
        self.assertEqual(
            names, ["Deutsch", "English", "Español", "Italiano", "Français", "العربية"]
        )

    def test_every_language_names_its_forms(self) -> None:
        for entry in languages.shipped():
            self.assertIn(entry["direction"], ("ltr", "rtl"))
            self.assertIn(entry["numbering"], ("latn", "arab"))
            self.assertIn(entry["plural"], languages.PLURAL_FORMS)
            self.assertIn(entry["clock"], ("country", "24"))

    def test_localized_falls_back_to_english_then_german(self) -> None:
        texts = {"de": "Uhr", "en": "Clock"}
        self.assertEqual(languages.localized(texts, "en"), "Clock")
        self.assertEqual(languages.localized(texts, "fr"), "Clock")
        self.assertEqual(languages.localized({"de": "Uhr", "it": "Orologio"}, "fr"), "Uhr")
        self.assertEqual(languages.localized({"it": "Orologio"}, "fr"), "Orologio")


class ChoiceTest(unittest.TestCase):
    """The setting `language` and the question at the first start."""

    def test_only_shipped_languages_are_taken(self) -> None:
        self.assertEqual(settings.checked("language", "ar"), "ar")
        for wrong in ("xx", "DE", "de-DE", "", None):
            with self.assertRaises(ValueError):
                settings.checked("language", wrong)

    def test_asked_until_a_language_is_chosen(self) -> None:
        core = settings.defaults(0)
        self.assertEqual(core["language"], "de")
        self.assertTrue(context.language_of(core)["ask"])
        chosen = accepted({"language": "fr"}, set())
        self.assertEqual(chosen, {"language": "fr", "language_decided": True})
        self.assertFalse(context.language_of({**core, **chosen})["ask"])
        self.assertEqual(len(context.language_of(core)["available"]), 6)


class MessagesTest(unittest.TestCase):
    """A data part names a key. The service gives the sentence in the language of the frame."""

    def test_a_key_gives_the_sentence_of_the_language(self) -> None:
        manifest = parsed(messages=MESSAGES)
        self.assertEqual(manifest.sentence("place", "ar"), "اختر مكانًا.")
        self.assertEqual(manifest.sentence("place", "es"), "Choose a place.")

    def test_a_sentence_that_is_no_key_stays(self) -> None:
        manifest = parsed(messages=MESSAGES)
        self.assertEqual(
            manifest.sentence("Bitte einen Ort wählen.", "en"), "Bitte einen Ort wählen."
        )
        self.assertEqual(parsed().sentence("place", "en"), "place")

    def test_messages_that_do_not_fit_are_refused(self) -> None:
        bad: object
        for bad in ([], {"Place": {"de": "x"}}, {"place": {}}):
            with self.assertRaises(ManifestError, msg=repr(bad)):
                parsed(messages=bad)
