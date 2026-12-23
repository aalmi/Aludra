import QtQuick
import QtTest
import Frame
import "../../../plugins/sky"

// The baked shaders really draw (run in a headless Wayland compositor with software GL): a
// picture gets its rounded corners, the moon is a lit sphere, and it turns only while in view, in
// steps: frames are counted where they reach the window.
Rectangle {
    id: root

    readonly property string service: "http://127.0.0.1:18042"
    property int frames: 0

    width: 400
    height: 200
    color: Style.colorBackground

    Component.onCompleted: Device.pixelScale = 1
    GraphicsInfo.onApiChanged: Device.shadersAvailable = GraphicsInfo.api !== GraphicsInfo.Software

    Connections {
        target: root.Window.window

        function onFrameSwapped() {
            root.frames += 1;
        }
    }

    SkyLook {
        id: look
    }

    RoundedImage {
        id: picture

        width: 200
        height: 200
        cover: true
        radius: 40
        source: root.service + "/api/v2/photos/000000000000000000000001/image?size=card"
    }

    MoonSphere {
        id: moon

        x: 200
        width: 200
        height: 200
        look: look
        phaseDegrees: 90
        stepMs: look.moonStepCardMs
    }

    TestCase {
        name: "Shaders"
        when: windowShown

        function brightness(image: var, x: int, y: int): real {
            const pixel = image.pixel(x, y);
            return pixel.r + pixel.g + pixel.b;
        }

        function test_shaders_are_in_use() {
            verify(Device.shadersAvailable, "this test needs a renderer with shaders");
        }

        function test_picture_has_rounded_corners() {
            tryVerify(() => picture.ready);
            wait(200);
            const image = grabImage(root);
            compare(brightness(image, 2, 2), 0, "outside the rounded corner the background shows");
            verify(brightness(image, 100, 100) > 0.5, "inside the picture shows");
        }

        function test_moon_is_lit_from_the_right_at_first_quarter() {
            tryVerify(() => moon.sphereReady);
            wait(200);
            const image = grabImage(root);
            const lit = brightness(image, 350, 100);
            const dark = brightness(image, 250, 100);
            verify(lit > 3 * dark, "right half " + lit + ", left half " + dark);
            compare(brightness(image, 203, 3), 0, "outside the disc nothing is drawn");
        }

        // The part of the picture around `towards` is enlarged, the corners stay on the screen.
        function test_zoom_changes_the_picture_but_not_its_place() {
            tryVerify(() => picture.ready);
            wait(200);
            const before = grabImage(root);
            picture.zoom = 1.5;
            wait(200);
            const after = grabImage(root);
            picture.zoom = 1;
            compare(brightness(after, 2, 2), 0, "the corner stays rounded where it was");
            let changed = 0;
            for (let x = 20; x < 180; x += 4) {
                for (let y = 20; y < 180; y += 4)
                    changed += Math.abs(brightness(before, x, y) - brightness(after, x, y)) > 0.02 ? 1 : 0;
            }
            verify(changed > 100, "points that changed: " + changed);
        }

        // Frames that reach the window in two seconds.
        function framesWhileWatching(): int {
            wait(300);
            root.frames = 0;
            wait(2000);
            return root.frames;
        }

        // One frame per step of the turn: about 10 a second as in the card, 30 as in the large
        // view, not one per frame of the display.
        function test_moon_turns_in_steps_only_while_in_view() {
            tryVerify(() => moon.sphereReady);
            moon.turning = false;
            compare(framesWhileWatching(), 0);
            moon.turning = true;
            for (const stepMs of [look.moonStepCardMs, look.moonStepLargeMs]) {
                moon.stepMs = stepMs;
                const frames = framesWhileWatching();
                const steps = 2000 / stepMs;
                verify(frames >= steps * 0.6 && frames <= steps * 1.3, "frames in 2 s with a step every " + stepMs + " ms: " + frames);
            }
            moon.turning = false;
        }
    }
}
