import QtQuick
import Frame
import ".."

// The pages of a card in the stack (the news items) in the whole display: they follow the finger
// one to one with the page beside in view, a flick or more than half a page turns exactly one,
// less springs back, the items are a circle, up and down changes the card and turns nothing, and
// a tap opens the large view.
Harness {
    id: harness

    FrameTestCase {
        name: "CardPages"
        harness: harness

        // Middle of the stack card in screen pixels.
        readonly property point middle: Qt.point(1060, 660)
        readonly property var stack: stage.bar.stack
        readonly property var track: stack.pageTrack
        // What the card and the large view of the news share: `values.position` is the item showing.
        readonly property var session: stage.catalog.entries.find(entry => entry.id === "news")?.session ?? null

        function init() {
            start({});
            stage.openedId = "";
            stage.controls.dismiss();
            stack.bring("news", 1, 0);
            tryVerify(() => stack.frontCard !== null && stack.frontCard.pages === 5);
            tryCompare(stack.frontCard, "opacity", 1);
            session.set("position", 0);
            tryCompare(track, "offset", 0);
        }

        // The places of `Pages` below `item` that show a page right now, by the number of their page.
        function shownPages(item: Item): var {
            const found = {};
            const visit = child => {
                if (child.number !== undefined && child.shift !== undefined && child.visible)
                    found[child.number] = child;
                for (const next of child.children)
                    visit(next);
            };
            visit(item);
            return found;
        }

        // A slow finger: comes down and moves by `dx` screen pixels. It rests before it lifts.
        function pull(dx: real) {
            mousePress(harness, middle.x - dx / 2, middle.y);
            for (let i = 1; i <= 10; i++)
                mouseMove(harness, middle.x - dx / 2 + dx * i / 10, middle.y, 20);
        }

        function letGo(dx: real) {
            mouseRelease(harness, middle.x + dx / 2, middle.y, Qt.LeftButton, Qt.NoModifier, 400);
        }

        function test_the_item_follows_the_finger_with_the_next_beside_it() {
            compare(Object.keys(shownPages(stack.frontCard)), ["0"], "at rest only the item that is showing");
            pull(-150);
            const span = stack.frontCard.width + Style.photoSwipeGap;
            fuzzyCompare(track.offset, 150 / harness.pixelScale / span, 0.002, "one to one with the finger");
            compare(session.values.position, 0, "nothing turned while the finger is down");
            const pages = shownPages(stack.frontCard);
            compare(Object.keys(pages), ["0", "1"], "the next item stands beside");
            fuzzyCompare(pages[0].x, -150 / harness.pixelScale, 0.5);
            fuzzyCompare(pages[1].x - pages[0].x, span, 0.01, "a gap apart");
            letGo(-150);
            compare(session.values.position, 0, "less than half a page, let go slowly");
            tryCompare(track, "offset", 0);
            compare(Object.keys(shownPages(stack.frontCard)), ["0"]);
        }

        function test_more_than_half_a_page_turns_exactly_one_item() {
            pull(-260);
            letGo(-260);
            compare(session.values.position, 1);
            tryCompare(track, "offset", 0);
            compare(session.values.position, 1);
            compare(stack.frontId, "news");
            compare(stage.detailId, "", "a swipe is not a tap");
        }

        function test_a_flick_turns_exactly_one_item_and_back() {
            drag(middle.x + 45, middle.y, -90, 0, 120);
            compare(session.values.position, 1, "a short quick stroke");
            tryCompare(track, "offset", 0);
            compare(session.values.position, 1);
            drag(middle.x - 45, middle.y, 90, 0, 120);
            compare(session.values.position, 0);
            tryCompare(track, "offset", 0);
        }

        function test_before_the_first_item_comes_the_last_and_after_it_the_first() {
            pull(150);
            fuzzyCompare(track.offset, -150 / harness.pixelScale / (stack.frontCard.width + Style.photoSwipeGap), 0.002, "no rubber at the first item");
            const pages = shownPages(stack.frontCard);
            compare(Object.keys(pages), ["0", "4"], "the last item stands before the first");
            verify(pages[4].x < pages[0].x);
            letGo(150);
            compare(session.values.position, 0, "less than half a page");
            tryCompare(track, "offset", 0);
            drag(middle.x - 45, middle.y, 90, 0, 120);
            compare(session.values.position, 4);
            tryCompare(track, "offset", 0);
            compare(Object.keys(shownPages(stack.frontCard)), ["4"]);
            pull(-150);
            compare(Object.keys(shownPages(stack.frontCard)), ["0", "4"], "the first item stands after the last");
            letGo(-150);
            tryCompare(track, "offset", 0);
            drag(middle.x + 45, middle.y, -90, 0, 120);
            compare(session.values.position, 0);
            tryCompare(track, "offset", 0);
        }

        // The second finger comes down while the item is still on its way and catches it there.
        function test_quick_swipes_one_after_the_other_turn_an_item_each() {
            drag(middle.x + 45, middle.y, -90, 0, 120);
            tryVerify(() => track.offset > -0.4);
            drag(middle.x + 45, middle.y, -90, 0, 120);
            compare(session.values.position, 2);
            tryCompare(track, "offset", 0);
        }

        function test_up_and_down_changes_the_card_and_turns_no_item() {
            tryVerify(() => stack.shownIds.length > 1);
            drag(middle.x, middle.y + 40, 20, -80, 120);
            verify(stack.frontId !== "news", "the stack moved on");
            compare(session.values.position, 0);
            compare(track.offset, 0);
            stack.bring("news", 1, 0);
            const before = session.values.position;
            drag(middle.x + 45, middle.y, -90, 30, 120);
            compare(stack.frontId, "news", "the direction is fixed by the first pixels");
            compare(session.values.position, before + 1);
        }

        function test_another_card_in_front_puts_the_pages_at_rest() {
            pull(-150);
            verify(track.offset > 0.2);
            stack.bring("stocks", 1, 0);
            compare(track.offset, 0);
            letGo(-150);
            compare(session.values.position, 0);
        }

        function test_a_tap_opens_the_large_view() {
            mouseClick(harness, middle.x, middle.y);
            compare(stage.detailId, "news");
            compare(session.values.position, 0, "a tap turns nothing");
        }
    }
}
