pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The pairing code: a
// phone asked to pair, the service made a code, the frame shows it until the phone has typed it,
// the code ends or "Abbrechen" closes it, which ends the code at once.
// Under the code a countdown says how long it is valid still. Its end is taken from the time left
// the service names (`remaining_ms`) on the clock that only goes forward, so setting the clock
// does not move it. At the end the box goes at once, without waiting for the service to say so.
// Steps 4 times a second while the box is open, rests otherwise.
// While the screen rests (night rest, switched off) the box waits under the black cover, so
// that the tap meant to wake the screen does not land on "Abbrechen". It appears once the
// screen is on.
ConfirmDialog {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    // True while the black cover of the night rest or of the power button lies over everything.
    property bool resting: false
    readonly property var pairing: serviceState.pairing
    readonly property string code: pairing.code ?? ""
    // A service that names no time left: the box stays until the service takes the code away.
    readonly property bool timed: typeof pairing.remaining_ms === "number"
    // When the code ends (Device.elapsedMs()), and how long it has left at the last step.
    property double endsAt: -Infinity
    property real leftMs: 0
    readonly property bool expired: timed && leftMs <= 0

    function step() {
        leftMs = Math.max(0, endsAt - Device.elapsedMs());
    }

    // Every new state of the code (another code, or the same one counted anew) starts it afresh.
    // Reads `pairing` itself: the binding of `timed` may not have followed yet.
    onPairingChanged: {
        const remaining = pairing.remaining_ms;
        endsAt = typeof remaining === "number" ? Device.elapsedMs() + remaining : -Infinity;
        step();
    }

    // Counted on to the moment the box appears: it shows the time left then, not an older one.
    onRestingChanged: step()
    open: code !== "" && !expired && !resting
    title: Texts.pairingTitle
    // "123 456": two groups read and typed more easily than six digits in a row.
    figure: code.length === 6 ? code.slice(0, 3) + Texts.thinSpace + code.slice(3) : code
    detail: timed ? countdown : null
    text: Texts.pairingHint
    confirmLabel: ""
    onCancelled: actions.cancelPairing()

    Component {
        id: countdown

        PairingCountdown {
            leftMs: root.leftMs
        }
    }

    Timer {
        interval: Style.countdownStepMs
        repeat: true
        running: root.open && root.timed
        onTriggered: root.step()
    }
}
