import QtQuick
import Frame
import ".."

// "Land und Region" below "Allgemein": the offered countries with the one of the frame, the full
// list with search and keyboard, the question before a change that switches widgets off, and the
// notes on the widget page about widgets the service switched off for country or place.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsCountry"
        harness: harness

        // France is offered (the test plugin `abroad` is made for it), Germany is not.
        readonly property var france: ({
                "only": ["clock", "abroad"]
            })
        // The waste collection runs in Germany only and is on.
        readonly property var waste: ({
                "only": ["clock", "waste"]
            })

        function openCountry(scenario: var) {
            openAt(scenario, "general");
            tap("country");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => page.phase === "shown");
            arranged();
        }

        function openFullList(scenario: var) {
            openCountry(scenario);
            tap("otherCountry");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => sheet.keyboard.shown, 5000, "the keyboard is there at once");
            arranged();
        }

        function test_the_row_under_general_names_the_country() {
            openAt({}, "general");
            const row = inSight("country");
            compare(row.title, "Land und Region");
            compare(row.value, "Deutschland");
            verify(row.chevron);
        }

        function test_the_offered_countries_carry_the_one_of_the_frame() {
            openCountry(france);
            compare(page.title, "Land und Region");
            compare(part("country:DE").title, "Deutschland");
            verify(part("country:DE").checked, "the country of the frame, though no plugin names it");
            compare(part("country:FR").title, "Frankreich");
            verify(!part("country:FR").checked);
            compare(part("otherCountry").title, "Anderes Land");
            verify(part("otherCountry").chevron);
            verify(part("country:FR").y < part("otherCountry").y, "\"Anderes Land\" comes last");
        }

        function test_a_country_without_widgets_to_stop_is_kept_at_once() {
            openCountry(france);
            tap("country:FR");
            verify(!sheet.dialog.open, "nothing to ask");
            compare(posted("/api/v2/settings", body => body.country !== undefined), {
                "country": "FR"
            });
            tryVerify(() => part("country:FR").checked);
            verify(!hasPart("country:DE"), "no plugin names it, and it is no longer the country of the frame");
        }

        function test_a_change_that_stops_widgets_asks_first() {
            openFullList(waste);
            tap("country:FR");
            const dialog = sheet.dialog;
            tryVerify(() => dialog.open);
            compare(dialog.title, "Land wechseln?");
            compare(dialog.text, "Im neuen Land läuft Müllabfuhr nicht und wird ausgeschaltet. Das Land bestimmt auch das WLAN und wie Zahlen und Daten geschrieben werden.");
            compare(dialog.confirmLabel, "Wechseln");
            verify(!dialog.destructive);
            compare(sheet.stack.depth, 3, "the list stands until the answer");
            mouseClick(dialog.cancelButton);
            wait(200);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0, "cancelled: nothing was sent");
            compare(sheet.stack.depth, 3, "cancelled: still in the list");
            verify(part("country:DE").checked);
            tap("country:FR");
            tryVerify(() => dialog.open);
            mouseClick(dialog.confirmButton);
            compare(posted("/api/v2/settings"), {
                "country": "FR"
            });
            tryCompare(sheet.stack, "depth", 2);
        }

        // While the service asks for the country, the one the frame has is the answer.
        function test_the_country_of_the_frame_answers_while_the_service_asks() {
            openCountry({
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
            });
            tap("country:DE");
            verify(!sheet.dialog.open, "nothing stops");
            compare(posted("/api/v2/settings"), {
                "country": "DE"
            });
            tryVerify(() => harness.serviceState.context.country_ask === false);
        }

        // What comes back with the change is named before the last sentence.
        function test_the_question_names_what_comes_back() {
            openFullList({
                "only": ["clock", "waste", "abroad"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    }
                },
                "state": {
                    "context": {
                        "country_paused": [
                            {
                                "id": "abroad",
                                "name": "Anderswo",
                                "reason": "country"
                            }
                        ]
                    }
                }
            });
            tap("country:FR");
            tryVerify(() => sheet.dialog.open);
            compare(sheet.dialog.text, "Im neuen Land läuft Müllabfuhr nicht und wird ausgeschaltet. Anderswo kommt dafür wieder. Das Land bestimmt auch das WLAN und wie Zahlen und Daten geschrieben werden.");
        }

        // The service could not say what the change would switch off: told, nothing sent, and
        // the list stays.
        function test_a_failed_question_for_the_effect_is_told() {
            const told = {
                "503": "Die Änderung wurde nicht gespeichert. Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.",
                "404": "Die Änderung wurde nicht gespeichert. Dieses Land kennt Aludra nicht."
            };
            for (const status of [503, 404]) {
                ignoreWarning(/service: GET \/api\/v2\/countries\/FR\/effect failed/);
                openFullList(Object.assign({
                    "effect_fail": status
                }, france));
                tap("country:FR");
                tryCompare(sheet.notice, "text", told[status]);
                verify(!sheet.dialog.open);
                compare(sheet.stack.depth, 3, "still in the list");
                harness.fetchCalls();
                tryVerify(() => harness.lastCalls !== null);
                compare(harness.lastCalls.length, 0, "nothing was sent");
            }
        }

        function test_choosing_the_country_of_the_frame_changes_nothing() {
            openCountry(waste);
            tap("country:DE");
            verify(!sheet.dialog.open);
            wait(200);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0);
        }

        function test_the_full_list_searches_while_typing() {
            openFullList(france);
            compare(page.title, "Anderes Land");
            compare(page.countries.length, 249, "every country of ISO 3166");
            verify(part("country:DE").checked);
            type("agyp");
            compare(page.searchField.text, "agyp");
            tryVerify(() => part("country:EG").present, 5000, "Ägypten without its accent");
            verify(!part("country:DE").present);
            compare(page.hitCount, 1);
            compare(findChild(page, "hitCount").Accessible.name, "1 Treffer");
            const row = placed("country:EG");
            const bottom = row.mapToItem(sheet, 0, row.height).y;
            verify(bottom <= sheet.keyboard.y + 1, "the hit stands above the keyboard");
            verify(!hasPart("nothingFound"));
        }

        function test_a_capital_letter_does_not_hide_a_country() {
            openFullList(france);
            type("Irak");
            compare(page.searchField.text, "Irak");
            tryVerify(() => part("country:IQ").present, 5000, "Irak typed with a capital");
            compare(page.hitCount, 1);
        }

        function touchKey(wanted: string) {
            const centre = keyCentre(wanted);
            touchEvent(sheet.keyboard).press(0, sheet.keyboard, centre.x, centre.y).commit();
            touchEvent(sheet.keyboard).release(0, sheet.keyboard, centre.x, centre.y).commit();
        }

        function test_typing_with_a_finger_finds_a_country() {
            openFullList(france);
            for (const sign of ["i", "r", "a", "k"])
                touchKey(sign);
            compare(page.searchField.text, "irak");
            tryVerify(() => part("country:IQ").present, 5000, "Irak typed by touch");
            compare(page.hitCount, 1);
        }

        function test_a_code_finds_only_as_a_whole() {
            openFullList(france);
            type("x");
            tryVerify(() => part("country:MX").present, 5000, "Mexiko by its name");
            verify(!part("country:AX").present, "not Ålandinseln by a part of its code");
            page.searchField.field.clear();
            type("eg");
            tryVerify(() => part("country:EG").present, 5000, "Ägypten by its whole code");
        }

        function test_nothing_found() {
            openFullList(france);
            type("xq");
            tryVerify(() => hasPart("nothingFound"));
            compare(part("nothingFound").title, "Kein Land gefunden");
            compare(page.hitCount, 0);
        }

        function test_the_search_field_and_the_rows_are_named_for_a_screen_reader() {
            openFullList(france);
            compare(part("countrySearch").label, "Land suchen");
            const row = part("country:DE");
            compare(row.Accessible.role, Accessible.RadioButton);
            compare(row.Accessible.name, "Deutschland");
            verify(row.Accessible.checked);
        }

        function test_a_failed_list_says_why() {
            ignoreWarning(/service: GET \/api\/v2\/countries failed/);
            openAt({
                "countries_fail": 1
            }, "general");
            tap("country");
            tryVerify(() => page.phase === "failed");
            verify(part("status").failed);
            verify(part("status").text !== "");
            verify(!hasPart("otherCountry"));
            tap("retry");
            tryVerify(() => page.phase === "shown");
            verify(part("country:DE").checked);
        }

        function test_names_come_again_in_another_language() {
            openCountry(france);
            compare(part("country:FR").title, "Frankreich");
            harness.apply(Object.assign({}, france, {
                "state": {
                    "context": {
                        "language": "en"
                    }
                }
            }));
            tryVerify(() => findChild(page, "country:FR")?.title === "France", 10000);
        }

        function test_a_paused_plugin_without_a_reason_is_not_named() {
            openAt({
                "only": ["clock", "waste"],
                "state": {
                    "context": {
                        "country_paused": [
                            {
                                "id": "waste",
                                "name": "Müllabfuhr"
                            }
                        ]
                    }
                }
            }, "widgets");
            arranged();
            verify(!hasPart("pausedForCountry"));
            verify(!hasPart("pausedForPlace"));
        }

        function test_the_note_names_widgets_switched_off_for_the_country() {
            openAt({
                "only": ["clock", "waste"],
                "state": {
                    "context": {
                        "country": "FR",
                        "country_paused": [
                            {
                                "id": "waste",
                                "name": "Müllabfuhr",
                                "reason": "country"
                            }
                        ]
                    }
                }
            }, "widgets");
            compare(inSight("pausedForCountry").text, "In deinem Land (Frankreich) nicht verfügbar und ausgeschaltet: Müllabfuhr. Das Widget kommt wieder, wenn du das Land zurückstellst.");
            verify(!hasPart("pausedForPlace"));
        }

        function test_the_note_names_widgets_switched_off_for_the_place() {
            openAt({
                "only": ["clock", "waste", "faraway"],
                "state": {
                    "context": {
                        "country_paused": [
                            {
                                "id": "waste",
                                "name": "Müllabfuhr",
                                "reason": "area"
                            },
                            {
                                "id": "faraway",
                                "name": "Weit weg",
                                "reason": "area"
                            }
                        ]
                    }
                }
            }, "widgets");
            compare(inSight("pausedForPlace").text, "Dein Ort liegt außerhalb des Gebiets von Müllabfuhr und Weit weg. Sie sind ausgeschaltet und kommen wieder, wenn du den Ort zurückstellst.");
            verify(!hasPart("pausedForCountry"));
            page.searchField.field.text = "uhr";
            tryVerify(() => !hasPart("pausedForPlace"), 5000, "not while searching");
        }

        // The search runs in the thread of the surface, where a key may cost at most 4 ms on the
        // device (REGELN 6). A wall clock on a busy machine says little about that, so the limit
        // here is wide and only catches a search that does far more than one pass over the names.
        function test_filtering_every_country_stays_one_quick_pass() {
            openFullList(france);
            const queries = ["d", "de", "deu", "deut", "", "s", "sp", "spa", "span", "", "ä", "äg", "x", ""];
            const started = Date.now();
            for (const query of queries)
                verify(Object.keys(page.found(Texts.searchable(query))).length === page.countries.length);
            const each = (Date.now() - started) / queries.length;
            console.info("country filter: " + each.toFixed(2) + " ms per key with " + page.countries.length + " countries");
            verify(each < 20, each + " ms per key");
        }
    }
}
