import QtQuick
import Frame
import ".."

// The display tells the service which large view is open (POST /api/v2/display), so that the
// plugin behind it may be fetched more often: when one opens, whichever way, when none is open
// any more, again every minute, and never while night rest or settings hide the stage.
Harness {
    id: harness

    FrameTestCase {
        name: "Report"
        harness: harness

        readonly property point middle: Qt.point(430, 300)
        readonly property var pinned: ({
                "state": {
                    "layout": {
                        "main": "weather"
                    }
                }
            })

        function init() {
            stage.openedId = "";
            stage.settingsOpen = false;
            stage.controls.dismiss();
        }

        // The last reports of the display, as many as `expected` names, once there are that many.
        // (A view that a test before left open is reported closed when the next scenario begins.
        // That report may arrive on either side of the start.)
        function details(expected: var): var {
            const all = reports(expected.length).map(report => report.detail);
            return all.slice(all.length - expected.length);
        }

        function reported(expected: var) {
            tryVerify(() => JSON.stringify(details(expected)) === JSON.stringify(expected), 5000, "reported: " + JSON.stringify(harness.lastReports) + ", expected at its end: " + JSON.stringify(expected));
        }

        function test_nothing_is_reported_while_no_large_view_is_open() {
            start({});
            wait(300);
            verify(reports(0).every(report => report.detail === null), "at most the closing of an earlier view");
            verify(!findChild(stage, "displayReport").running);
            // An empty list proves nothing unless a report would have arrived: one does now.
            mouseClick(cell("weather"));
            reported(["weather"]);
        }

        function test_tap_swipe_and_close_are_reported() {
            start({});
            mouseClick(cell("weather"));
            tryCompare(stage, "detailId", "weather");
            reported(["weather"]);
            tryVerify(() => stage.detail.settled);
            drag(middle.x, middle.y, 0, -120, 120);
            compare(stage.detailId, "stocks");
            reported(["weather", "stocks"]);
            stage.close();
            reported(["weather", "stocks", null]);
            compare(calls().length, 0, "a report is no call that changes the state");
        }

        function test_plugin_pinned_as_main_area_is_reported() {
            start(pinned);
            reported(["weather"]);
        }

        function test_report_is_repeated_every_minute_while_a_view_is_open() {
            start({});
            const timer = findChild(stage, "displayReport");
            stage.open("clock");
            reported(["clock"]);
            verify(timer.running && timer.repeat);
            compare(timer.interval, Style.intervalDisplayReport);
            compare(Style.intervalDisplayReport, 60000);
            timer.triggered();
            timer.triggered();
            reported(["clock", "clock", "clock"]);
            stage.close();
            verify(!timer.running);
        }

        function test_behind_the_settings_nothing_is_open() {
            start({});
            stage.open("clock");
            reported(["clock"]);
            stage.openSettings();
            tryVerify(() => stage.covered);
            reported(["clock", null]);
            verify(!findChild(stage, "displayReport").running);
            stage.settingsOpen = false;
            tryVerify(() => !stage.covered);
            reported(["clock", null, "clock"]);
        }

        function test_under_the_night_rest_nothing_is_open() {
            start(pinned);
            reported(["weather"]);
            harness.serviceState.device = Object.assign({}, harness.serviceState.device, {
                "night": true
            });
            verify(harness.night.covering);
            reported(["weather", null]);
            mouseClick(harness, middle.x, middle.y);
            verify(!harness.night.covering, "woken by a tap");
            reported(["weather", null, "weather"]);
        }

        // What a lost trigger of the pause after a failed report left behind (its handler was
        // aborted with a blocking display part): the pause ends all the same.
        function test_a_pause_left_behind_ends() {
            start({});
            harness.actions.pausing = true;
            harness.actions.reportDisplay({
                "detail": "clock"
            });
            wait(200);
            compare(reports(0), [], "paused");
            tryVerify(() => !harness.actions.pausing, 2 * Style.intervalStateSync);
            tryVerify(() => reports(0).length === 1, 5000);
            harness.actions.reportDisplay({
                "detail": null
            });
        }

        function test_failed_report_is_logged_and_the_user_is_not_told() {
            ignoreWarning(/service: POST \/api\/v2\/display failed/);
            start({
                "refuse": ["/api/v2/display"]
            });
            const revision = harness.serviceState.revision;
            stage.open("clock");
            tryVerify(() => stage.detail.settled);
            wait(300);
            compare(stage.notice.text, "");
            compare(harness.serviceState.revision, revision);
            compare(reports(0), [], "the mock refused, so nothing arrived: " + JSON.stringify(harness.lastReports));
        }
    }
}
