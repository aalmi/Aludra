import QtQuick
import Frame

// Everything the display shows besides the start view: the state of the service, the picture
// turned as the service says (the display runs without a window system, so nothing else can
// turn it), the stage, the night rest and the questions over it. Main.qml loads it in the
// background while the start view stands, so that the first frame does not wait for it.
Item {
    id: root

    // Set by Main: address of the service, the turn, the pixels per layout point and the file for
    // the aborts of the watchdog.
    property string service: ""
    property int startTurn: 0
    property real pixelScale: 1
    property string abortsFile: ""
    // As the service setting: 0, 90, 180 or 270, counted anticlockwise. The turn of the start
    // logo until the service has answered.
    readonly property int wantedTurn: serviceState.known ? serviceState.device.rotation : startTurn
    readonly property int turn: [0, 90, 180, 270].includes(wantedTurn) ? wantedTurn : 0
    // Built in the background, the event loop runs in between. An answer of the service before
    // everything is connected would reach nobody (no widgets until the next change), so it is
    // asked only then.
    property bool built: false
    // What the start view waits for.
    readonly property bool ready: serviceState.known && stage.pictureReady
    readonly property bool leaving: serviceState.leaving

    // The start view stood longer than the device took to go: the picture is shown again.
    function stay() {
        serviceState.leaving = false;
    }

    Component.onCompleted: built = true

    ServiceState {
        id: serviceState

        objectName: "serviceState"
        service: root.built ? root.service : ""
    }

    ServiceActions {
        id: actions

        serviceState: serviceState
    }

    Surface {
        id: display

        anchors.fill: parent
        turn: root.turn
        pixelScale: root.pixelScale
        live: serviceState.known
        ready: stage.pictureReady

        GraphicsInfo.onApiChanged: Device.shadersAvailable = GraphicsInfo.api !== GraphicsInfo.Software

        Stage {
            id: stage

            anchors.fill: parent
            // Under the night rest everything rests.
            visible: !night.covering
            serviceState: serviceState
            actions: actions
            abortsFile: root.abortsFile
        }

        NightCover {
            id: night

            objectName: "night"
            anchors.fill: parent
            serviceState: serviceState
            actions: actions
        }

        // Turned with the picture, above the night rest.
        PlaceNamesQuestion {
            objectName: "placeNamesQuestion"
            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        UpdateQuestion {
            objectName: "updateQuestion"
            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        // After the language, above the other questions. "Anderes Land" opens the full list in
        // the settings, the box waits behind them.
        CountryQuestion {
            objectName: "countryQuestion"
            anchors.fill: parent
            resting: night.covering
            settingsShown: stage.settingsOpen
            serviceState: serviceState
            actions: actions
            onOtherRequested: countries => stage.openCountryList(countries)
        }

        // Above the other questions: whoever chooses the language reads them in it.
        LanguageQuestion {
            objectName: "languageQuestion"
            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        PairingDialog {
            objectName: "pairingDialog"
            anchors.fill: parent
            resting: night.covering
            serviceState: serviceState
            actions: actions
        }

        PowerDialog {
            objectName: "powerDialog"
            anchors.fill: parent
            serviceState: serviceState
            actions: actions
        }
    }
}
