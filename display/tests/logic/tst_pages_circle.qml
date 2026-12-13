pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Frame

// Pages in a circle (`pagesCircular`, `Pages.circular`, `Dots.circular`): the last page stands
// before the first, a swipe turns across the end both ways without making the pages anew, the dots
// show the way, and a circle of one page only gives way like rubber.
Item {
    id: root

    width: 1000
    height: 400

    // What has the pages, like the news.
    QtObject {
        id: book

        property int pages: 5
        property int page: 0
        property int turns: 0
        readonly property bool pagesCircular: true

        function turnPage(direction: int): bool {
            if (book.pages < 2)
                return false;
            page = (page + direction + book.pages) % book.pages;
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
        anchors.fill: parent
        swipeHorizontal: true
        pagingHorizontal: true
        onPageHeld: track.hold()
        onPageDragged: distance => track.drag(distance)
        onPageLetGo: (distancePx, speedPx) => track.release(distancePx, speedPx)
        onPageDropped: track.drop()
    }

    Pages {
        id: sheets

        width: root.width
        height: 300
        count: book.pages
        current: book.page
        offset: track.offset
        circular: true

        delegate: Rectangle {
            required property int index

            objectName: "page" + index
            color: Style.colorSurface
        }
    }

    Dots {
        id: dots

        horizontal: true
        count: book.pages
        position: track.position
        circular: track.circular
        live: true
        dotSize: Style.pageDotSize
        spacing: Style.pageDotSpacing
    }

    TestCase {
        name: "PagesCircle"
        when: windowShown

        function init() {
            track.rest();
            book.pages = 5;
            book.page = 0;
            book.turns = 0;
            tryVerify(() => JSON.stringify(made()) === "[0,1,4]", 3000, JSON.stringify(made()));
        }

        // A finger from (x, y) by (dx, dy) in `steps` moves of `stepMs` each. Lifts unless `hold`.
        // The clock stands at the times of the moves (see tst_pages.qml).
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
                if (findChild(sheets, "page" + i) !== null)
                    found.push(i);
            }
            return found;
        }

        // The places of the pages that show a page right now, by the number of their page.
        function inSight(): var {
            const found = {};
            for (const child of sheets.children) {
                if (child.number !== undefined && child.visible)
                    found[child.number] = child;
            }
            return found;
        }

        function dot(index: int): Rectangle {
            return dots.children.filter(child => child instanceof Rectangle)[index];
        }

        function test_the_last_page_stands_before_the_first() {
            track.offset = -0.3;
            compare(Object.keys(inSight()), ["0", "4"]);
            fuzzyCompare(inSight()[4].x, -0.7 * root.width, 0.001);
            track.offset = 0;
            book.page = 4;
            tryVerify(() => JSON.stringify(made()) === "[0,3,4]", 3000, JSON.stringify(made()));
            track.offset = 0.3;
            compare(Object.keys(inSight()), ["0", "4"]);
            fuzzyCompare(inSight()[0].x, 0.7 * root.width, 0.001);
        }

        function test_no_rubber_at_the_ends() {
            finger(100, 200, 500, 0, 10, 20, true);
            fuzzyCompare(track.offset, -0.5, 0.001, "one to one before the first page");
            mouseRelease(root, 600, 200, Qt.LeftButton, Qt.NoModifier, 400);
            settled();
        }

        function test_a_swipe_turns_across_the_end_both_ways() {
            const last = findChild(sheets, "page4");
            const first = findChild(sheets, "page0");
            finger(400, 200, 60, 0, 3, 10, false);
            compare(book.page, 4, "before the first comes the last");
            compare(book.turns, 1);
            compare(findChild(sheets, "page4"), last, "the page that came in is the one that stood beside");
            compare(findChild(sheets, "page0"), first, "and the one that leaves stays as it is");
            verify(first.parent.visible && last.parent.visible);
            verify(track.offset > 0 && track.offset < 1, "the first page is still most of the way in");
            fuzzyCompare(last.parent.x, -track.offset * root.width, 0.001);
            settled();
            finger(600, 200, -60, 0, 3, 10, false);
            compare(book.page, 0, "after the last comes the first");
            compare(findChild(sheets, "page0"), first);
            settled();
            finger(800, 200, -560, 0, 28, 80, false);
            compare(book.page, 1, "inside the circle as ever");
            compare(book.turns, 3);
            settled();
        }

        function test_two_pages_turn_the_way_the_finger_went() {
            book.pages = 2;
            tryVerify(() => sheets.children.filter(child => child.number === 1 && child.page !== null).length === 2, 3000, "the other page on both sides");
            const shown = findChild(sheets, "page0");
            finger(400, 200, 60, 0, 3, 10, false);
            compare(book.page, 1);
            verify(track.offset > 0 && track.offset < 1);
            verify(sheets.children.some(child => child.number === 1 && child.visible && child.x < 0), "the other page comes in from the left");
            compare(findChild(sheets, "page0"), shown, "the page that leaves is not made anew");
            verify(shown.parent.visible);
            verify(shown.parent.x > 0, "and leaves to the right");
            settled();
        }

        function test_one_page_gives_way_like_rubber() {
            book.pages = 1;
            verify(!track.circular);
            finger(900, 200, -500, 0, 10, 20, true);
            fuzzyCompare(track.offset, track.rubber(0.5), 0.001);
            compare(Object.keys(inSight()), ["0"], "no second copy of the page beside it");
            mouseRelease(root, 400, 200, Qt.LeftButton, Qt.NoModifier, 20);
            compare(book.turns, 0);
            settled();
        }

        function test_dots_show_the_way_across_the_end() {
            track.offset = -0.25;
            verify(Qt.colorEqual(dot(0).color, dots.mixed(0.75)));
            verify(Qt.colorEqual(dot(4).color, dots.mixed(0.25)), "towards the last dot");
            verify(Qt.colorEqual(dot(1).color, Style.colorDotInactive));
            book.page = 4;
            track.offset = 0.25;
            verify(Qt.colorEqual(dot(4).color, dots.mixed(0.75)));
            verify(Qt.colorEqual(dot(0).color, dots.mixed(0.25)), "towards the first dot");
            verify(Qt.colorEqual(dot(3).color, Style.colorDotInactive));
        }
    }
}
