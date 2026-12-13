import QtQuick
import Frame
import ".."

// The picture higher than wide (800 x 1280): where the areas lie, how the bar hands out its room,
// the gestures, and that a standing picture costs nothing here either.
Harness {
    id: harness

    width: 800
    height: 1280

    FrameTestCase {
        name: "Portrait"
        harness: harness

        readonly property Arrangement shape: Style.arrangementPortrait
        readonly property var standing: ({
                "only": ["clock", "weather"],
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 1,
                            "revision": 3
                        }
                    }
                }
            })

        function fresh(scenario: var) {
            start(scenario);
            stage.openedId = "";
            stage.settingsOpen = false;
            stage.controls.dismiss();
            stage.slideshow.paused = false;
            stage.slideshow.index = 0;
            tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
            arranged();
        }

        function box(item: Item): rect {
            return item.mapToItem(stage, 0, 0, item.width, item.height);
        }

        // The middle of an item in screen pixels.
        function middle(item: Item): point {
            return item.mapToItem(harness, item.width / 2, item.height / 2);
        }

        function tap(item: Item) {
            const at = middle(item);
            mouseClick(harness, at.x, at.y);
        }

        function test_areas_lie_as_section_7_1_says() {
            fresh({});
            verify(Device.portrait);
            compare(Style.arrangement, shape);
            compare(box(stage.bar), Qt.rect(0, stage.height - shape.barSize, stage.width, shape.barSize));
            compare(box(stage.photos), Qt.rect(Style.photoMargin, Style.photoMargin, stage.width - 2 * Style.photoMargin, stage.height - shape.barSize - Style.photoMargin));
            compare(stage.photos.radius, Style.radiusPhoto);
        }

        function test_without_widgets_the_photo_fills_the_screen() {
            fresh({
                "only": []
            });
            verify(!stage.bar.visible);
            compare(box(stage.photos), Qt.rect(0, 0, stage.width, stage.height));
            compare(stage.photos.radius, 0);
        }

        function test_parts_stand_side_by_side_at_full_height() {
            fresh({});
            // The stack fills after the cards and the bar measures again after it: wait for that.
            tryVerify(() => stage.bar.stack.present && stage.bar.compact, 10000, "the stack is in the bar");
            arranged();
            const top = stage.height - shape.barSize + shape.barPaddingInner;
            const height = shape.barSize - shape.barPaddingInner - shape.barPaddingOuter;
            const clock = box(cell("clock"));
            const weather = box(cell("weather"));
            const stack = box(stage.bar.stack);
            for (const part of [clock, weather, stack]) {
                compare(part.y, top);
                compare(part.height, height);
            }
            compare(clock.x, shape.barPaddingStart);
            fuzzyCompare(weather.x, clock.x + clock.width + shape.barSpacing, 0.01);
            fuzzyCompare(stack.x, weather.x + weather.width + shape.barSpacing, 0.01);
            fuzzyCompare(stack.x + stack.width, stage.width - shape.barPaddingEnd, 0.01);
            verify(stage.bar.compact, "next to clock and stack the weather takes its smallest width");
            verify(stack.width >= 120, "the stack keeps a width its cards can use: " + stack.width);
        }

        function test_without_clock_the_cards_begin_after_the_strip_of_the_settings_symbol() {
            fresh({
                "plugins": {
                    "clock": {
                        "enabled": false
                    }
                }
            });
            compare(box(cell("weather")).x, shape.barPaddingStartWithoutHeader);
            verify(!stage.bar.compact, "without the clock there is room for the width the weather asks for");
        }

        function test_card_that_stands_alone_takes_the_room_that_is_left() {
            fresh({
                "only": ["clock", "weather"]
            });
            const weather = box(cell("weather"));
            fuzzyCompare(weather.x + weather.width, stage.width - shape.barPaddingEnd, 0.01);
        }

        function test_side_of_the_bar_changes_nothing() {
            fresh({});
            const right = [box(stage.bar), box(stage.photos), box(cell("clock")), box(cell("weather")), box(stage.bar.stack)];
            fresh({
                "state": {
                    "layout": {
                        "bar_side": "left"
                    }
                }
            });
            compare([box(stage.bar), box(stage.photos), box(cell("clock")), box(cell("weather")), box(stage.bar.stack)], right);
        }

        function test_tap_on_photo_shows_control_bar_above_the_dock() {
            fresh({});
            tap(stage.photos);
            verify(stage.controls.shown);
            tryCompare(stage.controlBar, "opacity", 1);
            tryCompare(stage.dock, "opacity", 1);
            const bar = box(stage.controlBar);
            const dock = box(stage.dock);
            const photos = box(stage.photos);
            fuzzyCompare(bar.x + bar.width / 2, photos.x + photos.width / 2, 0.5);
            fuzzyCompare(dock.x + dock.width / 2, photos.x + photos.width / 2, 0.5);
            fuzzyCompare(dock.y + dock.height, photos.y + photos.height - Style.dockOffset, 0.5);
            fuzzyCompare(bar.y + bar.height, dock.y - Style.dockGap, 0.5);
            const settings = stage.dock.settingsButton;
            const at = settings.mapToItem(harness, settings.width / 2, settings.height / 2);
            mouseClick(harness, at.x, at.y);
            verify(stage.settingsOpen, "the settings symbol of the dock opens the settings");
            stage.settingsOpen = false;
        }

        function test_the_dock_with_every_widget_fits_on_the_photo() {
            fresh({
                "only": ["clock", "weather", "stocks", "news", "waste", "sky", "rain", "fuel", "countdown", "earth", "nightsky"]
            });
            stage.controls.show();
            tryCompare(stage.dock, "opacity", 1);
            verify(stage.dock.entries.length >= 6, "many widgets have a symbol");
            const dock = box(stage.dock);
            const photos = box(stage.photos);
            verify(dock.x >= photos.x && dock.x + dock.width <= photos.x + photos.width, "the dock stays on the photo");
            const settings = box(stage.dock.settingsButton);
            verify(settings.x + settings.width <= photos.x + photos.width, "the settings symbol stays in sight");
        }

        function test_swipe_changes_photo() {
            fresh({});
            const at = middle(stage.photos);
            drag(at.x, at.y, -150, 0, 120);
            compare(stage.slideshow.index, 1);
            tryVerify(() => stage.photos.pending < 0);
            drag(at.x, at.y, 150, 0, 120);
            compare(stage.slideshow.index, 0);
            verify(!stage.controls.shown, "a swipe is not a tap");
        }

        function test_stack_swipe_changes_card_and_tap_opens_it() {
            fresh({});
            const stack = stage.bar.stack;
            tryVerify(() => stack.shownIds.length === 4);
            stack.bring("stocks", 1, 0);
            const at = middle(stack);
            drag(at.x, at.y, 0, -80, 120);
            compare(stack.frontId, "news");
            drag(at.x, at.y, 0, 80, 120);
            compare(stack.frontId, "stocks");
            mouseClick(harness, at.x, at.y);
            compare(stage.detailId, "stocks");
        }

        function test_tap_on_card_opens_large_view_over_the_photo_area_and_photo_card_closes_it() {
            fresh({});
            tap(cell("weather"));
            compare(stage.detailId, "weather");
            tryVerify(() => stage.detail.settled);
            compare(box(stage.detail), box(stage.photos));
            verify(!cell("weather").visible, "the card of the plugin shown large gives way");
            compare(stage.bar.photoCard.width, Style.photoCardSize);
            tap(stage.bar.photoCard);
            compare(stage.detailId, "");
            tryVerify(() => cell("weather").visible);
        }

        function test_crowded_bar_puts_the_weather_into_the_stack_and_takes_it_out_again() {
            fresh({});
            const stack = stage.bar.stack;
            tryVerify(() => stack.shownIds.length === 4);
            const news = stack.cardOf("news");
            stage.open("stocks");
            verify(stage.bar.crowded);
            tryCompare(stack, "shownIds", ["weather", "news", "waste", "sky"]);
            compare(stack.frontId, "weather", "the card that joined lies in front");
            compare(cell("weather"), null);
            compare(stack.cardOf("news"), news, "the cards of the stack stay the same");
            made();
            const clock = box(cell("clock"));
            const photo = box(stage.bar.photoCard);
            fuzzyCompare(photo.x, clock.x + clock.width + shape.barSpacing, 0.01);
            fuzzyCompare(box(stack).x, photo.x + photo.width + shape.barSpacing, 0.01);
            stage.close();
            verify(!stage.bar.crowded);
            tryCompare(stack, "shownIds", ["stocks", "news", "waste", "sky"]);
            tryVerify(() => cell("weather") !== null && cell("weather").visible);
        }

        function test_bar_with_room_keeps_the_weather_at_its_place() {
            fresh({
                "plugins": {
                    "clock": {
                        "enabled": false
                    }
                }
            });
            stage.open("stocks");
            verify(!stage.bar.crowded);
            made();
            verify(cell("weather").visible);
            const stack = box(stage.bar.stack);
            verify(stack.width >= shape.stackMinSize, "the stack has room: " + stack.width);
        }

        function test_pages_of_a_large_view_follow_the_finger_with_dots_at_the_bottom() {
            fresh({});
            stage.open("news");
            tryVerify(() => stage.detail.settled);
            const dots = stage.detail.pageDots;
            tryVerify(() => dots.visible);
            // The dock is shown after the opening, and the dots stand above it.
            tryCompare(stage.detail, "dockRoom", Style.dockTileSize + 2 * Style.dockPadding + Style.dockOffset, 3000);
            const centre = dots.mapToItem(stage.detail, dots.width / 2, dots.height / 2);
            fuzzyCompare(centre.x, stage.detail.width / 2, 0.5);
            fuzzyCompare(centre.y, stage.detail.height - stage.detail.dockRoom - Style.pageDotsCenterBottom, 0.5);
            const before = dots.position;
            const at = middle(stage.detail);
            // More than half a page: it turns however slowly the test machine moves the finger.
            mousePress(harness, at.x + 250, at.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, at.x + 250 - 50 * i, at.y, 20);
            fuzzyCompare(stage.detail.pageTrack.offset, 500 / harness.pixelScale / stage.detail.width, 0.002);
            mouseRelease(harness, at.x - 250, at.y, Qt.LeftButton, Qt.NoModifier, 20);
            tryCompare(dots, "position", before + 1);
        }

        function test_question_about_switching_off_stands_in_the_middle() {
            fresh({});
            const dialog = harness.powerDialog;
            tryVerify(() => harness.serviceState.eventsConnected);
            harness.holdPowerButton();
            tryVerify(() => dialog.visible, 2000);
            tryCompare(dialog.box, "scale", 1);
            compare(box(dialog), Qt.rect(0, 0, stage.width, stage.height));
            const question = box(dialog.box);
            compare(question.width, Style.dialogWidth);
            fuzzyCompare(question.x + question.width / 2, stage.width / 2, 0.5);
            fuzzyCompare(question.y + question.height / 2, stage.height / 2, 0.5);
            tap(dialog.cancelButton);
            verify(!dialog.visible);
        }

        function test_standing_picture_draws_nothing() {
            fresh(standing);
            wait(1500);
            rested();
            harness.frames = 0;
            wait(2500);
            compare(harness.frames, 0);
        }

        function test_running_clock_draws_once_per_second() {
            fresh(standing);
            Device.frozenNowMs = NaN;
            wait(1500);
            harness.frames = 0;
            wait(2500);
            const frames = harness.frames;
            Device.frozenNowMs = harness.frozenNow;
            verify(frames >= 2 && frames <= 4, "frames in 2500 ms with a running clock: " + frames);
        }
    }
}
