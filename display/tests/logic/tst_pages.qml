pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Frame

// Turning pages with the finger (PageTrack, Pages, Dots and the paging of TouchArea): the pages
// follow the finger one to one, rubber at the ends, nearest page or flick on release, one page per
// swipe, quick swipes, pages made only beside the current one, and the dots.
Item {
    id: root

    width: 1000
    height: 400

    // What has the pages, like the large view of a plugin.
    QtObject {
        id: book

        property int pages: 5
        property int page: 0
        property int turns: 0

        function turnPage(direction: int): bool {
            if (page + direction < 0 || page + direction >= pages)
                return false;
            page += direction;
            turns += 1;
            return true;
        }
    }

    PageTrack {
        id: track

        target: book
        span: root.width
    }

    TouchArea {
        id: touch

        property int taps: 0
        property int verticalSwipes: 0

        anchors.fill: parent
        swipeHorizontal: true
        swipeVertical: true
        pagingHorizontal: true
        onTapped: taps += 1
        onSwipedVertically: verticalSwipes += 1
        onPageHeld: track.hold()
        onPageDragged: distance => track.drag(distance)
        onPageLetGo: (distancePx, speedPx) => track.release(distancePx, speedPx)
        onPageDropped: track.drop()
    }

    Pages {
        id: pages

        width: root.width
        height: 300
        count: book.pages
        current: book.page
        offset: track.offset

        delegate: Rectangle {
            required property int index

            objectName: "page" + index
            color: Style.colorSurface
        }
    }

    // Like the globe of a plugin: takes the finger over after a few pixels, before the frame decides.
    Item {
        id: own

        property int drags: 0

        x: 800
        width: 200
        height: 200

        // Lets the press through to the touch area below, which a DragHandler alone would keep
        // from it (found with this test, Qt 6.8). The globe of `earth` has it the same way.
        PointHandler {}

        DragHandler {
            target: null
            minimumPointCount: 1
            maximumPointCount: 1
            dragThreshold: 6
            onActiveChanged: {
                if (active)
                    own.drags += 1;
            }
        }
    }

    Dots {
        id: dots

        horizontal: true
        count: book.pages
        position: track.position
        dotSize: Style.pageDotSize
        spacing: Style.pageDotSpacing
        most: Style.pageDotsMost
    }

    TestCase {
        name: "Pages"
        when: windowShown

        function init() {
            track.rest();
            book.pages = 5;
            book.page = 0;
            book.turns = 0;
            touch.taps = 0;
            touch.verticalSwipes = 0;
            touch.swipeHorizontal = true;
        }

        // A finger from (x, y) by (dx, dy) in `steps` moves of `stepMs` each. Lifts unless `hold`.
        // The clock the speed of the finger is taken with stands at the times of the moves, so
        // that a busy machine (which stretches the real waits) does not turn a flick into a slow
        // drag (FrameTestCase.drag does the same).
        function finger(x: real, y: real, dx: real, dy: real, steps: int, stepMs: int, hold: bool) {
            const start = Device.elapsedMs();
            Device.frozenElapsedMs = start;
            try {
                mousePress(root, x, y);
                for (let i = 1; i <= steps; i++) {
                    Device.frozenElapsedMs = start + i * stepMs;
                    mouseMove(root, x + dx * i / steps, y + dy * i / steps, stepMs);
                }
                if (!hold) {
                    Device.frozenElapsedMs = start + (steps + 1) * stepMs;
                    mouseRelease(root, x + dx, y + dy, Qt.LeftButton, Qt.NoModifier, stepMs);
                }
            } finally {
                Device.frozenElapsedMs = NaN;
            }
        }

        function settled() {
            tryCompare(track, "offset", 0);
        }

        function made(): var {
            const found = [];
            for (let i = 0; i < book.pages; i++) {
                if (findChild(pages, "page" + i) !== null)
                    found.push(i);
            }
            return found;
        }

        function test_pages_follow_the_finger_one_to_one() {
            book.page = 2;
            finger(500, 200, -250, 0, 10, 20, true);
            fuzzyCompare(track.offset, 0.25, 0.001);
            mouseMove(root, 700, 200, 20);
            fuzzyCompare(track.offset, -0.2, 0.001, "and back the other way past the start");
            mouseRelease(root, 700, 200, Qt.LeftButton, Qt.NoModifier, 400);
            settled();
            compare(book.page, 2, "a slow fifth of a page comes back");
        }

        // The pages drop to one while the finger drags them (the plugin has less to show now):
        // swiping is off, but the touch that held the pages still lets them go to rest.
        function test_pages_that_drop_to_one_while_dragged_come_to_rest() {
            book.page = 2;
            finger(500, 200, -250, 0, 10, 20, true);
            verify(track.offset > 0.2, "the pages follow the finger");
            book.pages = 1;
            book.page = 0;
            touch.swipeHorizontal = false;
            mouseRelease(root, 250, 200, Qt.LeftButton, Qt.NoModifier, 20);
            verify(!track.held, "let go");
            settled();
        }

        function test_slow_drag_past_half_turns_and_short_one_comes_back() {
            finger(800, 200, -560, 0, 28, 80, false);
            compare(book.page, 1);
            settled();
            finger(800, 200, -300, 0, 15, 60, false);
            compare(book.page, 1, "less than half a page, slowly: no turn");
            settled();
        }

        function test_flick_turns_after_a_short_way() {
            finger(600, 200, -60, 0, 3, 10, false);
            compare(book.page, 1);
            settled();
            finger(400, 200, 60, 0, 3, 10, false);
            compare(book.page, 0, "a flick to the right goes back");
        }

        function test_a_short_slow_way_is_no_flick() {
            finger(600, 200, -30, 0, 3, 200, false);
            compare(book.page, 0);
        }

        function test_rubber_at_the_first_and_the_last_page() {
            finger(100, 200, 500, 0, 10, 20, true);
            verify(track.offset < 0, "the pages give way");
            verify(-track.offset < 0.5 * 0.5, "but much less than the finger went: " + track.offset);
            fuzzyCompare(track.offset, -track.rubber(0.5), 0.001);
            mouseRelease(root, 600, 200, Qt.LeftButton, Qt.NoModifier, 20);
            compare(book.page, 0, "nothing before the first page");
            compare(book.turns, 0);
            settled();
            book.page = 4;
            finger(900, 200, -800, 0, 10, 10, false);
            compare(book.page, 4, "nothing after the last, even when flicked");
            settled();
        }

        function test_one_swipe_turns_one_page_at_most() {
            book.page = 1;
            finger(950, 200, -1900, 0, 19, 10, false);
            compare(book.page, 2);
            compare(book.turns, 1);
            settled();
        }

        // A second swipe comes at the earliest a fifth of a second after the first.
        function test_quick_swipes_one_after_the_other_turn_a_page_each() {
            finger(700, 200, -120, 0, 4, 10, false);
            compare(book.page, 1);
            wait(200);
            verify(track.offset < 0, "still on its way");
            finger(700, 200, -120, 0, 4, 10, false);
            compare(book.page, 2, "the second swipe caught the pages on their way");
            wait(200);
            finger(700, 200, -120, 0, 4, 10, false);
            compare(book.page, 3);
            compare(book.turns, 3);
            settled();
        }

        function test_up_and_down_is_no_page() {
            finger(500, 200, 15, -150, 6, 20, false);
            compare(book.page, 0);
            compare(touch.verticalSwipes, 1);
            settled();
            finger(500, 100, -150, 15, 6, 20, false);
            compare(touch.verticalSwipes, 1, "sideways is no swipe up or down");
            compare(book.page, 1);
            settled();
            finger(500, 100, -12, 150, 6, 20, false);
            compare(book.page, 1, "the first pixels fixed the direction: up and down");
            compare(touch.verticalSwipes, 2);
        }

        function test_tap_is_no_page() {
            mouseClick(root, 500, 200);
            compare(touch.taps, 1);
            compare(book.page, 0);
            compare(track.offset, 0);
        }

        // The owner takes the finger over after 6 pixels, before the direction is fixed here (10).
        function test_finger_taken_over_by_a_handler_leaves_nothing_to_the_frame() {
            own.drags = 0;
            finger(900, 100, -500, 0, 100, 2, false);
            compare(own.drags, 1);
            compare(book.page, 0, "no page");
            compare(track.offset, 0, "the pages did not move");
            finger(900, 30, 0, 150, 30, 2, false);
            compare(own.drags, 2);
            compare(touch.verticalSwipes, 0, "no swipe up or down");
            compare(touch.taps, 0, "and no tap");
            wait(Application.styleHints.mouseDoubleClickInterval + 50);
            mouseClick(root, 900, 100);
            compare(touch.taps, 1, "a plain tap still reaches the frame");
            finger(700, 100, -300, 0, 6, 10, false);
            compare(book.page, 1, "beside it the pages turn");
        }

        function test_taken_away_halfway_comes_back_without_turning() {
            track.hold();
            track.drag(-700);
            fuzzyCompare(track.offset, 0.7, 0.001);
            track.drop();
            compare(book.page, 0);
            settled();
        }

        function test_dots_beside_turn_one_page() {
            track.turnBy(1);
            compare(book.page, 1);
            fuzzyCompare(track.offset, -1, 0.001, "the page moves in from the side");
            settled();
            track.turnBy(-1);
            track.turnBy(-1);
            compare(book.page, 0, "nothing before the first");
            settled();
        }

        function test_pages_beside_the_current_one_only() {
            // A page that is no longer wanted is destroyed on the next turn of the event loop.
            tryVerify(() => JSON.stringify(made()) === "[0,1]");
            book.page = 2;
            tryVerify(() => JSON.stringify(made()) === "[1,2,3]", 3000, JSON.stringify(made()));
            verify(findChild(pages, "page2").parent.visible);
            verify(!findChild(pages, "page1").parent.visible, "the pages beside rest hidden");
            verify(!findChild(pages, "page3").parent.visible);
        }

        function test_while_moving_only_the_two_pages_in_sight_show() {
            book.page = 2;
            tryVerify(() => JSON.stringify(made()) === "[1,2,3]");
            const before = findChild(pages, "page3");
            track.offset = 0.3;
            verify(findChild(pages, "page2").parent.visible);
            verify(findChild(pages, "page3").parent.visible);
            verify(!findChild(pages, "page1").parent.visible);
            compare(findChild(pages, "page3").parent.x, 0.7 * root.width);
            track.offset = -0.3;
            compare(findChild(pages, "page3"), before, "moving makes no page anew");
            verify(findChild(pages, "page1").parent.visible);
            verify(!findChild(pages, "page3").parent.visible);
        }

        function dot(index: int): Rectangle {
            return dots.children.filter(child => child instanceof Rectangle)[index];
        }

        function test_dots_show_the_position() {
            compare(dots.width, 5 * Style.pageDotSize + 4 * Style.pageDotSpacing);
            dots.live = true;
            track.offset = 0.5;
            verify(Qt.colorEqual(dot(0).color, dots.mixed(0.5)));
            verify(Qt.colorEqual(dot(1).color, dots.mixed(0.5)), "half way the marker lies between two dots");
            verify(Qt.colorEqual(dot(2).color, Style.colorDotInactive));
            track.rest();
            verify(Qt.colorEqual(dot(0).color, Style.colorDotActive));
            dots.live = false;
        }

        function test_many_pages_show_fewer_dots_smaller_at_the_edges() {
            book.pages = 20;
            book.page = 10;
            tryCompare(dots, "firstShown", 7);
            compare(dots.width, Style.pageDotsMost * Style.pageDotSize + (Style.pageDotsMost - 1) * Style.pageDotSpacing);
            const shown = [];
            for (let i = 0; i < 20; i++) {
                if (dot(i).visible)
                    shown.push(i);
            }
            compare(shown, [7, 8, 9, 10, 11, 12, 13]);
            compare(dot(7).scale, Style.pageDotScaleOuter);
            compare(dot(8).scale, Style.pageDotScaleInner);
            compare(dot(10).scale, 1);
            compare(dot(13).scale, Style.pageDotScaleOuter);
            book.page = 0;
            tryCompare(dots, "firstShown", 0);
            compare(dot(0).scale, 1, "no smaller dot where nothing lies beyond");
            compare(dot(6).scale, Style.pageDotScaleOuter);
        }
    }
}
