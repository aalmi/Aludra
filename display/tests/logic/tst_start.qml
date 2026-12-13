pragma ComponentBehavior: Bound
import QtQuick
import Frame
import ".."
import "../../qml/app"

// The start view on a screen built in upright like the tablet's (800 x 1280),
// turned by 270 as the tablet is: its first frame is pixel for pixel what start_logo.py wrote
// into the framebuffer before, logo and bar. The bar goes on with the time since the kernel
// started, never back and never past its cap, and runs full once the photo is ready. The view
// fades into the slideshow. While the device leaves the logo comes back without the bar.
Harness {
    id: harness

    // What frame_service/system/start_picture.py puts where on this screen (its test says the
    // same): the logo from (304, 544), the bar over the columns 226 to 231, rows 520 to 759.
    readonly property int logoLeft: 304
    readonly property int logoTop: 544
    readonly property int logoSize: 192
    readonly property int barLeft: 226
    readonly property int barTop: 520
    // The clock since the kernel started, as the checks set it.
    property real bootMs: 10000

    width: 800
    height: 1280

    // The view as Main.qml has it: in the turned and scaled picture, over everything.
    component StartSurface: Surface {
        readonly property alias view: view

        anchors.fill: parent
        turn: 270
        pixelScale: harness.pixelScale
        z: 10

        StartView {
            id: view

            anchors.fill: parent
            pixelScale: harness.pixelScale
            expectedMs: 20000
            clock: bootClock
        }
    }

    QtObject {
        id: bootClock

        function sinceBootMs(): real {
            return harness.bootMs;
        }
    }

    Component {
        id: viewComponent

        StartSurface {}
    }

    // The files as they are, unturned and unscaled, above the view but away from its picture.
    Image {
        id: logoFile

        y: 1000
        z: 20
        source: "../../qml/app/start-logo.png"
        smooth: false
    }

    Image {
        id: barFile

        x: 400
        y: 1000
        z: 20
        source: "../../qml/app/start-bar.png"
        smooth: false
    }

    FrameTestCase {
        id: test

        property StartSurface surface: null
        readonly property StartView view: surface?.view ?? null

        function init() {
            harness.bootMs = 10000;
            surface = createTemporaryObject(viewComponent, harness);
            verify(surface !== null);
        }

        // The grey start_picture.bar() gives the pixel (column, row) of a bar filled `filled` pixels.
        function barPixel(strips: var, filled: int, column: int, row: int): int {
            if (filled === 0)
                return strips.red(column, row);
            if (filled === 240)
                return strips.red(column, 12 + row);
            if (column < filled - 3)
                return strips.red(column, 6 + row);
            if (column < filled)
                return strips.red(240 - (filled - column), 6 + row);
            return strips.red(column, row);
        }

        function differences(screen: var, expected: var, count: int, at: var): int {
            let differing = 0;
            for (let index = 0; index < count; index++) {
                const [x, y, grey] = at(index, expected);
                if (screen.red(x, y) !== grey || screen.blue(x, y) !== grey)
                    differing += 1;
            }
            return differing;
        }

        function test_first_frame_is_the_framebuffer_picture() {
            waitForRendering(view);
            compare(view.filledPx, 120, "10 s of 20: half, as start_logo.progress()");
            const screen = grabImage(harness);
            const logo = grabImage(logoFile);
            const strips = grabImage(barFile);
            const size = harness.logoSize;
            compare(logo.width, size);
            compare(strips.height, 18);
            // Turned by 270: the top row of the picture runs down the screen at its right edge.
            // (The logo looks the same after a half turn: 90 and 270 differ only in where it lies.)
            const logoAt = (index, file) => {
                const row = Math.floor(index / size), column = index % size;
                return [harness.logoLeft + size - 1 - row, harness.logoTop + column, file.red(column, row)];
            };
            compare(differences(screen, logo, size * size, logoAt), 0, "pixels of the logo that differ");
            const barAt = (index, file) => {
                const row = Math.floor(index / 240), column = index % 240;
                return [harness.barLeft + 5 - row, harness.barTop + column, barPixel(file, 120, column, row)];
            };
            compare(differences(screen, strips, 240 * 6, barAt), 0, "pixels of the bar that differ");
            for (const [x, y] of [[harness.logoLeft - 1, harness.logoTop], [0, 0], [799, 1279], [harness.barLeft - 1, harness.barTop], [harness.barLeft + 6, harness.barTop + 239], [harness.barLeft, harness.barTop - 1]])
                compare(screen.pixel(x, y), Qt.rgba(0, 0, 0, 1), "black at " + x + ", " + y);
        }

        function test_full_and_empty_bars_are_the_strips() {
            view.phase = "held"; // the clock moves the bar no more
            view.progress = 1;
            waitForRendering(view);
            let screen = grabImage(harness);
            const strips = grabImage(barFile);
            const at = filled => (index, file) => {
                    const row = Math.floor(index / 240), column = index % 240;
                    return [harness.barLeft + 5 - row, harness.barTop + column, barPixel(file, filled, column, row)];
                };
            compare(differences(screen, strips, 240 * 6, at(240)), 0, "full");
            view.progress = 0;
            waitForRendering(view);
            screen = grabImage(harness);
            compare(differences(screen, strips, 240 * 6, at(0)), 0, "empty");
        }

        function test_bar_goes_with_the_time_never_back_never_past_its_cap() {
            harness.bootMs = 12500;
            tryCompare(view, "filledPx", 150);
            harness.bootMs = 11500; // a clock read a little early changes nothing
            wait(200);
            compare(view.filledPx, 150);
            harness.bootMs = 60000;
            tryCompare(view, "progress", Style.startBarCap);
            compare(view.filledPx, 216);
            compare(view.phase, "starting");
        }

        function test_ready_runs_full_and_hands_over() {
            view.ready = true;
            tryCompare(view, "phase", "finishing", 1000);
            tryCompare(view, "filledPx", Style.startBarWidthPx, 3000);
            tryVerify(() => !view.visible, 3000);
            compare(view.phase, "gone");
        }

        function test_bar_lies_below_the_logo() {
            const logo = view.logo.mapToItem(harness, 0, 0, view.logo.width, view.logo.height);
            const bar = view.bar.mapToItem(harness, 0, 0, view.bar.width, view.bar.height);
            // Turned by 270, "below" is to the left on the screen.
            fuzzyCompare(logo.x - (bar.x + bar.width), Style.startBarGapPx, 0.01);
            fuzzyCompare(bar.x, harness.barLeft, 0.01);
            fuzzyCompare(bar.y, harness.barTop, 0.01);
        }

        function test_a_start_without_end_hands_over_all_the_same() {
            findChild(view, "patience").triggered();
            tryVerify(() => !view.visible, 5000);
        }

        function test_leaving_shows_the_logo_without_bar_to_the_end() {
            view.ready = true;
            tryVerify(() => !view.visible, 5000);
            view.leaving = true;
            verify(view.visible);
            tryCompare(view, "opacity", 1, 3000);
            verify(!view.bar.visible);
            compare(view.phase, "leaving");
            // Still there after the device should have gone: the picture comes back, and the next
            // wish to leave shows the logo again.
            view.stayed.connect(() => view.leaving = false);
            findChild(view, "patience").triggered();
            tryVerify(() => !view.visible, 3000);
            verify(!view.leaving);
            view.leaving = true;
            tryCompare(view, "opacity", 1, 3000);
        }

        function test_switching_off_on_the_screen_is_leaving() {
            surface.visible = false;
            harness.serviceState.leaving = false;
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            harness.holdPowerButton();
            tryCompare(harness.powerDialog, "phase", "asking", 2000);
            const button = harness.powerDialog.confirmButton;
            const where = button.mapToItem(harness, button.width / 2, button.height / 2);
            mouseClick(harness, where.x, where.y);
            tryVerify(() => harness.serviceState.leaving, 3000);
            harness.powerDialog.phase = "";
            harness.serviceState.leaving = false;
        }

        name: "Start"
        harness: harness
    }
}
