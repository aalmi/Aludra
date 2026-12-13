import QtQuick
import Frame
import Frame.Host

// The logo and its bar while the frame starts, and the logo alone while the device restarts or
// switches off. Before the display runs, the same
// picture stands in the framebuffer (frame_service/system/start_logo.py and start_picture.py):
// both take the pixels of start-logo.png and start-bar.png unscaled, centre the logo in the
// turned picture on whole screen pixels (rounding down), put the bar below it and fill it by
// the same rule: the time since the kernel started against how long a start takes, never past
// Style.startBarCap. So the first frame changes nothing on the screen, and the bar goes on from
// where it stood. Once the first photo is ready the bar runs full and the view fades into the
// slideshow. While the device leaves, the logo comes back without the bar and stays to the end.
Item {
    id: root

    // Screen pixels per layout point of the picture this lies in.
    property real pixelScale: 1
    // How long a start takes, in ms (ALUDRA_START_EXPECTED_MS).
    property int expectedMs: Style.startExpectedMs
    // The clock since the kernel started (`sinceBootMs()`). A check may put another one in.
    property var clock: MonotonicClock
    // Set by the owner: the picture behind is ready to be seen. The device restarts or switches off.
    property bool ready: false
    property bool leaving: false
    // "starting", "finishing" (bar running full, then fading out), "gone", "leaving".
    property string phase: "starting"
    // How full the bar is, 0 to 1. It never goes back. Set, not bound: a binding would follow the
    // clock back.
    property real progress: 0
    property double lastTick: Device.elapsedMs()
    readonly property int filledPx: progress <= 0 ? 0 : Math.min(Style.startBarWidthPx, Math.max(Style.startBarHeightPx, Math.floor(progress * Style.startBarWidthPx)))
    readonly property alias logo: logo
    readonly property alias bar: bar

    // The device said it would leave but is still there. The picture is shown again.
    signal stayed

    // How full the bar is by time alone, as start_logo.progress().
    function timed(): real {
        return Math.min(Style.startBarCap, Math.max(0, clock.sinceBootMs() / expectedMs));
    }

    function tick() {
        const now = Device.elapsedMs();
        const passed = Math.min(Style.paceStepProgressMs * 4, now - lastTick);
        lastTick = now;
        if (phase === "starting") {
            progress = Math.max(progress, timed());
            if (ready)
                phase = "finishing";
        } else if (phase === "finishing" && progress < 1) {
            progress = Math.min(1, progress + passed / Style.durationStartStep);
            if (progress >= 1)
                fadeOut.restart();
        }
    }

    function leave() {
        fadeOut.stop();
        phase = "leaving";
        fadeIn.restart();
    }

    visible: phase !== "gone"
    Component.onCompleted: progress = timed()
    onLeavingChanged: {
        if (leaving) {
            leave();
        } else if (phase === "leaving") {
            phase = "finishing";
            fadeOut.restart();
        }
    }

    Timer {
        objectName: "steps"
        interval: Style.paceStepProgressMs
        repeat: true
        running: root.phase === "starting" || (root.phase === "finishing" && root.progress < 1)
        onTriggered: root.tick()
    }

    // A start that does not get on hands the screen over all the same: the stage says what is
    // missing (no service, no photo).
    Timer {
        objectName: "patience"
        interval: root.phase === "leaving" ? Style.timeoutLeaving : Style.timeoutStart
        running: root.phase === "starting" || root.phase === "leaving"
        onTriggered: {
            const wasLeaving = root.phase === "leaving";
            root.phase = "finishing";
            if (wasLeaving) {
                fadeOut.restart();
                root.stayed();
            }
        }
    }

    SequentialAnimation {
        id: fadeOut

        PauseAnimation {
            duration: Style.delayStartHold
        }

        NumberAnimation {
            target: root
            property: "opacity"
            to: 0
            duration: Style.durationStartFade
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingStandard
        }

        ScriptAction {
            script: root.phase = "gone"
        }
    }

    NumberAnimation {
        id: fadeIn

        target: root
        property: "opacity"
        to: 1
        duration: Style.durationStartFade
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingStandard
    }

    // Takes every touch while it can be seen.
    MouseArea {
        anchors.fill: parent
    }

    // In screen pixels: the picture this lies in is scaled to layout points.
    Item {
        id: pixels

        readonly property int screenWidth: Math.round(root.width * root.pixelScale)
        readonly property int screenHeight: Math.round(root.height * root.pixelScale)

        width: screenWidth
        height: screenHeight
        scale: 1 / root.pixelScale
        transformOrigin: Item.TopLeft

        Rectangle {
            anchors.fill: parent
            color: Style.colorBackground
        }

        Image {
            id: logo

            x: Math.floor((pixels.screenWidth - width) / 2)
            y: Math.floor((pixels.screenHeight - height) / 2)
            source: "start-logo.png"
            smooth: false
        }

        // Put together from the strips of start-bar.png as start_picture.bar() does it: the
        // filled part with its round end, then the empty track.
        StartBar {
            id: bar

            x: Math.floor((pixels.screenWidth - width) / 2)
            y: logo.y + logo.height + Style.startBarGapPx
            filledPx: root.filledPx
            visible: root.phase !== "leaving"
        }
    }
}
