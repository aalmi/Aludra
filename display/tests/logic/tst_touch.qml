import QtQuick
import Frame
import ".."

// Touch on the home view: press feedback, taps, swipes with the element following the finger,
// and the controls that are only there after a tap.
Harness {
    id: harness

    FrameTestCase {
        name: "Touch"
        harness: harness

        // Places in screen pixels of the picture.
        readonly property point photo: Qt.point(430, 400)
        readonly property point stackCard: Qt.point(1060, 660)

        function init() {
            start({});
            stage.openedId = "";
            stage.controls.dismiss();
            stage.slideshow.paused = false;
            stage.slideshow.index = 0;
            stage.bar.stack.bring("stocks", 1, 0);
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
            tryVerify(() => stage.bar.stack.shownIds.length === 4);
        }

        function test_card_dims_while_pressed_and_recovers() {
            const card = cell("weather");
            mousePress(card);
            compare(card.face.opacity, Style.opacityCardPressed);
            mouseRelease(card);
            tryCompare(card.face, "opacity", 1);
        }

        function test_card_recovers_when_the_stack_turns_under_the_finger() {
            const stack = stage.bar.stack;
            const pressed = stack.cardOf("stocks").face;
            mousePress(harness, stackCard.x, stackCard.y);
            compare(pressed.opacity, Style.opacityCardPressed);
            stack.advance();
            verify(stack.frontId !== "stocks");
            const turnedId = stack.frontId;
            const turned = stack.frontCard.face;
            mouseRelease(harness, stackCard.x, stackCard.y);
            tryCompare(pressed, "opacity", 1);
            compare(turned.opacity, 1);
            // The release was a tap and may have opened the card now in front.
            stage.openedId = "";
            tryVerify(() => stack.shownIds.length === 4);
            stack.bring(turnedId, 1, 0);
            mousePress(harness, stackCard.x, stackCard.y);
            compare(turned.opacity, Style.opacityCardPressed, "the next press dims the card now in front");
            compare(pressed.opacity, 1);
            mouseMove(harness, stackCard.x + 60, stackCard.y, 50);
            mouseRelease(harness, stackCard.x + 60, stackCard.y);
            tryCompare(turned, "opacity", 1);
        }

        function test_tap_on_card_opens_large_view_and_photo_card_closes_it() {
            mouseClick(cell("weather"));
            compare(stage.detailId, "weather");
            tryVerify(() => stage.detail.settled);
            verify(!stage.photos.visible, "the large photo rests while a large view covers it");
            verify(!cell("weather").visible, "the card of the plugin shown large gives way");
            verify(stage.controls.shown, "opening by tap shows the buttons");
            mouseClick(harness, 1060, 290);
            compare(stage.detailId, "");
            tryVerify(() => stage.photos.visible);
        }

        function test_tap_on_clock_opens_it_and_clock_stays_in_the_bar() {
            mouseClick(cell("clock"));
            compare(stage.detailId, "clock");
            verify(cell("clock").visible);
        }

        function test_swipe_changes_photo_and_photo_follows_finger() {
            mousePress(harness, photo.x, photo.y);
            mouseMove(harness, photo.x - 60, photo.y, 50);
            mouseMove(harness, photo.x - 120, photo.y, 50);
            fuzzyCompare(stage.photos.front.dragOffset, -120 / harness.pixelScale, 0.01, "the photo follows the finger one to one");
            mouseRelease(harness, photo.x - 120, photo.y, Qt.LeftButton, Qt.NoModifier, 400);
            compare(stage.slideshow.index, 0, "let go slowly short of half: back");
            tryCompare(stage.photos.track, "offset", 0);
            drag(photo.x, photo.y, -150, 0, 120);
            compare(stage.slideshow.index, 1);
            tryVerify(() => stage.photos.pending < 0);
            drag(photo.x, photo.y, 150, 0, 120);
            compare(stage.slideshow.index, 0);
            verify(!stage.controls.shown, "a swipe is not a tap");
        }

        function test_short_slow_drag_springs_back() {
            mousePress(harness, photo.x, photo.y);
            mouseMove(harness, photo.x - 20, photo.y, 300);
            mouseMove(harness, photo.x - 40, photo.y, 300);
            mouseRelease(harness, photo.x - 40, photo.y);
            compare(stage.slideshow.index, 0);
            tryCompare(stage.photos.front, "dragOffset", 0);
        }

        function test_quick_flick_counts_as_swipe() {
            drag(photo.x, photo.y, -40, 0, 30);
            compare(stage.slideshow.index, 1);
        }

        function test_controls_appear_only_after_tap_and_leave_by_themselves() {
            tryCompare(stage.controlBar, "visible", false);
            mouseClick(harness, photo.x, photo.y);
            verify(stage.controls.shown);
            tryCompare(stage.controlBar, "opacity", 1);
            mouseClick(harness, photo.x, photo.y);
            verify(!stage.controls.shown);
            mouseClick(harness, photo.x, photo.y);
            wait(Style.timeoutControls + 300);
            verify(!stage.controls.shown);
            tryCompare(stage.controlBar, "visible", false);
        }

        // Taps the button of the control bar at `index`, counted from the left.
        function tapBarButton(index: int) {
            const x = Style.controlBarPadding + index * (Style.controlBarButtonSize + Style.controlBarSpacing) + Style.controlBarButtonSize / 2;
            const at = stage.controlBar.mapToItem(harness, x, stage.controlBar.height / 2);
            mouseClick(harness, at.x, at.y);
        }

        function test_control_bar_buttons() {
            stage.controls.show();
            tryCompare(stage.controlBar, "opacity", 1);
            wait(400);
            // From the left: previous, pause, next, pin. The settings are in the dock.
            tapBarButton(2);
            compare(stage.slideshow.index, 1);
            tapBarButton(0);
            compare(stage.slideshow.index, 0);
            tapBarButton(1);
            verify(stage.slideshow.paused);
            tapBarButton(1);
            verify(!stage.slideshow.paused);
            tapBarButton(3);
            tryVerify(() => stage.slideshow.pinned);
            compare(calls()[0], {
                "path": "/api/v2/slideshow",
                "body": {
                    "pinned": "000000000000000000000001"
                }
            });
            drag(photo.x, photo.y, -150, 0, 120);
            compare(stage.slideshow.index, 0, "a pinned photo stays");
            const settings = stage.dock.settingsButton;
            const at = settings.mapToItem(harness, settings.width / 2, settings.height / 2);
            mouseClick(harness, at.x, at.y);
            tryVerify(() => stage.covered, 5000, "the last symbol of the dock opens the settings");
            verify(!stage.controls.shown);
            stage.settingsOpen = false;
            tryVerify(() => !stage.sheet.visible);
        }

        function test_stack_swipe_changes_card() {
            const stack = stage.bar.stack;
            compare(stack.frontId, "stocks");
            drag(stackCard.x, stackCard.y, 0, -80, 120);
            compare(stack.frontId, "news");
            tryCompare(stack.cardOf("news"), "opacity", 1);
            tryCompare(stack.cardOf("stocks"), "visible", false);
            drag(stackCard.x, stackCard.y, 0, 80, 120);
            compare(stack.frontId, "stocks");
        }

        function test_sideways_swipe_on_news_card_turns_the_item() {
            const stack = stage.bar.stack;
            stack.bring("news", 1, 0);
            tryVerify(() => stack.frontCard !== null && stack.frontCard.pages === 5);
            const session = stage.catalog.entries.find(entry => entry.id === "news").session;
            const before = session.values.position ?? 0;
            drag(stackCard.x, stackCard.y, -120, 0, 120);
            compare(session.values.position, (before + 1) % 5);
            compare(stack.frontId, "news");
        }

        function test_tap_on_stack_opens_front_card() {
            mouseClick(harness, stackCard.x, stackCard.y);
            compare(stage.detailId, "stocks");
            tryVerify(() => !stage.bar.stack.shownIds.includes("stocks"), 5000, "a plugin shown large is missing in the stack");
        }
    }
}
