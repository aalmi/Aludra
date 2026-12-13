import QtQuick
import Frame
import ".."
import "../../qml/app/Http.js" as Http

// The event stream of the service: a change made elsewhere (on a phone) shows at once instead of
// with the next regular question, the stream comes back after the service was gone, and without
// a stream the regular question still finds every change.
Harness {
    id: harness

    // What the settings page on a phone does: a change straight at the service, past the display.
    function changeFromElsewhere(settings: var) {
        Http.request("POST", service + "/api/v2/settings", settings, maxResponseChars, (error, answer) => {
            if (error !== null)
                console.warn("mock service: " + error);
        });
    }

    FrameTestCase {
        name: "Events"
        harness: harness

        // Far below the four seconds between two regular questions.
        readonly property int atOnceMs: 1000

        function test_change_from_elsewhere_shows_at_once() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            // Several in a row: the regular question could explain one of them, not all.
            for (const side of ["left", "right", "left", "right"]) {
                harness.changeFromElsewhere({
                    "bar_side": side
                });
                tryCompare(stage, "barLeft", side === "left", atOnceMs);
            }
        }

        function test_stream_comes_back_after_the_service_was_gone() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            ignoreWarning(/service: state not available/);
            harness.apply({
                "down": true
            });
            tryVerify(() => !harness.serviceState.eventsConnected, 5000);
            start({});
            tryVerify(() => harness.serviceState.eventsConnected, 10000);
            harness.holdPowerButton();
            tryCompare(harness.powerDialog, "phase", "asking", atOnceMs);
            harness.powerDialog.phase = "";
        }

        function test_without_a_stream_the_regular_question_finds_the_change() {
            start({
                "no_events": true
            });
            tryVerify(() => !harness.serviceState.eventsConnected, 5000);
            harness.changeFromElsewhere({
                "bar_side": "left"
            });
            tryCompare(stage, "barLeft", true, Style.intervalStateSync + 2000);
        }

        // Another port of the same host is already another address. Nothing listens there, so the
        // warning of the guard is required (see tst_guard.qml).
        function test_stream_reaches_the_service_only() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            ignoreWarning(/refused: only the service is reachable, not QUrl\("http:\/\/127\.0\.0\.1:18043\/api\/v2\/events"\)/);
            ignoreWarning(/stream ended/);
            const elsewhere = createTemporaryQmlObject("import Frame.Host; EventStream {}", harness);
            elsewhere.source = "http://127.0.0.1:18043/api/v2/events";
            wait(500);
            verify(!elsewhere.connected);
        }
    }
}
