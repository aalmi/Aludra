import QtQuick

// The one mechanism for touch: press feedback, tap, and swipes with
// an element that follows the finger. `held` is the press feedback. A card names itself as
// `dimTarget`, a button colours itself from `held`. The decision is taken on release. All
// thresholds count in screen pixels. Must not lie inside the element that follows the finger.
// The direction (sideways or up and down) is fixed after the first pixels and holds for the whole
// gesture. With `pagingHorizontal` the finger is handed on sideways as it goes, for `PageTrack`.
// It gives way to what lies above it: a handler of a part (DragHandler, PinchHandler ...) that
// takes the finger over before the direction is fixed here (10 pixels) cancels the touch, and then
// nothing happens here but springing back: no tap, no swipe, no page.
MouseArea {
    id: root

    // Dimmed while held and restored afterwards. Null for elements that show `held` themselves.
    property Item dimTarget: null
    // The item the press dimmed. Exactly this one is restored, also when `dimTarget` became another
    // one meanwhile (a card stack that turned under the finger): nothing else resets its opacity.
    property Item dimmed: null
    // True from the finger coming down until it lifts, the touch is taken away, or it wandered.
    property bool held: false
    // Directions in which a swipe turns something. The finger is followed only in these.
    property bool swipeHorizontal: false
    property bool swipeVertical: false
    property real verticalDistancePx: Style.swipeVerticalDistancePx
    // How far the followed element is shifted right now, in layout points.
    property real followX: 0
    property real followY: 0
    // Sideways the finger is handed on as it goes (`pageHeld`, `pageDragged`, `pageLetGo`) instead
    // of being followed and judged here.
    property bool pagingHorizontal: false

    property real startX: 0
    property real startY: 0
    property double startTime: 0
    // 0 = not decided yet, 1 = sideways, 2 = up or down. Fixed for the rest of the gesture.
    property int axis: 0
    // The touch held the pages (`pageHeld`): it ends with `pageLetGo` or `pageDropped`, also when
    // the swiping went off meanwhile (the pages dropped to one): the pages would stay shifted.
    property bool paging: false
    // The last points of the finger ({x, time}), for its speed when it lifts.
    property var trail: []

    signal tapped
    // `direction` +1: towards the next (finger moved left or up), -1: towards the previous.
    // `offset` is how far the followed element had been shifted when the finger lifted.
    signal swipedHorizontally(direction: int, offset: real)
    signal swipedVertically(direction: int, offset: real)
    // With `pagingHorizontal`: the finger came down. It moved `distance` layout points sideways
    // (+ = right). It lifted after `distancePx` screen pixels sideways at `speedPx` pixels per ms.
    // `pageLetGo` comes for every touch that began with `pageHeld`, with 0 if it did not go sideways.
    // `pageDropped` instead when the touch was taken away: the pages only come to rest.
    signal pageHeld
    signal pageDragged(distance: real)
    signal pageLetGo(distancePx: real, speedPx: real)
    signal pageDropped

    function follow(pixels: real): real {
        return Math.max(-Style.dragFollowMax, Math.min(Style.dragFollowMax, pixels * Style.dragFollowRatio));
    }

    function track(pixelsX: real, pixelsY: real) {
        if (Math.abs(pixelsX) >= Style.tapMaxDistancePx || Math.abs(pixelsY) >= Style.tapMaxDistancePx)
            held = false;
        // The element follows from the next movement on: a handler of a part that takes the finger
        // over on this one (it sees the movement after this area) leaves nothing moved here.
        if (axis === 0 && Math.max(Math.abs(pixelsX), Math.abs(pixelsY)) >= Style.dragStartDistancePx) {
            axis = Math.abs(pixelsX) > Math.abs(pixelsY) ? 1 : 2;
            return;
        }
        if (axis === 1 && swipeHorizontal && pagingHorizontal) {
            // The pages came only after the finger (a large view still filling them): held now.
            if (!paging) {
                paging = true;
                pageHeld();
            }
            pageDragged(pixelsX / Device.pixelScale);
        } else if (axis === 1 && swipeHorizontal)
            followX = follow(pixelsX);
        if (axis === 2 && swipeVertical)
            followY = follow(pixelsY);
    }

    function isSwipe(along: real, across: real, distance: real): bool {
        const speed = Math.abs(along) / Math.max(1, Device.elapsedMs() - startTime);
        const flick = Math.abs(along) > Style.flickMinDistancePx && speed > Style.flickMinSpeedPxPerMs;
        return Math.abs(along) > Math.abs(across) && (Math.abs(along) > distance || flick);
    }

    // Keeps the points of the last few `flickSampleMs`.
    function sample(x: real) {
        const now = Device.elapsedMs();
        trail = trail.filter(point => now - point.time <= 4 * Style.flickSampleMs).concat([
            {
                "x": x,
                "time": now
            }
        ]);
    }

    // Speed of the finger sideways at the end, in screen pixels per ms (+ = right): from the
    // latest point at least `flickSampleMs` old, so that one late step does not decide.
    function speedAt(x: real): real {
        const now = Device.elapsedMs();
        const older = trail.filter(point => now - point.time >= Style.flickSampleMs);
        const from = older.length > 0 ? older[older.length - 1] : trail[0];
        return from === undefined ? 0 : (x - from.x) * Device.pixelScale / Math.max(1, now - from.time);
    }

    function finish(pixelsX: real, pixelsY: real) {
        const wasHeld = held;
        held = false;
        if (paging)
            pageLetGo(axis === 1 ? pixelsX : 0, axis === 1 ? speedAt(startX + pixelsX / Device.pixelScale) : 0);
        const paged = paging;
        paging = false;
        if (wasHeld && Math.abs(pixelsX) < Style.tapMaxDistancePx && Math.abs(pixelsY) < Style.tapMaxDistancePx) {
            tapped();
        } else if (axis === 1 && swipeHorizontal && !paged && isSwipe(pixelsX, pixelsY, Style.swipeHorizontalDistancePx)) {
            const offset = followX;
            followX = 0;
            swipedHorizontally(pixelsX < 0 ? 1 : -1, offset);
        } else if (axis === 2 && swipeVertical && isSwipe(pixelsY, pixelsX, verticalDistancePx)) {
            const offset = followY;
            followY = 0;
            swipedVertically(pixelsY < 0 ? 1 : -1, offset);
        }
        springBack.restart();
    }

    onPressed: mouse => {
        Device.touched();
        springBack.stop();
        startX = mouse.x;
        startY = mouse.y;
        startTime = Device.elapsedMs();
        trail = [
            {
                "x": mouse.x,
                "time": startTime
            }
        ];
        axis = 0;
        held = true;
        paging = pagingHorizontal && swipeHorizontal;
        if (paging)
            pageHeld();
    }
    onPositionChanged: mouse => {
        sample(mouse.x);
        track((mouse.x - startX) * Device.pixelScale, (mouse.y - startY) * Device.pixelScale);
    }
    onReleased: mouse => finish((mouse.x - startX) * Device.pixelScale, (mouse.y - startY) * Device.pixelScale)
    onCanceled: {
        if (paging)
            pageDropped();
        paging = false;
        held = false;
        springBack.restart();
    }
    onHeldChanged: {
        if (!held) {
            if (dimmed !== null)
                restore.restart();
            return;
        }
        // An item still on its way back (it need not be the one pressed now) arrives first.
        restore.complete();
        dimmed = dimTarget;
        if (dimmed !== null)
            dimmed.opacity = Style.opacityCardPressed;
    }
    // The pressed item is no longer the one to dim: it goes back now, the new one was not pressed.
    onDimTargetChanged: {
        if (held && dimmed !== null && dimmed !== dimTarget)
            restore.restart();
    }

    NumberAnimation {
        id: restore

        target: root.dimmed
        property: "opacity"
        to: 1
        duration: Style.durationShort
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingStandard
    }

    NumberAnimation {
        id: springBack

        target: root
        properties: "followX,followY"
        to: 0
        duration: Style.durationSpringBack
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }
}
