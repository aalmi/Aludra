import QtQuick
import Frame
import ".."

// The question whether positions of photos may go to the map service: asked once when the
// service says so, either answer is sent as the setting, and it goes when the service no
// longer asks.
Harness {
    id: harness

    SettingsTestCase {
        name: "PlaceNamesQuestion"
        harness: harness

        readonly property var question: harness.placeNamesQuestion
        readonly property var asking: ({
                "state": {
                    "slideshow": {
                        "place_names": {
                            "enabled": false,
                            "ask": true
                        }
                    }
                }
            })

        function cleanup() {
            question.answered = false;
        }

        function test_no_question_unless_the_service_asks() {
            start({});
            verify(!question.visible);
        }

        function test_the_question_and_its_two_answers() {
            start(asking);
            tryVerify(() => question.visible);
            compare(question.title, "Ortsnamen anzeigen?");
            verify(question.text.indexOf("auf etwa einen Kilometer gerundete Position") > 0);
            compare(question.cancelButton.text, "Nicht erlauben");
            compare(question.confirmLabel, "Erlauben");
            verify(!question.destructive);
        }

        function test_allowing() {
            start(asking);
            tryVerify(() => question.visible);
            mouseClick(question.confirmButton);
            verify(!question.visible, "closed at once");
            compare(posted("/api/v2/settings"), {
                "place_names": true
            });
        }

        function test_not_allowing() {
            start(asking);
            tryVerify(() => question.visible);
            mouseClick(question.cancelButton);
            verify(!question.visible);
            compare(posted("/api/v2/settings"), {
                "place_names": false
            });
        }

        // Once the service no longer asks, an answer given here is done with: should it ask
        // again later, the question comes again.
        function test_asked_again_later_after_an_answer() {
            start(asking);
            tryVerify(() => question.visible);
            mouseClick(question.confirmButton);
            verify(!question.visible, "closed at once");
            start({});
            tryVerify(() => !question.asked);
            start(asking);
            tryVerify(() => question.visible, 3000, "asked again");
        }

        // The service did not take the answer: the question comes back instead of staying away
        // until the next start.
        function test_an_answer_that_was_not_taken_asks_again() {
            start(Object.assign({
                "refuse": ["/api/v2/settings"]
            }, asking));
            tryVerify(() => question.visible);
            ignoreWarning(/service: POST \/api\/v2\/settings failed/);
            mouseClick(question.confirmButton);
            verify(!question.visible, "closed at once");
            tryVerify(() => question.visible, 3000, "asked again");
            verify(!question.answered);
        }

        // As the pairing code: under the black cover nobody can read the
        // question, so the tap that wakes the screen shows it and answers nothing.
        function test_in_the_night_rest_the_question_appears_after_a_tap() {
            start(asking);
            tryVerify(() => question.visible && question.box.scale === 1);
            const button = question.confirmButton;
            const allow = button.mapToItem(harness, button.width / 2, button.height / 2);
            start({
                "state": {
                    "device": {
                        "night": true,
                        "screen": "night"
                    },
                    "slideshow": asking.state.slideshow
                }
            });
            verify(harness.night.covering);
            verify(!question.visible, "the question waits under the cover");
            mouseClick(harness, allow.x, allow.y);
            verify(!harness.night.covering);
            verify(question.visible, "the tap shows the question");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            verify(!harness.lastCalls.some(call => call.path === "/api/v2/settings"), "the tap answered nothing");
        }

        function test_switched_off_the_question_waits_for_the_button() {
            start({
                "state": {
                    "device": {
                        "night": true,
                        "screen": "off"
                    },
                    "slideshow": asking.state.slideshow
                }
            });
            verify(!question.visible);
            mouseClick(harness, 640, 400);
            wait(Style.wakeTapGuard + 100);
            verify(!question.visible, "a tap does not switch the screen on, nor show the question");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "nor does it answer");
        }
    }
}
