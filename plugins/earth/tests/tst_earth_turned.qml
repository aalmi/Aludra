import QtQuick
import FrameTest
import Frame as Frame
import "../../../display/qml/app" as App
import ".."

// Fingers on the large globe of a picture that the frame turns (Surface, as on the tablet, which
// is built in upright and mostly shown turned): in every turn the point below the finger stays
// below it, turning and zooming never reach the frame below, and a stroke up at 1x still does.
// Touch points arrive in the coordinates of the screen, as on the device.
Item {
    id: root

    property int swipesAcross: 0
    property int swipesUpDown: 0

    width: 800
    height: 1280

    EarthSamples {
        id: samples
    }

    App.Surface {
        id: surface

        anchors.fill: parent
        pixelScale: 1.42

        // The frame below a large view, as in DetailView.
        Frame.TouchArea {
            anchors.fill: parent
            swipeHorizontal: true
            swipeVertical: true
            onSwipedHorizontally: root.swipesAcross += 1
            onSwipedVertically: root.swipesUpDown += 1
        }

        Detail {
            id: detail

            anchors.centerIn: parent
            width: 587
            height: 543
            content: samples.example
            context: samples.berlinContext
            settings: ({
                    "turn": false
                })
        }
    }

    PluginTestCase {
        name: "EarthTurned"

        readonly property var viewport: detail.viewport

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = samples.moment;
            detail.active = true;
            root.swipesAcross = 0;
            root.swipesUpDown = 0;
        }

        function cleanup() {
            detail.active = false;
            surface.turn = 0;
            Frame.Device.frozenNowMs = NaN;
        }

        function turnTo(turn: int) {
            detail.active = false;
            surface.turn = turn;
            tryCompare(surface, "shownTurn", turn);
            wait(50);
            detail.active = true;
        }

        // A point of the globe (its own coordinates) on the screen.
        function onScreen(x: real, y: real): point {
            return detail.globe.mapToItem(root, x, y);
        }

        // A finger that comes down on the globe at (x, y) of the globe and moves by (dx, dy) of
        // the picture (layout points), in screen coordinates as the touch screen sends them.
        function stroke(x: real, y: real, dx: real, dy: real) {
            const from = onScreen(x, y);
            touchEvent(root).press(0, root, from.x, from.y).commit();
            for (let step = 1; step <= 10; step++) {
                const at = onScreen(x + dx * step / 10, y + dy * step / 10);
                touchEvent(root).move(0, root, at.x, at.y).commit();
                wait(16);
            }
            const to = onScreen(x + dx, y + dy);
            touchEvent(root).release(0, root, to.x, to.y).commit();
        }

        function test_the_point_below_the_finger_stays_below_it_data(): var {
            return [0, 90, 180, 270].map(turn => ({
                        "tag": "turn " + turn,
                        "turn": turn
                    }));
        }

        function test_the_point_below_the_finger_stays_below_it(sample: var) {
            turnTo(sample.turn);
            const globe = detail.globe;
            const x = globe.width / 2 + 40;
            const y = globe.height / 2 + 30;
            const held = globe.unproject(x, y);
            // To the left: what lay east comes into view.
            stroke(x, y, -110, 0);
            compare([root.swipesAcross, root.swipesUpDown], [0, 0], "turn " + sample.turn + ": the frame saw no swipe");
            verify(viewport.turned > 10, "turn " + sample.turn + ": the globe turned east, by " + viewport.turned);
            const now = globe.unproject(x - 110, y);
            fuzzyCompare(now.longitude, held.longitude, 1, "turn " + sample.turn + ": the point stayed below the finger");
            compare(viewport.tilted, 0, "at 1x round the axis only");
            viewport.reset();
            // To the right: what lay west.
            stroke(x, y, 110, 4);
            verify(viewport.turned < -10, "turn " + sample.turn + ": west, by " + viewport.turned);
            compare([root.swipesAcross, root.swipesUpDown], [0, 0]);
            viewport.reset();
        }

        function test_zoomed_the_point_follows_the_finger_both_ways_data(): var {
            return test_the_point_below_the_finger_stays_below_it_data();
        }

        function test_zoomed_the_point_follows_the_finger_both_ways(sample: var) {
            turnTo(sample.turn);
            viewport.zoom = 2;
            const globe = detail.globe;
            const x = globe.width / 2;
            const y = globe.height / 2;
            const held = globe.unproject(x, y);
            stroke(x, y, 60, 80);
            compare([root.swipesAcross, root.swipesUpDown], [0, 0], "turn " + sample.turn + ": the frame saw no swipe");
            const now = globe.unproject(x + 60, y + 80);
            fuzzyCompare(now.longitude, held.longitude, 0.5, "turn " + sample.turn);
            fuzzyCompare(now.latitude, held.latitude, 0.5, "turn " + sample.turn);
            viewport.reset();
        }

        function test_two_fingers_keep_their_point_in_a_turned_picture() {
            for (const turn of [90, 270]) {
                turnTo(turn);
                const globe = detail.globe;
                // The fingers are placed on the view, which keeps its place while the globe grows.
                const x = viewport.width / 2 + 60;
                const y = viewport.height / 2;
                const held = globe.unproject(x - globe.x, y - globe.y);
                const at = dx => viewport.mapToItem(root, x + dx, y);
                const finger = step => 30 + 5 * step;
                touchEvent(root).press(0, root, at(-finger(0)).x, at(-finger(0)).y).press(1, root, at(finger(0)).x, at(finger(0)).y).commit();
                for (let step = 1; step <= 10; step++) {
                    touchEvent(root).move(0, root, at(-finger(step)).x, at(-finger(step)).y).move(1, root, at(finger(step)).x, at(finger(step)).y).commit();
                    wait(16);
                }
                touchEvent(root).release(0, root, at(-finger(10)).x, at(-finger(10)).y).release(1, root, at(finger(10)).x, at(finger(10)).y).commit();
                verify(viewport.zoom > 1.5, "turn " + turn + ": zoomed " + viewport.zoom);
                const now = globe.unproject(x - globe.x, y - globe.y);
                fuzzyCompare(now.longitude, held.longitude, 0.5, "turn " + turn);
                fuzzyCompare(now.latitude, held.latitude, 0.5, "turn " + turn);
                compare([root.swipesAcross, root.swipesUpDown], [0, 0]);
                viewport.reset();
            }
        }

        function test_stroke_up_at_1x_is_the_frames_in_every_turn() {
            for (const turn of [0, 90, 180, 270]) {
                turnTo(turn);
                const globe = detail.globe;
                stroke(globe.width / 2, globe.height / 2, 4, -120);
                compare(root.swipesUpDown, 1, "turn " + turn);
                compare(viewport.turned, 0, "turn " + turn);
                root.swipesUpDown = 0;
            }
        }
    }
}
