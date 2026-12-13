import QtQuick
import Frame
import Frame.Host

// Black over everything while the screen rests, and the panel switched off behind it (on the
// tablet the backlight does not go off on its own).
// In the night rest a tap takes it away at once and asks the service to wake the screen for a
// while. That tap triggers nothing underneath. Switched off with the power button, only the
// button switches the screen on again: a tap is taken and does nothing, so nothing comes on by
// mistake.
Item {
    id: root

    property ServiceState serviceState
    property ServiceActions actions
    readonly property bool night: serviceState.device.night === true
    readonly property bool switchedOff: serviceState.device.screen === "off"
    // The user tapped the cover away. It comes back when the waking time is over.
    property bool dismissed: false
    // True while the black cover hides everything. Everything underneath then rests.
    readonly property bool covering: switchedOff || (night && !dismissed)
    readonly property alias power: power

    visible: covering || guard.running
    onNightChanged: {
        if (!night)
            dismissed = false;
    }

    Rectangle {
        anchors.fill: parent
        visible: root.covering
        color: Style.colorBackground
    }

    // Off once the black cover has reached the panel. On in the same moment the cover goes, so
    // before the first frame of the picture: the tap that woke it loses nothing. Touch still
    // arrives while the panel is off.
    ScreenPower {
        id: power

        lit: !root.covering
        window: root.Window.window
    }

    MouseArea {
        anchors.fill: parent
        onPressed: {
            if (!root.covering || root.switchedOff)
                return;
            root.dismissed = true;
            root.actions.wake();
            guard.restart();
            again.restart();
        }
    }

    // For a moment after waking, touches still end here.
    Timer {
        id: guard

        interval: Style.wakeTapGuard
    }

    Timer {
        id: again

        interval: Style.nightWakeDuration
        onTriggered: root.dismissed = false
    }
}
