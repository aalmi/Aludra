import QtQuick
import Frame
import ".."

// The question about a new version: it comes when the service
// asks, stays until a button is tapped, sends the choice, waits under the cover of the night rest
// and never comes on a device of the old layout.
Harness {
    id: harness

    SettingsTestCase {
        name: "UpdateQuestion"
        harness: harness

        readonly property var question: harness.updateQuestion

        function asking(extra: var): var {
            const device = Object.assign({
                "update": {
                    "waiting": {
                        "version": "1.4",
                        "when": "tonight",
                        "tries": 0
                    },
                    "question": {
                        "version": "1.4",
                        "ready": true
                    }
                }
            }, extra ?? ({}));
            return {
                "state": {
                    "device": device
                }
            };
        }

        function cleanup() {
            question.answered = "";
        }

        function test_no_question_unless_the_service_asks() {
            start({});
            verify(!question.visible);
        }

        function test_the_question_in_the_style_of_an_alert() {
            start(asking());
            tryVerify(() => question.visible && question.box.scale === 1);
            compare(question.title, "Softwareupdate verfügbar");
            compare(question.text, "Aludra 1.4 ist geladen. Zum Installieren startet Aludra kurz neu.");
            compare(question.tonightButton.text, "Heute Nacht installieren");
            compare(question.tonightButton.textStyle, Style.fontDialogConfirm, "the preferred one is bold");
            compare(question.nowButton.text, "Jetzt installieren");
            compare(question.laterButton.text, "Später");
            verify(question.tonightButton.y < question.nowButton.y && question.nowButton.y < question.laterButton.y, "below each other");
        }

        function test_a_tap_beside_it_and_time_change_nothing() {
            start(asking());
            tryVerify(() => question.visible && question.box.scale === 1);
            mouseClick(harness, 20, 20);
            wait(Style.timeoutNotice + 500);
            verify(question.visible, "only a button closes it");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.filter(call => call.path === "/api/v2/update"), []);
        }

        function test_each_button_sends_its_choice() {
            for (const [button, action] of [[question.tonightButton, "tonight"], [question.nowButton, "now"], [question.laterButton, "later"]]) {
                question.answered = "";
                start(asking());
                tryVerify(() => question.visible && question.box.scale === 1);
                mouseClick(button);
                verify(!question.visible, action + ": closed at once");
                compare(posted("/api/v2/update"), {
                    "action": action
                });
                tryVerify(() => harness.serviceState.device.update.question === null, 3000, "the service asks no more");
            }
        }

        function test_a_refused_answer_asks_again() {
            start(Object.assign({
                "refuse": ["/api/v2/update"]
            }, asking()));
            tryVerify(() => question.visible);
            ignoreWarning(/service: POST \/api\/v2\/update failed/);
            mouseClick(question.tonightButton);
            verify(!question.visible, "closed at once");
            tryVerify(() => question.visible, 3000, "asked again");
        }

        function test_not_in_the_night_rest_and_never_waking_the_screen() {
            start(asking({
                "night": true,
                "screen": "night"
            }));
            verify(harness.night.covering);
            verify(!question.visible, "it waits under the cover");
            mouseClick(harness, 640, 400);
            verify(!harness.night.covering);
            tryVerify(() => question.visible, 3000, "it shows once the screen is woken");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            verify(!harness.lastCalls.some(call => call.path === "/api/v2/update"), "the tap answered nothing");
        }

        function test_never_on_the_old_layout() {
            start({
                "state": {
                    "device": {
                        "update": {
                            "installable": false,
                            "question": null
                        }
                    }
                }
            });
            wait(200);
            verify(!question.visible);
        }
    }
}
