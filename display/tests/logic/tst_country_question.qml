import QtQuick
import Frame
import ".."

// The question about the country at the first start: after the language, with the suggestion of
// the service chosen beforehand, "Anderes Land" to the full list in the settings, and gone when
// the service no longer asks.
Harness {
    id: harness

    SettingsTestCase {
        name: "CountryQuestion"
        harness: harness

        readonly property var question: harness.countryQuestion
        readonly property var box: question.box

        // France is offered (the test plugin `abroad`, off), the suggestion of German is Germany.
        function asking(extra: var): var {
            return Object.assign({
                "only": ["clock", "abroad"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    }
                },
                "state": {
                    "context": {
                        "country_ask": true
                    }
                }
            }, extra ?? {});
        }

        function choice(code: string): var {
            return findChild(box, "country:" + code);
        }

        function startAsked(extra: var) {
            start(asking(extra));
            tryVerify(() => question.visible && box.opacity === 1, 10000);
            arranged();
        }

        // The next scenario asks anew: the box loads its lists again.
        function cleanup() {
            stage.settingsOpen = false;
            start({});
            question.answered = false;
        }

        function test_no_question_unless_the_service_asks() {
            start({});
            wait(200);
            verify(!question.visible);
        }

        function test_the_language_comes_first() {
            start(asking({
                "state": {
                    "context": {
                        "country_ask": true
                    },
                    "language": {
                        "ask": true
                    }
                }
            }));
            tryVerify(() => harness.languageQuestion.visible);
            verify(!question.visible, "the country waits for the language");
        }

        function test_the_suggestion_stands_first_in_bold_with_the_focus() {
            startAsked();
            const rows = box.choices.contentItem.children[0].children.filter(child => child.objectName.startsWith("country:"));
            compare(rows.map(row => row.objectName), ["country:DE", "country:FR"], "the suggestion first, though no plugin names it");
            compare(choice("DE").text, "Deutschland");
            compare(choice("DE").textStyle, Style.fontDialogConfirm);
            compare(choice("FR").textStyle, Style.fontDialogButton);
            verify(choice("DE").activeFocus, "the suggestion has the focus");
            compare(box.other.text, "Anderes Land");
            mouseClick(choice("DE"));
            tryVerify(() => !question.visible, 5000, "a tap answers after the service told the effect");
            compare(posted("/api/v2/settings"), {
                "country": "DE"
            });
            tryVerify(() => harness.serviceState.context.country_ask === false);
        }

        function test_an_offered_suggestion_stands_first_as_well() {
            startAsked({
                "only": ["clock", "abroad", "waste"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    },
                    "waste": {
                        "enabled": false
                    }
                },
                "countries": {
                    "suggested": "FR"
                }
            });
            const rows = box.choices.contentItem.children[0].children.filter(child => child.objectName.startsWith("country:"));
            compare(rows.map(row => row.objectName), ["country:FR", "country:DE"]);
            compare(choice("FR").textStyle, Style.fontDialogConfirm);
        }

        function test_another_offered_country() {
            startAsked();
            mouseClick(choice("FR"));
            tryVerify(() => !question.visible);
            compare(posted("/api/v2/settings"), {
                "country": "FR"
            });
        }

        function test_without_a_suggestion_none_is_bold() {
            startAsked({
                "countries": {
                    "suggested": null
                }
            });
            verify(choice("DE") === null, "only the offered ones");
            compare(choice("FR").textStyle, Style.fontDialogButton);
            verify(choice("FR").activeFocus, "the first answer has the focus");
        }

        // The same rule as later in the settings: asked exactly when widgets that are on stop.
        function test_a_country_that_stops_widgets_asks_first() {
            startAsked({
                "only": ["clock", "abroad", "waste"]
            });
            const change = question.changeQuestion;
            mouseClick(choice("FR"));
            tryVerify(() => change.open);
            compare(change.title, "Land wechseln?");
            verify(change.text.indexOf("Müllabfuhr") >= 0);
            compare(change.confirmLabel, "Wechseln");
            mouseClick(change.cancelButton);
            verify(!change.open);
            tryVerify(() => box.opacity === 1, 5000, "back to the countries");
            wait(200);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0, "cancelled: nothing was sent");
            mouseClick(choice("FR"));
            tryVerify(() => change.open);
            mouseClick(change.confirmButton);
            compare(posted("/api/v2/settings"), {
                "country": "FR"
            });
        }

        function test_a_failed_question_for_the_effect_is_told() {
            ignoreWarning(/service: GET \/api\/v2\/countries\/FR\/effect failed/);
            startAsked({
                "effect_fail": 503
            });
            const change = question.changeQuestion;
            mouseClick(choice("FR"));
            tryVerify(() => change.open);
            compare(change.title, "Die Änderung wurde nicht gespeichert. Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            compare(change.confirmLabel, "", "nothing to confirm");
            mouseClick(change.cancelButton);
            tryVerify(() => box.opacity === 1, 5000, "back to the countries");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0, "nothing was sent");
        }

        function test_the_place_names_wait_for_the_country() {
            const both = asking({
                "state": {
                    "context": {
                        "country_ask": true
                    },
                    "slideshow": {
                        "place_names": {
                            "enabled": false,
                            "ask": true
                        }
                    }
                }
            });
            start(both);
            tryVerify(() => question.visible);
            verify(!harness.placeNamesQuestion.visible, "the country first");
            mouseClick(box.other);
            tryVerify(() => stage.covered);
            wait(200);
            verify(!harness.placeNamesQuestion.visible, "not over the full list either");
            tryVerify(() => sheet.keyboard.shown);
            arranged();
            type("ital");
            tap("country:IT");
            stage.settingsOpen = false;
            tryVerify(() => harness.placeNamesQuestion.visible, 5000, "then the place names");
            harness.placeNamesQuestion.answered = true;
        }

        function test_another_country_in_the_full_list() {
            startAsked();
            mouseClick(box.other);
            tryVerify(() => stage.sheet !== null && stage.covered);
            verify(!question.visible, "the box waits behind the settings");
            tryCompare(sheet.stack, "depth", 3);
            compare(page.title, "Anderes Land");
            compare(page.countries.length, 249);
            tryVerify(() => sheet.keyboard.shown);
            arranged();
            type("ital");
            tap("country:IT");
            compare(posted("/api/v2/settings"), {
                "country": "IT"
            });
            tryVerify(() => harness.serviceState.context.country_ask === false);
            stage.settingsOpen = false;
            wait(200);
            verify(!question.visible, "answered in the settings");
        }

        function test_lists_that_fail_are_asked_for_again() {
            ignoreWarning(/service: GET \/api\/v2\/countries failed/);
            start(asking({
                "countries_fail": 1
            }));
            wait(300);
            verify(!question.visible, "no box without countries");
            tryVerify(() => question.visible, 10000, "asked again with the pace of the state");
            compare(choice("DE").textStyle, Style.fontDialogConfirm);
        }

        function test_the_box_waits_under_the_night_cover() {
            start(asking({
                "state": {
                    "context": {
                        "country_ask": true
                    },
                    "device": {
                        "screen": "off"
                    }
                }
            }));
            wait(500);
            verify(!question.visible);
        }
    }
}
