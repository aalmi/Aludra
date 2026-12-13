import QtQuick
import Frame

// The question whether to switch the device off.
// Holding the power button of the tablet opens it (the service says so in its event stream, the
// screen is on by then). It is answered on the screen only. A short press while it stands
// switches the screen off, which cancels it, as on a phone. Without an answer it closes by
// itself. After the confirmation it says what is happening until the device is off (or, should
// that fail, for a while).
ConfirmDialog {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // "": closed. "asking": the question stands. "leaving": confirmed, the device switches off.
    property string phase: ""
    readonly property bool screenOff: serviceState.device.screen === "off"

    function confirm() {
        phase = "leaving";
        actions.shutDown();
    }

    open: phase !== ""
    title: phase === "leaving" ? Texts.shuttingDown : Texts.shutdownQuestion
    text: phase === "leaving" ? "" : Texts.shutdownHint
    confirmLabel: Texts.shutdownConfirm
    destructive: true
    answerable: phase !== "leaving"
    onConfirmed: confirm()
    onCancelled: phase = ""
    onScreenOffChanged: {
        if (screenOff && phase === "asking")
            phase = "";
    }

    Connections {
        target: root.serviceState

        function onPowerButtonPressed() {
            if (root.phase === "")
                root.phase = "asking";
        }
    }

    // The service refused to switch off or did not answer: the stage says so, the announcement goes.
    Connections {
        target: root.actions

        function onFailed(message: string) {
            if (root.phase === "leaving")
                root.phase = "";
        }
    }

    Timer {
        objectName: "timeout"
        interval: root.phase === "leaving" ? Style.timeoutDialogAfterConfirm : Style.timeoutDialog
        running: root.open
        onTriggered: root.phase = ""
    }
}
