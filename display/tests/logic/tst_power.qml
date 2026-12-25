import QtQuick
import Frame
import ".."

// The question "switch off?": opened by holding the power button of the device (the service says
// so in its event stream), answered on the screen only. A short press switches the screen off and
// so cancels it. It closes by itself otherwise.
Harness {
    id: harness

    FrameTestCase {
        name: "Power"
        harness: harness

        readonly property var dialog: harness.powerDialog
        // A press has to show at once: below the four seconds of the regular question. On the
        // device the question stands 0.3 s after the event (1.3 s after the finger came down). The
        // limits leave room for a machine that runs many tests side by side: they tell "at once"
        // from "with the regular question", not tenths of a second.
        readonly property int atOnceMs: 2000
        readonly property int questionMs: 2000

        function centre(item: Item): point {
            return item.mapToItem(harness, item.width / 2, item.height / 2);
        }

        function tap(item: Item) {
            const where = centre(item);
            mouseClick(harness, where.x, where.y);
        }

        function press() {
            harness.pressPowerButton();
        }

        function hold() {
            harness.holdPowerButton();
        }

        function ask() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            hold();
            tryCompare(dialog, "phase", "asking", atOnceMs);
        }

        // The POST calls the mock got since the scenario began. [] when there were none.
        function noCalls(): bool {
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            return harness.lastCalls.length === 0;
        }

        function cleanup() {
            dialog.phase = "";
        }

        function test_holding_opens_the_question_at_once() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            verify(!dialog.visible);
            hold();
            tryVerify(() => dialog.visible, questionMs);
            compare(dialog.title, "Aludra ausschalten?");
            compare(dialog.text, "Zum Einschalten später den Knopf am Tablet drücken.");
            compare(dialog.confirmLabel, "Ausschalten");
            verify(dialog.confirmButton.visible && dialog.cancelButton.visible);
            compare(dialog.confirmButton.textColor, Style.colorDestructive);
            compare(dialog.cancelButton.textColor, Style.colorAccent);
        }

        function test_box_is_laid_out_as_the_design_says() {
            ask();
            tryCompare(dialog.box, "scale", 1);
            compare(dialog.box.width, 272);
            // 20 + title 17 x 1.4 + 3 + two lines of 13 x 1.38 + 20 + line 1 + buttons 46
            fuzzyCompare(dialog.box.height, 149.68, 0.01);
            const middle = dialog.box.mapToItem(dialog, dialog.box.width / 2, dialog.box.height / 2);
            // In the middle, on a whole layout point.
            fuzzyCompare(middle.x, dialog.width / 2, 0.5);
            fuzzyCompare(middle.y, dialog.height / 2, 0.5);
            compare(dialog.confirmButton.height, 46);
            compare(dialog.confirmButton.width, dialog.cancelButton.width);
        }

        function test_confirming_on_the_screen_switches_off() {
            ask();
            tap(dialog.confirmButton);
            compare(dialog.phase, "leaving");
            compare(dialog.title, "Aludra schaltet sich aus …");
            compare(dialog.text, "");
            verify(dialog.visible && !dialog.confirmButton.visible && !dialog.cancelButton.visible);
            compare(calls()[0], {
                "path": "/api/v2/device",
                "body": {
                    "action": "shutdown"
                }
            });
            const where = centre(dialog.box);
            mouseClick(harness, 60, 60);
            mouseClick(harness, where.x, where.y);
            hold();
            press();
            wait(300);
            compare(dialog.phase, "leaving", "nothing takes the announcement away or asks twice");
            compare(calls().length, 1, JSON.stringify(harness.lastCalls));
        }

        function test_short_press_cancels_and_switches_the_screen_off() {
            ask();
            press();
            tryCompare(dialog, "phase", "", atOnceMs);
            verify(harness.night.covering, "the screen is off");
            verify(noCalls(), "nothing is switched off");
        }

        function test_holding_again_confirms_nothing() {
            ask();
            hold();
            wait(300);
            compare(dialog.phase, "asking", "confirmed on the screen only");
            verify(noCalls());
        }

        function test_holding_switches_a_screen_that_is_off_on() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            press();
            tryVerify(() => harness.night.covering, atOnceMs);
            hold();
            tryVerify(() => dialog.visible, questionMs);
            tryVerify(() => !harness.night.covering, atOnceMs, "the screen is on for the question");
            verify(harness.stage.visible);
        }

        function test_cancel_closes_and_switches_nothing_off() {
            ask();
            tap(dialog.cancelButton);
            verify(!dialog.visible);
            hold();
            tryCompare(dialog, "phase", "asking", atOnceMs, "holding again asks again");
            verify(noCalls());
        }

        function test_tap_beside_the_box_closes() {
            ask();
            const inside = centre(dialog.box);
            mouseClick(harness, inside.x, inside.y - 30);
            verify(dialog.visible, "a tap on the box is no answer");
            mouseClick(harness, 60, 60);
            verify(!dialog.visible);
        }

        function test_nothing_underneath_is_touched() {
            ask();
            const weather = centre(cell("weather"));
            mouseClick(harness, weather.x, weather.y);
            verify(!dialog.visible, "the tap beside the box closed the question");
            compare(stage.detailId, "", "and opened nothing underneath");
            verify(!stage.controls.shown);
        }

        function test_closes_by_itself() {
            ask();
            verify(dialog.visible);
            compare(Style.timeoutDialog, 30000);
            compare(Style.timeoutDialogAfterConfirm, 90000);
            const timer = findChild(dialog, "timeout");
            verify(timer.running);
            compare(timer.interval, Style.timeoutDialog);
            timer.triggered();
            verify(!dialog.visible);
            ask();
            tap(dialog.confirmButton);
            compare(timer.interval, Style.timeoutDialogAfterConfirm);
            verify(timer.running);
            timer.triggered();
            verify(!dialog.visible, "the device did not go off after all");
            // Waited for, so that the call cannot arrive after the next test has begun and be
            // counted there.
            compare(calls().length, 1, "the confirmation is sent");
        }

        function test_refused_shutdown_says_so() {
            ask();
            ignoreWarning(/service: POST \/api\/v2\/device failed/);
            harness.apply({
                "refuse": ["/api/v2/device"]
            });
            tryVerify(() => harness.settled);
            tap(dialog.confirmButton);
            tryVerify(() => !dialog.visible);
            compare(stage.notice.text, "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
        }

        function test_another_failed_wish_leaves_the_question_standing() {
            ask();
            harness.actions.failed("Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            compare(dialog.phase, "asking");
        }

        function test_question_stands_above_the_night_rest() {
            start({
                "state": {
                    "device": {
                        "night": true
                    }
                }
            });
            tryVerify(() => harness.serviceState.eventsConnected);
            verify(harness.night.covering);
            // The event alone, as when it arrives before the state in which the screen is on.
            harness.serviceState.powerButtonPressed();
            tryVerify(() => dialog.visible, atOnceMs);
            tap(dialog.cancelButton);
            verify(!dialog.visible, "the question takes the tap, not the night rest under it");
            verify(harness.night.covering, "cancelling does not wake the screen");
            verify(noCalls());
        }

        // The window of the display itself puts the parts together a second time (Main.qml).
        function test_window_of_the_display_shows_the_question_above_everything() {
            const main = Qt.createComponent("../../qml/app/Main.qml");
            compare(main.status, Component.Ready, main.errorString());
            start({
                "state": {
                    "device": {
                        "rotation": 90
                    }
                }
            });
            const window = createTemporaryObject(main, harness, {
                "service": harness.service,
                "windowedWidth": 800,
                "windowedHeight": 1280
            });
            // The picture is built in the background behind the start view. Turned, it is there.
            tryCompare(window, "turn", 90, 10000);
            const question = findChild(window, "powerDialog");
            const night = findChild(window, "night");
            // The event is sent once: only a window that listens already gets it.
            tryVerify(() => findChild(window, "serviceState").eventsConnected, 10000);
            hold();
            tryVerify(() => question.visible, 5000);
            const layers = Array.from(question.parent.children);
            compare(night.parent, question.parent);
            verify(layers.indexOf(question) > layers.indexOf(night), "above the night rest");
            compare(question.parent.parent.rotation, -90, "turned with the picture");
            compare(question.width, 1280 / 1.42);
            question.phase = "";
        }
    }
}
