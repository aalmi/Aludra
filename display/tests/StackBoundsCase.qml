import QtQuick
import Frame

// The card of the stack moves only inside the room of the stack: while it follows the finger up
// or down, and while it leaves and the next one comes in, nothing of the picture around the stack
// changes (the neighbouring cards, the gap to them, the photo) and its corners stay round. At rest
// nothing clips. Looked at in the pixels of the picture, at the size of the harness and from right
// to left as well.
FrameTestCase {
    id: root

    name: "StackBounds"

    readonly property var arabic: ({
            "state": {
                "context": {
                    "language": "ar"
                }
            }
        })

    function prepare(scenario: var) {
        start(scenario);
        stage.openedId = "";
        stage.controls.dismiss();
        stage.slideshow.paused = true;
        tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0);
        tryVerify(() => stage.bar.stack.several, 10000, "the stack has more than one card");
        stage.bar.stack.bring(stage.bar.stack.shownIds[0], 1, 0);
        tryCompare(stage.bar.stack.frontCard, "opacity", 1);
        arranged();
        rested();
        // At rest nothing clips: that would cut the smoothed edge of the card between two pixels.
        verify(!stage.bar.stack.pile.clip, "the stack clips nothing at rest");
    }

    // The room of the cards in screen pixels.
    function pileBox(): rect {
        const pile = stage.bar.stack.pile;
        return pile.mapToItem(harness, 0, 0, pile.width, pile.height);
    }

    // Points around the room of the cards (just outside, in the gap, a little into what lies
    // there) and inside its rounded corners.
    function probes(): var {
        const box = pileBox();
        const gap = Style.arrangement.barSpacing * harness.pixelScale;
        const corner = Style.radiusCard * harness.pixelScale * 0.15;
        const points = [[box.x + corner, box.y + corner], [box.x + box.width - corner, box.y + corner], [box.x + corner, box.y + box.height - corner], [box.x + box.width - corner, box.y + box.height - corner]];
        for (const share of [0.3, 0.5, 0.7]) {
            const x = box.x + box.width * share;
            for (const away of [2, gap / 2, gap + 6]) {
                points.push([x, box.y - away]);
                points.push([x, box.y + box.height + away]);
            }
        }
        return points.filter(([x, y]) => x >= 0 && y >= 0 && x < harness.width && y < harness.height);
    }

    // The probes whose pixel differs from the picture at rest.
    function changed(rest: var, when: string): var {
        const now = grabImage(harness);
        const faults = [];
        for (const [x, y] of probes()) {
            const a = rest.pixel(Math.round(x), Math.round(y));
            const b = now.pixel(Math.round(x), Math.round(y));
            if (Math.abs(a.r - b.r) + Math.abs(a.g - b.g) + Math.abs(a.b - b.b) > 0.06)
                faults.push(when + ": " + Math.round(x) + ", " + Math.round(y));
        }
        return faults;
    }

    // The finger moves the front card as far as it follows (up, then down) and lets go: the card
    // that leaves and the one that comes stay inside the room as well.
    function swipe(towards: int, rest: var): var {
        const box = pileBox();
        const x = box.x + box.width / 2;
        const y = box.y + box.height / 2;
        const before = stage.bar.stack.frontId;
        mousePress(harness, x, y);
        for (let i = 1; i <= 10; i++)
            mouseMove(harness, x, y - towards * 30 * i, 15);
        verify(Math.abs(stage.bar.stack.frontCard.followY) >= Style.dragFollowMax - 0.5, "the card follows the finger as far as it goes");
        verify(stage.bar.stack.pile.clip, "the stack clips while its card moves");
        const faults = changed(rest, "held " + towards);
        mouseRelease(harness, x, y - towards * 300);
        verify(stage.bar.stack.frontId !== before, "the swipe changes the card");
        return faults.concat(changed(rest, "leaving " + towards));
    }

    function check(scenario: var) {
        prepare(scenario);
        const rest = grabImage(harness);
        compare(swipe(1, rest), [], "up");
        tryCompare(stage.bar.stack.frontCard, "opacity", 1);
        rested();
        verify(!stage.bar.stack.pile.clip, "the stack clips nothing once the cards rest");
        compare(swipe(-1, rest), [], "down");
    }

    function test_the_moving_card_stays_inside_the_stack() {
        check({});
    }

    function test_the_moving_card_stays_inside_the_stack_from_right_to_left() {
        check(arabic);
        verify(Texts.rightToLeft);
    }
}
