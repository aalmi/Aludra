import QtQuick
import Frame
import ".."

// The question for the effect of a change of country (GET /api/v2/countries/<code>/effect) on
// its way: only the answer to the last one counts, none after the page or the box went, and a
// failure of it is told, in the settings and at the first start.
Harness {
    id: harness

    SettingsTestCase {
        name: "CountryRaces"
        harness: harness

        readonly property var question: harness.countryQuestion
        // The answer for France comes late, the one for every other country at once.
        readonly property var late: ({
                "FR": 1.5
            })

        // France is offered (the test plugin `abroad`, off).
        function scenario(extra: var): var {
            return Object.assign({
                "only": ["clock", "abroad"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    }
                }
            }, extra);
        }

        function openCountry(extra: var) {
            openAt(scenario(extra), "general");
            tap("country");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => page.phase === "shown");
            arranged();
        }

        function startAsked(extra: var) {
            start(scenario(Object.assign({
                "state": {
                    "context": {
                        "country_ask": true
                    }
                }
            }, extra)));
            tryVerify(() => question.visible && question.box.opacity === 1, 10000);
            arranged();
        }

        function choice(code: string): var {
            return findChild(question.box, "country:" + code);
        }

        // The POSTs of the country the mock got, once the late answer had time to come.
        function sentCountries(): var {
            wait(2000);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            return harness.lastCalls.filter(call => call.path === "/api/v2/settings").map(call => call.body.country);
        }

        function cleanup() {
            stage.settingsOpen = false;
            start({});
            question.answered = false;
        }

        // France is on its way, then Germany (the country of the frame) is tapped: France no longer counts.
        function test_only_the_last_tap_counts_in_the_settings() {
            openCountry({
                "effect_s": late
            });
            tap("country:FR");
            tap("country:DE");
            compare(sentCountries(), []);
            verify(part("country:DE").checked);
        }

        function test_leaving_the_page_drops_the_question() {
            openCountry({
                "effect_s": late
            });
            tap("country:FR");
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            compare(sentCountries(), []);
        }

        // "Anderes Land" over the page: what was chosen below it no longer counts.
        function test_the_full_list_over_the_page_drops_the_question() {
            openCountry({
                "effect_s": late
            });
            tap("country:FR");
            tap("otherCountry");
            tryCompare(sheet.stack, "depth", 3);
            compare(sentCountries(), []);
            compare(sheet.stack.depth, 3, "the full list stays");
        }

        function test_no_answer_at_all_is_told_in_the_settings() {
            openCountry({});
            serviceDown(true);
            ignoreWarning(/service: GET \/api\/v2\/countries\/FR\/effect failed/);
            tap("country:FR");
            tryCompare(sheet.notice, "text", "Die Änderung wurde nicht gespeichert. Aludra ist gerade nicht erreichbar.", 15000);
            serviceDown(false);
            compare(sentCountries(), []);
        }

        function test_only_the_last_tap_counts_at_the_first_start() {
            startAsked({
                "effect_s": late
            });
            mouseClick(choice("FR"));
            mouseClick(choice("DE"));
            tryVerify(() => !question.visible);
            compare(sentCountries(), ["DE"]);
        }

        // The box closed for a moment (the settings over it) while France was on its way: its
        // answer no longer counts when the box is back.
        function test_a_closed_box_drops_the_question() {
            startAsked({
                "effect_s": late
            });
            mouseClick(choice("FR"));
            stage.settingsOpen = true;
            tryVerify(() => !question.open);
            stage.settingsOpen = false;
            tryVerify(() => question.open);
            compare(sentCountries(), []);
            verify(question.visible, "still asking");
        }

        function test_an_unknown_country_is_told_at_the_first_start() {
            ignoreWarning(/service: GET \/api\/v2\/countries\/FR\/effect failed/);
            startAsked({
                "effect_fail": 404
            });
            mouseClick(choice("FR"));
            tryVerify(() => question.changeQuestion.open);
            compare(question.changeQuestion.title, "Die Änderung wurde nicht gespeichert. Dieses Land kennt Aludra nicht.");
        }

        function test_no_answer_at_all_is_told_at_the_first_start() {
            startAsked({});
            serviceDown(true);
            ignoreWarning(/service: GET \/api\/v2\/countries\/FR\/effect failed/);
            mouseClick(choice("FR"));
            tryVerify(() => question.changeQuestion.open, 15000);
            compare(question.changeQuestion.title, "Die Änderung wurde nicht gespeichert. Aludra ist gerade nicht erreichbar.");
            serviceDown(false);
        }

        // Behind the question before a change the countries take no key: Return there does not
        // choose again.
        function test_return_behind_the_question_chooses_nothing() {
            startAsked({
                "only": ["clock", "abroad", "waste"]
            });
            choice("FR").forceActiveFocus();
            keyClick(Qt.Key_Return);
            tryVerify(() => question.changeQuestion.open);
            const asked = question.effectNumber;
            keyClick(Qt.Key_Return);
            keyClick(Qt.Key_Space);
            compare(question.effectNumber, asked, "no new question for the effect");
            verify(question.changeQuestion.open);
        }
    }
}
