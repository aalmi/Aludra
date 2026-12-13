import QtQuick
import Frame
import ".."

// The pages of a large view in the whole display: they follow the finger, the dots below them,
// a tap beside the dots, sideways and up and down kept apart, one page per swipe, nothing drawn
// at rest, and a globe that keeps its own touches.
Harness {
    id: harness

    FrameTestCase {
        name: "DetailPages"
        harness: harness

        // Middle of the large view in screen pixels.
        readonly property point middle: Qt.point(430, 300)
        readonly property var track: stage.detail.pageTrack
        readonly property var dots: stage.detail.pageDots
        readonly property var probeScenario: ({
                "only": ["probe", "clock"],
                "plugins": {
                    "probe": {
                        "data": {},
                        "has_detail": true
                    }
                }
            })

        function init() {
            stage.openedId = "";
            stage.controls.dismiss();
        }

        function open(id: string) {
            stage.open(id);
            tryVerify(() => stage.detail.settled);
            stage.controls.dismiss();
            tryCompare(stage.detail, "dockRoom", 0, 3000, "the room of the dock is given back");
        }

        function probe(): var {
            tryVerify(() => findChild(stage.detail, "probeDetail") !== null);
            return findChild(stage.detail, "probeDetail");
        }

        function newsPosition(): int {
            return stage.catalog.entries.find(entry => entry.id === "news").session.values.position ?? 0;
        }

        // Centre of the page dots in screen pixels.
        function dotsCentre(): point {
            return dots.mapToItem(harness, dots.width / 2, dots.height / 2);
        }

        // Swipes that are to turn go more than half a page, so that they do not depend on how fast
        // the test machine delivers the movements.
        function finger(x: real, y: real, dx: real, dy: real, steps: int, stepMs: int) {
            mousePress(harness, x, y);
            for (let i = 1; i <= steps; i++)
                mouseMove(harness, x + dx * i / steps, y + dy * i / steps, stepMs);
            mouseRelease(harness, x + dx, y + dy, Qt.LeftButton, Qt.NoModifier, stepMs);
        }

        function test_the_page_follows_the_finger_and_comes_to_rest() {
            start({});
            open("news");
            const before = newsPosition();
            mousePress(harness, middle.x + 200, middle.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, middle.x + 200 - 28 * i, middle.y, 20);
            fuzzyCompare(track.offset, 280 / harness.pixelScale / stage.detail.width, 0.002, "one to one with the finger");
            compare(newsPosition(), before, "nothing turned while the finger is down");
            mouseRelease(harness, middle.x - 80, middle.y, Qt.LeftButton, Qt.NoModifier, 400);
            compare(newsPosition(), before, "less than half a page, let go slowly");
            tryCompare(track, "offset", 0);
        }

        // Another plugin changes while a finger holds the pages: the catalog hands out new entries
        // for the same plugins, and the pages stay under the finger.
        function test_a_new_list_of_the_catalog_leaves_the_pages_where_they_are() {
            start({});
            open("news");
            mousePress(harness, middle.x + 200, middle.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, middle.x + 200 - 28 * i, middle.y, 20);
            const held = track.offset;
            verify(held > 0);
            const before = stage.detail.entry;
            stage.catalog.signature = "";
            stage.catalog.sync();
            verify(stage.detail.entry !== before, "the new entry of news is shown");
            compare(stage.detail.entry.id, "news");
            compare(track.offset, held, "the pages did not jump back");
            mouseRelease(harness, middle.x - 80, middle.y, Qt.LeftButton, Qt.NoModifier, 400);
            tryCompare(track, "offset", 0);
        }

        function test_a_swipe_turns_exactly_one_page_and_back() {
            start({});
            open("news");
            const before = newsPosition();
            finger(middle.x + 260, middle.y, -520, 0, 6, 15);
            compare(newsPosition(), before + 1);
            tryCompare(track, "offset", 0);
            finger(middle.x - 260, middle.y, 520, 0, 6, 15);
            compare(newsPosition(), before);
            compare(stage.detailId, "news", "sideways never changes the plugin");
            verify(!stage.controls.shown, "a swipe is not a tap");
        }

        function test_up_and_down_changes_the_plugin_and_turns_no_page() {
            start({});
            open("news");
            const before = newsPosition();
            finger(middle.x, middle.y + 100, 20, -200, 6, 15);
            compare(stage.detailId, "waste");
            compare(newsPosition(), before);
            stage.open("news");
            tryVerify(() => stage.detail.settled);
            finger(middle.x + 260, middle.y, -520, 60, 6, 15);
            compare(stage.detailId, "news", "the direction is fixed by the first pixels");
            compare(newsPosition(), before + 1);
        }

        // The news are a circle (`pagesCircular`). The probe further down is not.
        function test_the_news_turn_across_the_end_both_ways_and_the_dots_with_them() {
            start({});
            open("news");
            stage.catalog.entries.find(entry => entry.id === "news").session.set("position", 0);
            tryVerify(() => dots.visible, 3000);
            mousePress(harness, middle.x - 200, middle.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, middle.x - 200 + 28 * i, middle.y, 20);
            fuzzyCompare(track.offset, -280 / harness.pixelScale / stage.detail.width, 0.002, "no rubber before the first item");
            const marks = dots.children.filter(child => child instanceof Rectangle);
            verify(Qt.colorEqual(marks[4].color, dots.mixed(-track.offset)), "the marker is on its way to the last dot");
            verify(Qt.colorEqual(marks[1].color, Style.colorDotInactive));
            const shown = [];
            const visit = item => {
                if (item.number !== undefined && item.shift !== undefined && item.visible)
                    shown.push(item.number);
                for (const child of item.children)
                    visit(child);
            };
            visit(stage.detail);
            compare(shown.sort(), [0, 4], "the last item stands before the first");
            mouseRelease(harness, middle.x + 80, middle.y, Qt.LeftButton, Qt.NoModifier, 400);
            compare(newsPosition(), 0, "less than half a page, let go slowly");
            tryCompare(track, "offset", 0);
            finger(middle.x - 260, middle.y, 520, 0, 6, 15);
            compare(newsPosition(), 4, "before the first item comes the last");
            tryCompare(dots, "position", 4);
            finger(middle.x + 260, middle.y, -520, 0, 6, 15);
            compare(newsPosition(), 0, "after the last comes the first");
            tryCompare(dots, "position", 0);
        }

        function test_dots_only_with_several_pages_in_the_middle_at_the_bottom() {
            start({});
            open("clock");
            verify(!dots.visible);
            open("news");
            tryVerify(() => dots.visible, 3000, "the part loads on its own");
            compare(dots.count, 5);
            const centre = dots.mapToItem(stage.detail, dots.width / 2, dots.height / 2);
            fuzzyCompare(centre.x, stage.detail.width / 2, 0.5);
            fuzzyCompare(centre.y, stage.detail.height - Style.pageDotsCenterBottom, 0.5);
            compare(dots.position, newsPosition());
        }

        function test_the_marker_moves_with_the_finger() {
            start({});
            open("news");
            const before = newsPosition();
            mousePress(harness, middle.x + 200, middle.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, middle.x + 200 - 40 * i, middle.y, 20);
            verify(dots.position > before + 0.2 && dots.position < before + 0.5, "between two dots: " + dots.position);
            verify(dots.live);
            mouseMove(harness, middle.x - 320, middle.y, 20);
            mouseRelease(harness, middle.x - 320, middle.y, Qt.LeftButton, Qt.NoModifier, 20);
            tryCompare(dots, "position", before + 1);
        }

        function test_tap_beside_the_dots_turns_a_page_and_elsewhere_shows_the_buttons() {
            start({});
            open("news");
            const before = newsPosition();
            const centre = dotsCentre();
            const room = (dots.width / 2 + Style.pageDotsTapRoom / 2) * harness.pixelScale;
            mouseClick(harness, centre.x + room, centre.y);
            compare(newsPosition(), before + 1);
            verify(!stage.controls.shown, "a tap beside the dots is no tap on the view");
            wait(500);
            mouseClick(harness, centre.x - room, centre.y);
            compare(newsPosition(), before);
            wait(500);
            mouseClick(harness, middle.x, middle.y);
            verify(stage.controls.shown);
            compare(newsPosition(), before);
        }

        function test_one_turn_per_swipe_pages_beside_only_and_nothing_drawn_at_rest() {
            // With a pinned photo: the photos run on in the photo card of the bar while a large
            // view is open, and a step of theirs would be drawn.
            start(Object.assign({
                "state": {
                    "slideshow": {
                        "pinned": "000000000000000000000001"
                    }
                }
            }, probeScenario));
            verify(!stage.slideshow.canStep, "the photo card has nothing to change to");
            tryVerify(() => stage.photos.still, 5000, "the pinned photo has faded in");
            open("probe");
            const part = probe();
            tryCompare(part, "made", 2);
            finger(middle.x + 260, middle.y + 200, -520, 0, 6, 15);
            compare(part.page, 1);
            compare(part.turns, 1);
            tryCompare(track, "offset", 0);
            tryCompare(part, "made", 3);
            rested();
            harness.frames = 0;
            wait(2000);
            compare(harness.frames, 0, "the pages at rest draw nothing");
        }

        // Whether a pixel of the picture is (nearly) the white of the probe's pages.
        function white(picture: var, x: real, y: real): bool {
            const pixel = picture.pixel(Math.round(x), Math.round(y));
            return pixel.r > 0.9 && pixel.g > 0.9 && pixel.b > 0.9;
        }

        // No pixel of the pages outside the view: beside its straight edges and in its corners.
        function insideTheView(): var {
            const box = stage.detail.mapToItem(harness, 0, 0, stage.detail.width, stage.detail.height);
            const picture = grabImage(harness);
            const corner = Style.radiusLargeView * harness.pixelScale * 0.15;
            const faults = [];
            const outside = [[box.x - 2, box.y + box.height / 2], [box.x + box.width + 2, box.y + box.height / 2], [box.x + box.width / 2, box.y - 2], [box.x + box.width / 2, box.y + box.height + 2], [box.x + corner, box.y + corner], [box.x + box.width - corner, box.y + corner], [box.x + corner, box.y + box.height - corner], [box.x + box.width - corner, box.y + box.height - corner]];
            for (const [x, y] of outside) {
                if (white(picture, x, y))
                    faults.push("white at " + Math.round(x) + ", " + Math.round(y));
            }
            return faults;
        }

        function test_moving_pages_stay_inside_the_view_also_in_its_corners() {
            start(probeScenario);
            open("probe");
            probe();
            const box = stage.detail.mapToItem(harness, 0, 0, stage.detail.width, stage.detail.height);
            // Below the square of the probe that keeps its touches.
            const y = box.y + box.height * 0.85;
            tryVerify(() => white(grabImage(harness), box.x + box.width * 0.8, y), 3000, "the page is white");
            compare(insideTheView(), [], "at rest");
            // Past the first page: the rubber pulls the page towards the right edge.
            mousePress(harness, box.x + 100, y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, box.x + 100 + 60 * i, y, 20);
            verify(track.offset < -0.1);
            compare(insideTheView(), [], "pulled past the first page");
            mouseRelease(harness, box.x + 700, y, Qt.LeftButton, Qt.NoModifier, 300);
            tryCompare(track, "offset", 0);
            // Half way to the next page, and up and down (the content follows the finger there too).
            mousePress(harness, box.x + box.width - 50, y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, box.x + box.width - 50 - 50 * i, y, 20);
            verify(track.offset > 0.2);
            compare(insideTheView(), [], "between two pages");
            mouseRelease(harness, box.x + box.width - 550, y, Qt.LeftButton, Qt.NoModifier, 300);
            tryCompare(track, "offset", 0);
            mousePress(harness, box.x + box.width / 2, box.y + 200);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, box.x + box.width / 2, box.y + 200 - 20 * i, 20);
            verify(stage.detail.children.some(child => child.clip));
            compare(insideTheView(), [], "pulled up");
            mouseRelease(harness, box.x + box.width / 2, box.y, Qt.LeftButton, Qt.NoModifier, 300);
        }

        function test_a_part_that_takes_the_finger_over_keeps_it_from_the_frame() {
            start(probeScenario);
            open("probe");
            const part = probe();
            const own = findChild(part, "probeOwn");
            const centre = own.mapToItem(harness, own.width / 2, own.height / 2);
            finger(centre.x, centre.y, -200, 0, 50, 4);
            compare(part.page, 0, "no page");
            compare(track.offset, 0);
            finger(centre.x, centre.y - 60, 0, 200, 50, 4);
            compare(stage.detailId, "probe", "no other plugin");
            verify(!stage.controls.shown, "and no buttons");
        }

        function test_turning_the_globe_changes_nothing_in_the_frame() {
            start({
                "only": ["earth", "clock"]
            });
            open("earth");
            const viewport = stage.detail.slot.member("viewport");
            const centre = viewport.mapToItem(harness, viewport.width / 2, viewport.height / 2);
            finger(centre.x, centre.y, -240, 0, 40, 8);
            verify(viewport.turned !== 0, "the globe turned");
            compare(stage.detailId, "earth", "turning the globe changes no plugin");
            verify(!stage.controls.shown, "and shows no buttons");
            wait(Application.styleHints.mouseDoubleClickInterval + 50);
            finger(centre.x, centre.y, 4, -240, 20, 8);
            compare(stage.detailId, "clock", "a clear stroke up on the globe is still the frame's");
        }
    }
}
