import QtQuick
import Frame

// The large globe and what fingers do with it (README.md, "Touch"). A touch that begins on the
// disc belongs to the globe: one finger sideways turns it, two fingers zoom it between 1 and
// `zoomMost`, a double tap zooms in on the point tapped or back out, and zoomed in a finger also
// tilts it north and south. The handlers take the touch from the frame as soon as they know it is
// theirs, so the frame never sees the swipe. Left to the frame are a single tap (it shows the
// buttons) and, at 1x, a stroke that goes clearly up or down (it changes the view): the globe
// has nothing to do with either there. After the fingers let go the globe goes back to the place
// at 1x: soon when it was only turned, after a longer rest when it was zoomed. Nothing is drawn
// while nothing is touched or moving back.
Item {
    id: root

    required property EarthLook look
    required property EarthModel earth
    property bool active: false
    // The slow turn of the setting `turn`.
    property bool drift: false

    property real zoom: 1
    // How far fingers turned the globe away from the place (degrees east) and tilted it (north).
    property real turned: 0
    property real tilted: 0
    // How far the slow turn has brought it.
    property real drifted: 0
    // At 1x a stroke went up or down first: it is the frame's until the finger lifts.
    property bool leftToFrame: false
    // Sideways in the picture is sideways on the screen (not up and down): the frame may show the
    // picture turned by a quarter, and the drag handler measures its axes on the screen.
    property bool acrossOnScreen: true
    // After one tap a second press belongs to the globe (it may be a double tap).
    property bool tapArmed: false
    // The point of the map that the finger took hold of, and where the finger was last.
    property var heldPoint: null
    property point lastPosition: Qt.point(0, 0)
    property real pinchFrom: 1

    // A picture of the earth: the same in every language, never mirrored.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    readonly property real baseSize: Math.max(0, Math.min(width, height))
    readonly property bool zoomed: zoom > 1 + zoomTolerance
    readonly property bool held: drag.active || pinch.active
    readonly property bool moving: travel.running
    readonly property bool atHome: !zoomed && Math.abs(turned) < angleTolerance && Math.abs(tilted) < angleTolerance
    readonly property bool drifting: active && drift && !held && !moving && atHome
    readonly property alias globe: globe
    readonly property real zoomTolerance: 0.001
    readonly property real angleTolerance: 0.001
    readonly property real degreesPerRadian: 180 / Math.PI
    readonly property real fullTurn: 360

    // The zoom shown for what the fingers ask: past either end only a share of the way.
    function given(asked: real): real {
        if (asked > look.zoomMost)
            return look.zoomMost + (asked - look.zoomMost) * look.zoomGive;
        return asked < 1 ? 1 - (1 - asked) * look.zoomGive : asked;
    }

    // The tilt that keeps the centre of the globe within `latitudeLimit`.
    function limitedTilt(wanted: real): real {
        const home = globe.homeLatitude;
        return Math.max(-look.latitudeLimit - home, Math.min(look.latitudeLimit - home, wanted));
    }

    // Moves zoom, turn and tilt to where they are wanted, in one calm movement.
    function travelTo(zoomTo: real, turnTo: real, tiltTo: real, duration: int) {
        rest.stop();
        travel.stop();
        zoomStep.to = zoomTo;
        turnStep.to = turnTo;
        tiltStep.to = tiltTo;
        zoomStep.duration = duration;
        turnStep.duration = duration;
        tiltStep.duration = duration;
        travel.start();
    }

    // The fingers let go: back to the limits of the zoom, then after a rest back to the place.
    function letGo() {
        turned = earth.wrapped(turned);
        const zoomTo = Math.max(1, Math.min(look.zoomMost, zoom));
        if (zoomTo !== zoom)
            travelTo(zoomTo, turned, tilted, Style.durationSpringBack);
        restFrom(zoomTo);
    }

    function restFrom(zoomTo: real) {
        rest.interval = zoomTo > 1 + zoomTolerance ? look.returnZoomedDelayMs : look.returnDelayMs;
        rest.restart();
    }

    function goHome() {
        turned = earth.wrapped(turned);
        if (!atHome)
            travelTo(1, 0, 0, look.returnMs);
    }

    // A double tap: in on the point tapped, or back out to the place.
    function zoomAt(x: real, y: real) {
        if (zoomed) {
            turned = earth.wrapped(turned);
            travelTo(1, 0, 0, look.zoomMs);
            return;
        }
        const tapped = globe.unproject(x - globe.x, y - globe.y);
        const turnTo = tapped.visible ? turned + earth.wrapped(tapped.longitude - globe.centerLongitude) : turned;
        const tiltTo = tapped.visible ? limitedTilt(tilted + tapped.latitude - globe.centerLatitude) : tilted;
        travelTo(look.zoomDoubleTap, turnTo, tiltTo, look.zoomMs);
        restFrom(look.zoomDoubleTap);
    }

    // Turns (and zoomed in: tilts) the globe so that a point of the map lies below (x, y) of
    // this item again. Turn and tilt act on each other on a sphere: two rounds of correction
    // bring it there to within a fraction of a degree. False where (x, y) is beside the disc.
    function bringBelow(held: var, x: real, y: real): bool {
        for (let round = 0; round < 2; round++) {
            const now = globe.unproject(x - globe.x, y - globe.y);
            if (!now.visible)
                return false;
            turned += earth.wrapped(held.longitude - now.longitude);
            if (zoomed)
                tilted = limitedTilt(tilted + held.latitude - now.latitude);
        }
        return true;
    }

    // Zooms to `wanted` so that the point below (x, y) stays there, as below the fingers.
    function zoomAround(wanted: real, x: real, y: real) {
        const held = globe.unproject(x - globe.x, y - globe.y);
        zoom = wanted;
        if (held.visible)
            bringBelow(held, x, y);
    }

    // A finger took hold of the globe at (x, y), where it came down.
    function hold(x: real, y: real) {
        const below = globe.unproject(x - globe.x, y - globe.y);
        heldPoint = below.visible ? below : null;
        lastPosition = Qt.point(x, y);
    }

    // The finger is at (x, y) now: the point it took hold of follows it, as on a map. Where that
    // cannot be (the finger went past the rim), the globe turns by the way of the finger on
    // the sphere instead.
    function follow(x: real, y: real) {
        if (heldPoint === null || !bringBelow(heldPoint, x, y)) {
            const radius = Math.max(1, globe.diameter / 2);
            turned -= (x - lastPosition.x) / radius * degreesPerRadian;
            if (zoomed)
                tilted = limitedTilt(tilted + (y - lastPosition.y) / radius * degreesPerRadian);
        }
        lastPosition = Qt.point(x, y);
    }

    function reset() {
        rest.stop();
        travel.stop();
        zoom = 1;
        turned = 0;
        tilted = 0;
        drifted = 0;
    }

    onActiveChanged: {
        if (!active)
            reset();
    }

    clip: true

    Timer {
        id: rest

        onTriggered: root.goHome()
    }

    ParallelAnimation {
        id: travel

        NumberAnimation {
            id: zoomStep

            target: root
            property: "zoom"
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            id: turnStep

            target: root
            property: "turned"
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            id: tiltStep

            target: root
            property: "tilted"
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    // The slow turn, a setting that is off unless the owner wants it: one small step at a time,
    // only while the globe rests at its place. What it costs on the device is not measured.
    Timer {
        interval: root.look.turnStepMs
        repeat: true
        running: root.drifting
        onTriggered: root.drifted = (root.drifted + root.look.turnStepDegrees) % root.fullTurn
    }

    // The tap window of a double tap is the one of the platform.
    Timer {
        id: tapWindow

        interval: Application.styleHints.mouseDoubleClickInterval
        onTriggered: root.tapArmed = false
    }

    EarthGlobe {
        id: globe

        x: (root.width - width) / 2
        y: (root.height - height) / 2
        width: root.baseSize * root.zoom
        height: width
        look: root.look
        earth: root.earth
        turned: root.turned + root.drifted
        tilted: root.tilted
        // Blended rows only at rest: while fingers or the way back move the globe, half the
        // reads of a map per pixel.
        smoothRows: (root.zoomed || root.tilted !== 0) && !root.held && !root.moving
    }

    // Takes touches only where the disc is.
    Item {
        id: disc

        anchors.fill: parent
        containmentMask: QtObject {
            function contains(point: point): bool {
                const radius = globe.diameter / 2;
                return Math.hypot(point.x - root.width / 2, point.y - root.height / 2) <= radius;
            }
        }

        // Watches every touch on the disc: at 1x a stroke that goes clearly up or down (in the
        // picture) is left to the frame, before the globe would take it.
        PointHandler {
            id: watch

            onActiveChanged: {
                if (active) {
                    const across = disc.mapToItem(null, 1, 0);
                    const origin = disc.mapToItem(null, 0, 0);
                    root.acrossOnScreen = Math.abs(across.x - origin.x) >= Math.abs(across.y - origin.y);
                } else {
                    root.leftToFrame = false;
                }
            }
            onPointChanged: {
                if (!active || root.zoomed || drag.active)
                    return;
                const dx = Math.abs(point.position.x - point.pressPosition.x) * Device.pixelScale;
                const dy = Math.abs(point.position.y - point.pressPosition.y) * Device.pixelScale;
                if (dy >= root.look.verticalAfterPx && dy > root.look.clearlyVertical * dx)
                    root.leftToFrame = true;
            }
        }

        // One finger: takes the touch from the frame once it has gone `holdAfterPx` sideways
        // (zoomed in: any way), and from then on the point below it follows it. The handler
        // measures its axes and its translation on the screen, which the frame may show turned:
        // at 1x the axis that is sideways in the picture is chosen at the press (`watch`), and
        // positions come from `centroid`, which is in the coordinates of this item.
        DragHandler {
            id: drag

            target: null
            enabled: !root.leftToFrame
            minimumPointCount: 1
            maximumPointCount: 1
            dragThreshold: root.look.holdAfterPx
            xAxis.enabled: root.zoomed || root.acrossOnScreen
            yAxis.enabled: root.zoomed || !root.acrossOnScreen
            onActiveChanged: {
                if (active) {
                    rest.stop();
                    travel.stop();
                    root.hold(centroid.pressPosition.x, centroid.pressPosition.y);
                    root.follow(centroid.position.x, centroid.position.y);
                    Device.touched();
                } else {
                    root.letGo();
                }
            }
            onCentroidChanged: {
                if (active)
                    root.follow(centroid.position.x, centroid.position.y);
            }
        }

        // Two fingers zoom around the point between them. Past the limits the globe gives only
        // a little and springs back.
        PinchHandler {
            id: pinch

            target: null
            rotationAxis.enabled: false
            xAxis.enabled: false
            yAxis.enabled: false
            onActiveChanged: {
                if (active) {
                    rest.stop();
                    travel.stop();
                    root.pinchFrom = root.zoom;
                    Device.touched();
                } else {
                    root.letGo();
                }
            }
            onActiveScaleChanged: {
                if (active)
                    root.zoomAround(root.given(root.pinchFrom * activeScale), centroid.position.x, centroid.position.y);
            }
        }

        // A single tap stays the frame's (it shows the buttons). After it, for the time of a
        // double tap, the next press is the globe's alone, and its tap is the double tap, so the
        // frame never counts the second tap. (TapHandler counts its taps anew when its policy
        // changes, so the double tap is told here, not by `doubleTapped`.)
        TapHandler {
            gesturePolicy: root.tapArmed ? TapHandler.WithinBounds : TapHandler.DragThreshold
            onTapped: (eventPoint, button) => {
                if (root.tapArmed) {
                    root.tapArmed = false;
                    tapWindow.stop();
                    root.zoomAt(eventPoint.position.x, eventPoint.position.y);
                } else {
                    root.tapArmed = true;
                    tapWindow.restart();
                }
            }
        }
    }
}
