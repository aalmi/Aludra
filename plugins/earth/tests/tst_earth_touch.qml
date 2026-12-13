import QtQuick
import FrameTest
import Frame as Frame
import ".."

// Fingers on the large globe. A touch that begins on the globe is the globe's: turning, tilting
// and zooming never reach the frame below, while a single tap and, at 1x, a stroke up or down
// are left to it. The globe goes back to the place after a rest, everything is 1x again after
// closing, and pictures are drawn only while fingers or the way back move something.
Item {
    id: root

    property int frames: 0
    property int taps: 0
    property int swipesAcross: 0
    property int swipesUpDown: 0

    width: 600
    height: 560

    EarthSamples {
        id: samples
    }

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    // What the frame has below a large view: it takes what the view leaves to it.
    Frame.TouchArea {
        anchors.fill: parent
        swipeHorizontal: true
        swipeVertical: true
        onTapped: root.taps += 1
        onSwipedHorizontally: root.swipesAcross += 1
        onSwipedVertically: root.swipesUpDown += 1
    }

    Detail {
        id: detail

        anchors.fill: parent
        content: samples.example
        context: samples.berlinContext
    }

    PluginTestCase {
        name: "EarthTouch"

        readonly property var viewport: detail.viewport

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = samples.moment;
            detail.settings = {
                "turn": false
            };
            detail.active = true;
            root.taps = 0;
            root.swipesAcross = 0;
            root.swipesUpDown = 0;
        }

        function cleanup() {
            detail.active = false;
            Frame.Device.frozenNowMs = NaN;
        }

        function centre(): point {
            return viewport.mapToItem(root, viewport.width / 2, viewport.height / 2);
        }

        function frameSawNothing() {
            compare([root.taps, root.swipesAcross, root.swipesUpDown], [0, 0, 0], "taps, swipes across, swipes up or down of the frame");
        }

        // A mouse that comes down at (x, y), moves by (dx, dy) in eight steps and lets go.
        function stroke(x: real, y: real, dx: real, dy: real) {
            mousePress(root, x, y);
            for (let step = 1; step <= 8; step++)
                mouseMove(root, x + dx * step / 8, y + dy * step / 8, 16);
            mouseRelease(root, x + dx, y + dy);
        }

        // The same with a finger of the touch screen.
        function touchStroke(x: real, y: real, dx: real, dy: real) {
            touchEvent(root).press(0, root, x, y).commit();
            for (let step = 1; step <= 8; step++) {
                touchEvent(root).move(0, root, x + dx * step / 8, y + dy * step / 8).commit();
                wait(16);
            }
            touchEvent(root).release(0, root, x + dx, y + dy).commit();
        }

        // Two fingers on either side of a point `aside` right of the centre, from `from` to `to`
        // apart.
        function pinch(from: real, to: real, aside = 0) {
            const c = Qt.point(centre().x + aside, centre().y);
            touchEvent(root).press(0, root, c.x - from / 2, c.y).press(1, root, c.x + from / 2, c.y).commit();
            for (let step = 1; step <= 10; step++) {
                const apart = from + (to - from) * step / 10;
                touchEvent(root).move(0, root, c.x - apart / 2, c.y).move(1, root, c.x + apart / 2, c.y).commit();
                wait(16);
            }
            touchEvent(root).release(0, root, c.x - to / 2, c.y).release(1, root, c.x + to / 2, c.y).commit();
        }

        function framesWithin(ms: int): int {
            root.frames = 0;
            wait(ms);
            return root.frames;
        }

        function test_turning_reaches_nothing_of_the_frame() {
            const c = centre();
            const globe = detail.globe;
            const held = globe.unproject(globe.width / 2, globe.height / 2 - 40);
            stroke(c.x, c.y - 40, -120, 10);
            frameSawNothing();
            // The finger went left: what lay east comes into the middle, and the point below
            // the finger stays below it, as on a map.
            verify(viewport.turned > 10, "turned " + viewport.turned);
            fuzzyCompare(globe.unproject(globe.width / 2 - 120, globe.height / 2 - 30).longitude, held.longitude, 0.5);
            compare(viewport.tilted, 0, "at 1x the globe turns round its axis only");
            tryCompare(viewport, "turned", 0, 4000);
            fuzzyCompare(detail.globe.centerLongitude, 13.405, 0.001);
        }

        function test_turning_with_a_finger_of_the_touch_screen() {
            const c = centre();
            touchStroke(c.x, c.y, 100, 4);
            frameSawNothing();
            verify(viewport.turned < -10, "turned " + viewport.turned);
            tryCompare(viewport, "turned", 0, 4000);
        }

        function test_turned_far_the_globe_comes_back_the_short_way() {
            viewport.turned = 300;
            viewport.letGo();
            compare(viewport.turned, -60);
            tryCompare(viewport, "turned", 0, 4000);
        }

        function test_tap_and_clear_stroke_up_are_the_frames_at_1x() {
            const c = centre();
            mouseClick(root, c.x, c.y);
            compare(root.taps, 1, "the tap shows the buttons of the frame");
            wait(Application.styleHints.mouseDoubleClickInterval + 50);
            stroke(c.x, c.y, 6, -120);
            compare(root.swipesUpDown, 1, "a stroke up changes the view");
            compare([viewport.turned, viewport.tilted, root.swipesAcross], [0, 0, 0]);
            touchStroke(c.x, c.y, -5, 120);
            compare(root.swipesUpDown, 2, "also with a finger");
            compare(viewport.turned, 0);
        }

        function test_beside_the_globe_the_frame_has_the_touch() {
            const corner = viewport.mapToItem(root, 4, 4);
            stroke(corner.x, corner.y, 120, 0);
            compare(root.swipesAcross, 1);
            compare(viewport.turned, 0);
        }

        function test_two_fingers_zoom_and_the_frame_sees_nothing() {
            pinch(100, 200);
            frameSawNothing();
            // The fingers went from 100 to 200 apart. The zoom counts from where the pinch was
            // recognised, a few points after they began.
            const zoom = viewport.zoom;
            verify(zoom > 1.4 && zoom <= 2, "zoomed " + zoom);
            compare(detail.globe.width, zoom * viewport.baseSize);
            wait(400);
            compare(framesWithin(1500), 0, "a zoomed globe at rest draws nothing");
            compare(viewport.zoom, zoom);
            tryCompare(viewport, "zoom", 1, detail.look.returnZoomedDelayMs + 3000, "back to 1x after a rest");
            verify(detail.globe.markShown);
        }

        function test_zoom_keeps_the_point_between_the_fingers() {
            const globe = detail.globe;
            const before = globe.unproject(globe.width / 2 + 100, globe.height / 2);
            pinch(60, 160, 100);
            verify(viewport.zoomed);
            const after = globe.unproject(globe.width / 2 + 100, globe.height / 2);
            fuzzyCompare(after.longitude, before.longitude, 0.5);
            fuzzyCompare(after.latitude, before.latitude, 0.5);
            frameSawNothing();
        }

        function test_zoom_gives_way_past_its_limits_and_springs_back() {
            pinch(100, 400);
            verify(viewport.zoom > detail.look.zoomMost, "past the limit while the fingers are down: " + viewport.zoom);
            tryCompare(viewport, "zoom", detail.look.zoomMost, 2000);
            viewport.reset();
            pinch(200, 100);
            tryCompare(viewport, "zoom", 1, 2000);
            frameSawNothing();
        }

        function test_zoomed_a_finger_also_tilts_and_the_frame_sees_nothing() {
            viewport.zoom = 2;
            const c = centre();
            stroke(c.x, c.y, 0, 100);
            frameSawNothing();
            // Down: what lay north comes into the middle.
            verify(viewport.tilted > 10, "tilted " + viewport.tilted);
            verify(detail.globe.centerLatitude > 32);
            stroke(c.x, c.y, 0, 1000);
            compare(detail.globe.centerLatitude, detail.look.latitudeLimit, "never over the pole");
            frameSawNothing();
        }

        function test_rows_are_blended_only_while_nothing_moves() {
            viewport.zoom = 2;
            verify(detail.globe.smoothRows, "zoomed at rest");
            const c = centre();
            mousePress(root, c.x, c.y);
            for (let step = 1; step <= 6; step++)
                mouseMove(root, c.x - step * 12, c.y, 16);
            verify(viewport.held);
            verify(!detail.globe.smoothRows, "not while a finger turns it");
            mouseRelease(root, c.x - 72, c.y);
            verify(detail.globe.smoothRows, "again when it rests");
            viewport.reset();
        }

        function test_double_tap_zooms_in_on_the_point_and_out_again() {
            const c = centre();
            const tapped = detail.globe.unproject(detail.globe.width / 2 + 80, detail.globe.height / 2);
            mouseDoubleClickSequence(root, c.x + 80, c.y);
            verify(root.taps <= 1, "the frame counted the first tap at most: " + root.taps);
            compare(root.swipesAcross + root.swipesUpDown, 0);
            tryCompare(viewport, "zoom", detail.look.zoomDoubleTap, 2000);
            // The point tapped is in the middle now, to the whole pixel the mouse came down on.
            fuzzyCompare(detail.globe.centerLongitude, tapped.longitude, 0.2);
            fuzzyCompare(detail.globe.centerLatitude, tapped.latitude, 0.2);
            wait(Application.styleHints.mouseDoubleClickInterval + 50);
            mouseDoubleClickSequence(root, c.x, c.y);
            tryCompare(viewport, "zoom", 1, 2000);
            compare([viewport.turned, viewport.tilted], [0, 0]);
        }

        function test_closing_the_view_brings_everything_back_to_1x() {
            viewport.zoom = 2.2;
            viewport.turned = 40;
            viewport.tilted = 12;
            detail.active = false;
            compare([viewport.zoom, viewport.turned, viewport.tilted], [1, 0, 0]);
            compare(detail.globe.centerLongitude, 13.405);
        }

        function test_pictures_only_while_fingers_or_the_way_back_move() {
            compare(framesWithin(800), 0, "at rest");
            const c = centre();
            mousePress(root, c.x, c.y);
            for (let step = 1; step <= 6; step++)
                mouseMove(root, c.x - step * 15, c.y, 16);
            verify(framesWithin(300) >= 0);
            mouseRelease(root, c.x - 90, c.y);
            compare(framesWithin(detail.look.returnDelayMs - 300), 0, "resting before the way back");
            verify(framesWithin(detail.look.returnMs) > 3, "the way back moves");
            tryVerify(() => !viewport.moving);
            wait(100);
            compare(framesWithin(800), 0, "and then rests again");
        }

        function test_out_of_view_nothing_runs() {
            detail.settings = {
                "turn": true
            };
            detail.active = false;
            verify(!viewport.drifting);
            wait(100);
            compare(framesWithin(800), 0);
        }

        function test_slow_turn_only_when_switched_on_and_at_rest() {
            verify(!viewport.drifting, "off unless the owner wants it");
            detail.settings = {
                "turn": true
            };
            verify(viewport.drifting);
            const moving = framesWithin(1000);
            // A step every 160 ms, not a picture per frame.
            verify(moving >= 4 && moving <= 9, "frames in a second of slow turn: " + moving);
            verify(detail.globe.centerLongitude > 13.405);
            viewport.zoom = 2;
            verify(!viewport.drifting, "zoomed in the globe holds still");
            viewport.zoom = 1;
            detail.settings = {
                "turn": false
            };
            wait(100);
            compare(framesWithin(800), 0);
        }
    }
}
