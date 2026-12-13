import QtQuick

// The one way of turning pages with the finger: the pages follow
// the finger one to one, give way like rubber past the first and the last page, and on release
// come to rest on the nearest page, or one page on when flicked. A critically damped spring takes
// the rest of the way, starting at the speed the finger let go with (as iOS does): no fixed
// duration, no swinging past the page. A swipe turns one page at most. A finger that comes down
// while the pages still move catches them where they are, so quick swipes one after the other
// turn a page each.
// `offset` is how far the pages stand away from `page`, in pages: +0.3 = the next page shows by 30 %.
Item {
    id: root

    // What has the pages: anything with `pages`, `page` and `turnPage(direction)` → bool. With
    // `pagesCircular` its pages are a circle, the first beside the last, and nothing gives way
    // like rubber unless there is only one page.
    property var target: null
    readonly property int count: target?.pages ?? 1
    readonly property int page: target?.page ?? 0
    readonly property bool circular: (target?.pagesCircular ?? false) && count > 1
    readonly property bool hasPrevious: circular || page > 0
    readonly property bool hasNext: circular || page < count - 1
    // Width of a page in layout points.
    property real span: 1
    property real offset: 0
    // Where the pages stand: `page` and the part of the way to the next or previous one.
    readonly property real position: page + offset
    // The finger holds the pages, or they are still on their way to rest.
    readonly property bool moving: offset !== 0 || held
    property bool held: false
    // `offset` when the finger came down.
    property real heldOffset: 0
    // The spring on its way to rest: where it began, at what speed (pages per second, + = towards
    // the next) and how long ago (s).
    property real springFrom: 0
    property real springSpeed: 0
    property real springTime: 0
    // Stiffness of the spring (1/s): critically damped with this response, it has done most of
    // its way after about two thirds of it.
    readonly property real springRate: 2 * Math.PI * 1000 / Style.pageSpringResponse

    // How far pages pulled `pull` pages past the end give way, in pages.
    function rubber(pull: real): real {
        return 1 - 1 / (pull * Style.pageRubberBand + 1);
    }

    // Where a critically damped spring let go at `from` with `speed` stands after `time` seconds,
    // and how fast it goes there (it comes to rest at 0).
    function springAt(from: real, speed: real, rate: real, time: real): real {
        return (from + (speed + rate * from) * time) * Math.exp(-rate * time);
    }

    function springSpeedAt(from: real, speed: real, rate: real, time: real): real {
        return (speed - rate * (speed + rate * from) * time) * Math.exp(-rate * time);
    }

    // The speed the spring starts with: the finger's, but not away from where it comes to rest and
    // not so fast that it would swing past it (and show what lies beyond the next page).
    function springStart(from: real, speed: real, rate: real): real {
        if (speed * from >= 0)
            return 0;
        return Math.max(-rate * Math.abs(from), Math.min(rate * Math.abs(from), speed));
    }

    // A finger came down: stops the pages where they are.
    function hold() {
        settle.stop();
        held = true;
        heldOffset = offset;
    }

    // The finger has moved `distance` layout points sideways since it came down (+ = right).
    function drag(distance: real) {
        const wanted = heldOffset - distance / Math.max(1, span);
        if (wanted > 0 && !hasNext)
            offset = rubber(wanted);
        else if (wanted < 0 && !hasPrevious)
            offset = -rubber(-wanted);
        else
            offset = Math.max(-1, Math.min(1, wanted));
    }

    // The finger lifted after `distancePx` screen pixels sideways, at the end at `speedPx` pixels
    // per ms (+ = right). Turns towards the nearest page or, flicked, one page on. The spring
    // starts at the speed of the finger.
    function release(distancePx: real, speedPx: real) {
        held = false;
        turn(towards(offset, heldOffset, distancePx, speedPx), -speedPx / Device.pixelScale / Math.max(1, span) * 1000);
    }

    // The page (-1, 0, +1 from `page`) the pages go to when the finger lifts at offset `at` after it
    // came down at offset `from`: the nearest one. A flick turns one page on from where the gesture
    // began, unless it goes back against the way the finger went.
    function towards(at: real, from: real, distancePx: real, speedPx: real): int {
        const flick = Math.abs(distancePx) > Style.flickMinDistancePx && Math.abs(speedPx) > Style.flickMinSpeedPxPerMs;
        const forward = speedPx < 0;
        let wanted = Math.round(at);
        if (flick && forward === (distancePx < 0))
            wanted = Math.round(from) + (forward ? 1 : -1);
        else if (flick)
            wanted = forward ? Math.ceil(at) : Math.floor(at);
        return Math.max(hasPrevious ? -1 : 0, Math.min(hasNext ? 1 : 0, wanted));
    }

    // Turns one page on (+1) or back (-1) and lets the pages move there. 0 lets them come to rest.
    function turnBy(direction: int) {
        hold();
        held = false;
        turn(direction, 0);
    }

    // The finger was taken away (a handler of the part took it over): back to rest, no turn.
    function drop() {
        held = false;
        turn(0, 0);
    }

    // Puts the pages at rest at once (another plugin is showing).
    function rest() {
        settle.stop();
        held = false;
        offset = 0;
    }

    // Turns by `direction` if the target lets it, and lets the spring bring the pages to rest from
    // where they stand, at `speed` pages per second.
    function turn(direction: int, speed: real) {
        if (direction !== 0 && target !== null && target.turnPage(direction))
            offset -= direction;
        springFrom = offset;
        springSpeed = springStart(offset, speed, springRate);
        springTime = 0;
        settle.restart();
    }

    // Follows the spring once per frame, by the time the frame took. It stops once it is all but
    // at rest, so that no frames are drawn for movements nobody can see.
    FrameAnimation {
        id: settle

        onTriggered: {
            root.springTime += Math.min(frameTime, Style.pageSpringLongestStep);
            const at = root.springAt(root.springFrom, root.springSpeed, root.springRate, root.springTime);
            const speed = root.springSpeedAt(root.springFrom, root.springSpeed, root.springRate, root.springTime);
            const points = Math.max(1, root.span);
            if (Math.abs(at) * points < Style.pageSpringRestPoints && Math.abs(speed) * points < Style.pageSpringRestSpeed) {
                root.offset = 0;
                stop();
            } else {
                root.offset = at;
            }
        }
    }
}
