import QtQuick
import Frame
import "../qml/app"
import "../qml/app/Http.js" as Http

// What every test of the display starts from: the whole picture at 1280 x 800 screen pixels
// (a test may give it another size) against the mock service (tests/mock_service.py), turned as
// the state says, with the clock stopped at the moment the reference pictures show. `apply()`
// puts the mock into a scenario and waits for the display.
Item {
    id: root

    readonly property string service: "http://127.0.0.1:18042"
    // Wednesday, 24 June 2026, 10:09:36 in Berlin.
    readonly property double frozenNow: 1782288576000
    readonly property real pixelScale: 1.42
    readonly property alias serviceState: serviceState
    readonly property alias actions: actions
    readonly property alias stage: stage
    readonly property alias surface: surface
    readonly property alias night: night
    readonly property alias powerDialog: powerDialog
    readonly property alias pairingDialog: pairingDialog
    readonly property alias placeNamesQuestion: placeNamesQuestion
    readonly property alias updateQuestion: updateQuestion
    readonly property alias languageQuestion: languageQuestion
    readonly property alias countryQuestion: countryQuestion
    // Frames that reached the screen since `frames` was last set to 0.
    property int frames: 0
    // Revision of the mock after the last `apply()`. The display has it when `settled`.
    property double wantedRevision: -1
    readonly property bool settled: wantedRevision >= 0 && serviceState.revision >= wantedRevision && stage.catalog.settled
    property var lastCalls: null
    // Whether the mock answers no more (setDown), once it has said so. Null: on its way.
    property var mockDown: null
    property var lastReports: null
    readonly property int maxResponseChars: 1000000

    // Starts the mock again from its example state with `scenario` (see mock_service.py).
    function apply(scenario: var) {
        wantedRevision = -1;
        Http.request("POST", service + "/mock/scenario", scenario, maxResponseChars, (error, answer) => {
            if (error !== null) {
                console.warn("mock service: " + error + ". Is display.tests.mock_service running?");
                return;
            }
            root.wantedRevision = answer.revision;
            if (scenario.down !== true) {
                serviceState.service = root.service;
                serviceState.poll();
            }
        });
    }

    // Lets the mock do what the service does when the power button of the device is pressed
    // briefly: the screen goes off, or on again.
    function pressPowerButton() {
        Http.request("POST", service + "/mock/press", {}, maxResponseChars, (error, answer) => {
            if (error !== null)
                console.warn("mock service: " + error);
        });
    }

    // Lets the mock do what the service does when the power button is held long enough: the
    // screen comes on and the question about switching off is wanted (event `shutdown`).
    function holdPowerButton() {
        Http.request("POST", service + "/mock/press", {
            "long": true
        }, maxResponseChars, (error, answer) => {
            if (error !== null)
                console.warn("mock service: " + error);
        });
    }

    // Asks the mock which POST calls it got. The answer arrives in `lastCalls`.
    function fetchCalls() {
        lastCalls = null;
        Http.request("GET", service + "/mock/calls", null, maxResponseChars, (error, answer) => {
            root.lastCalls = error === null ? answer : [];
        });
    }

    // Asks the mock what the display reported to it (POST /api/v2/display). Arrives in `lastReports`.
    function fetchReports() {
        lastReports = null;
        Http.request("GET", service + "/mock/reports", null, maxResponseChars, (error, answer) => {
            root.lastReports = error === null ? answer : [];
        });
    }

    // Makes the mock stop answering (or answer again) without changing its state.
    function setDown(down: bool) {
        mockDown = null;
        Http.request("POST", service + "/mock/down", {
            "down": down
        }, maxResponseChars, (error, answer) => {
            if (error !== null)
                console.warn("mock service: " + error);
            root.mockDown = answer?.down ?? null;
        });
    }

    // Layout points to the pixels of this item, for touches.
    function px(points: real): real {
        return points * pixelScale;
    }

    width: 1280
    height: 800

    Component.onCompleted: {
        Device.pixelScale = pixelScale;
        Device.frozenNowMs = frozenNow;
    }
    GraphicsInfo.onApiChanged: Device.shadersAvailable = GraphicsInfo.api !== GraphicsInfo.Software

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Style.colorBackground
    }

    ServiceState {
        id: serviceState
    }

    ServiceActions {
        id: actions

        serviceState: serviceState
    }

    Surface {
        id: surface

        anchors.fill: parent
        turn: serviceState.device.rotation ?? 0
        pixelScale: root.pixelScale
        live: serviceState.known
        ready: stage.pictureReady

        Stage {
            id: stage

            anchors.fill: parent
            visible: !night.covering
            serviceState: serviceState
            actions: actions
        }

        NightCover {
            id: night

            anchors.fill: parent
            serviceState: serviceState
            actions: actions
        }

        PlaceNamesQuestion {
            id: placeNamesQuestion

            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        UpdateQuestion {
            id: updateQuestion

            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        CountryQuestion {
            id: countryQuestion

            anchors.fill: parent
            resting: night.covering
            settingsShown: stage.settingsOpen
            serviceState: serviceState
            actions: actions
            onOtherRequested: countries => stage.openCountryList(countries)
        }

        LanguageQuestion {
            id: languageQuestion

            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        PairingDialog {
            id: pairingDialog

            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        PowerDialog {
            id: powerDialog

            anchors.fill: parent
            serviceState: serviceState
            actions: actions
        }
    }
}
