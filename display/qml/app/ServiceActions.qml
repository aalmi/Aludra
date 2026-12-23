import QtQuick
import Frame
import "Http.js" as Http

// Everything the display asks the service to do, in one place. The display changes nothing
// itself: it sends the wish and shows the state the service answers with.
Item {
    id: root

    property ServiceState serviceState
    readonly property int maxResponseChars: 4000000
    // Reports to the service that wait for the one on its way (reportDisplay), the one on its
    // way and its request.
    property var waitingReports: []
    property var sentReport: null
    property var reportRequest: null
    readonly property bool reporting: sentReport !== null
    // After a report the service did not get, the next one waits a moment (reportRetry).
    // Both timers of the reports run for as long as what they end lasts, and come again: the
    // handler of a single trigger can be lost (the watchdog aborts the JavaScript that runs in the
    // same pass of the event loop as a blocking display part, src/script_watchdog.h), and
    // reports would then wait for good.
    property bool pausing: false

    // An action did not work. `message` is a sentence for the user.
    signal failed(message: string)

    // A change: the service answers with the new state, which is shown at once, or with
    // `{"ok": true}`, after which the state is asked for. `taken` is called when it worked,
    // `missed` when it did not.
    function post(path: string, body: var, taken = null, missed = null) {
        const asked = serviceState.ticket();
        Http.request("POST", serviceState.service + path, body, maxResponseChars, (error, answer) => {
            if (error !== null) {
                console.warn("service: POST " + path + " failed (" + error + ")");
                root.failed(Texts.errorText(answer?.error) || Texts.actionFailed);
                if (missed !== null)
                    missed();
            }
            if (error === null && answer?.api !== undefined)
                root.serviceState.adopt(answer, asked);
            else
                root.serviceState.refresh();
            if (error === null && taken !== null)
                taken();
        });
    }

    // What a newer report replaces: the large view and the photo are told as they are now, but a
    // part that failed is told for each plugin.
    function kindOf(report: var): string {
        const keys = Object.keys(report).sort().join();
        return report.failed === undefined ? keys : keys + ":" + report.failed.plugin;
    }

    // Tells the service what the display shows: `{"detail": <plugin id or null>}` (the large view
    // that is open), `{"photo": <photo id or null>}`, `{"failed": {plugin, reason}}` (a display
    // part switched off). Quiet: nothing on the screen depends on it, so a failure is logged, the
    // user is not told and the state is not asked for. A report the service did not get (no
    // answer, an error of the service) is sent again a little later, until it is taken.
    // One report at a time: sent side by side they could arrive in another order (each request
    // may take its own connection), and the service would believe an older photo is showing.
    function reportDisplay(report: var) {
        const kind = kindOf(report);
        waitingReports = waitingReports.filter(other => kindOf(other) !== kind).concat([report]);
        sendNextReport();
    }

    function sendNextReport() {
        if (sentReport !== null || pausing || waitingReports.length === 0)
            return;
        const report = waitingReports[0];
        waitingReports = waitingReports.slice(1);
        sentReport = report;
        const request = Http.request("POST", serviceState.service + "/api/v2/display", report, maxResponseChars, (error, answer, status) => {
            if (request === root.reportRequest)
                root.reportDone(error, status);
        });
        reportRequest = request;
    }

    function reportDone(error: var, status: int) {
        const report = sentReport;
        sentReport = null;
        reportRequest = null;
        if (error !== null) {
            console.warn("service: POST /api/v2/display failed (" + error + ")");
            // Refused (4xx): the same report would be refused again.
            const refused = status >= 400 && status < 500;
            const newer = waitingReports.some(other => kindOf(other) === kindOf(report));
            if (!refused && !newer)
                waitingReports = [report].concat(waitingReports);
            if (!refused)
                pausing = true;
        }
        sendNextReport();
    }

    // Keeps one photo standing (`id`) or lets the slideshow run again (null).
    function pinPhoto(id: var) {
        post("/api/v2/slideshow", {
            "pinned": id
        });
    }

    // The photos on the whole screen, or beside the bar again. With a schedule until its next change.
    function setFullscreen(on: bool) {
        post("/api/v2/settings", {
            "fullscreen_now": on
        });
    }

    // Makes a plugin the permanent content of the large area (`id`) or gives it back to the photos (null).
    function setMainPlugin(id: var) {
        post("/api/v2/settings", {
            "main": id ?? "photos"
        });
    }

    function changePluginSettings(id: string, changes: var) {
        post("/api/v2/plugins/" + encodeURIComponent(id), {
            "settings": changes
        });
    }

    // Switches the device off. Once the service has taken the wish, the device is leaving.
    function shutDown() {
        post("/api/v2/device", {
            "action": "shutdown"
        }, () => root.serviceState.leaving = true);
    }

    // Ends the pairing code on the screen. It stops working at once.
    function cancelPairing() {
        post("/api/v2/pairing/cancel", {});
    }

    // Wakes the screen from the night rest for a while.
    function wake() {
        post("/api/v2/device", {
            "action": "wake"
        });
    }

    // No answer at all, not even a failure (the service stands still, or the answer was lost
    // because the JavaScript of a display part was aborted at that moment): given up.
    Timer {
        id: reportTimeout

        interval: Style.timeoutStateSync
        repeat: true
        running: root.reporting
        onTriggered: {
            const stale = root.reportRequest;
            root.reportDone("no answer within " + interval + " ms", 0);
            stale?.abort();
        }
    }

    Timer {
        id: reportRetry

        interval: Style.intervalStateSync
        repeat: true
        running: root.pausing
        onTriggered: {
            root.pausing = false;
            root.sendNextReport();
        }
    }
}
