import QtQuick
import QtTest
import Frame

// A test case with the steps the tests of the display share: putting the mock service into a
// scenario, a finger that drags, and asking the mock what it was told to do.
TestCase {
    id: root

    required property Harness harness
    readonly property var stage: harness.stage

    when: windowShown

    // Starts the mock from its example state with `scenario` and waits until the display shows it.
    function start(scenario: var) {
        harness.apply(scenario);
        tryVerify(() => harness.settled, 10000);
        // A test before may have left the picture in another turn. While it turns back it takes no touch.
        tryVerify(() => !harness.surface.changing, 10000);
        made();
    }

    // How many display parts of plugins (PluginSlot) below `item` are still being made.
    function partsOnTheirWay(item: Item): int {
        const slot = item.showsPart !== undefined && item.handed !== undefined;
        const waiting = slot && item.entry !== null && item.part !== null && item.showsPart && !item.handed && !item.failed;
        let count = waiting ? 1 : 0;
        for (const child of item.children)
            count += partsOnTheirWay(child);
        return count;
    }

    // Waits until the picture stands: every card and large view that is to show has been made and
    // handed its data, and the bar has handed out its room. The parts are made one after another
    // after the list of the plugins is out, on a busy machine seconds after it: looking at a card
    // or at its place before that finds it missing or half set up.
    function made() {
        tryVerify(() => partsOnTheirWay(stage) === 0, 20000, "the display parts are made");
        arranged();
    }

    // Waits until the display has come to rest: no frame reached the screen for half a second.
    // Work that is under way (a picture still decoding, a movement that began late on a busy
    // machine) ends by itself and is waited out, however long it takes. What keeps drawing never
    // comes to rest and fails here. A wait of a fixed time ends before such work on a busy machine.
    function rested() {
        let quiet = false;
        for (let attempt = 0; attempt < 40 && !quiet; attempt++) {
            const before = harness.frames;
            wait(500);
            quiet = harness.frames === before;
        }
        verify(quiet, "the picture comes to rest");
    }

    // A finger that comes down at (x, y) in screen pixels, moves by (dx, dy) in `ms` and lifts.
    // A finger moves by (dx, dy) in `ms`. The touch areas measure the speed of a finger with
    // Device.elapsedMs(). That clock is stood at the times of the gesture, so a machine under
    // load (which stretches the real waits) does not turn a flick into a slow drag.
    function drag(x: real, y: real, dx: real, dy: real, ms: int) {
        const steps = 6;
        const start = Device.elapsedMs();
        Device.frozenElapsedMs = start;
        try {
            mousePress(harness, x, y);
            for (let i = 1; i <= steps; i++) {
                Device.frozenElapsedMs = start + ms * i / steps;
                mouseMove(harness, x + dx * i / steps, y + dy * i / steps, ms / steps);
            }
            mouseRelease(harness, x + dx, y + dy);
        } finally {
            Device.frozenElapsedMs = NaN;
        }
    }

    // Makes the mock stop answering (or answer again) and waits until it does.
    function serviceDown(down: bool) {
        harness.setDown(down);
        tryVerify(() => harness.mockDown === down);
    }

    // The card of a plugin outside the stack, with everything a test may look at.
    function cell(id: string): var {
        return stage.bar.cell(id);
    }

    // The POST calls the mock got since the scenario began. Waits until there is at least one.
    function calls(): var {
        for (let attempt = 0; attempt < 40; attempt++) {
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            if (harness.lastCalls.length > 0)
                break;
            wait(50);
        }
        return harness.lastCalls;
    }

    // What the display reported to the mock since the scenario began (`{"detail": ...}` ...), once
    // there are at least `count` reports.
    function reports(count: int): var {
        for (let attempt = 0; attempt < 40; attempt++) {
            harness.fetchReports();
            tryVerify(() => harness.lastReports !== null);
            if (harness.lastReports.length >= count)
                break;
            wait(50);
        }
        return harness.lastReports;
    }

    // Rows, columns and the bar place their items a step after a change (new rows, another order
    // or size): a tap aimed before that would land where the item is not yet. Waits until they did.
    // The lists and the bar put their placing off with Qt.callLater. Such calls run in the order
    // they were asked for, so a call of our own has run only after theirs. A wait of a fixed time
    // may end before them: under load it handles only part of what is waiting.
    function arranged() {
        let delivered = false;
        Qt.callLater(() => {
            delivered = true;
        });
        for (let pass = 0; !delivered && pass < 2000; pass++)
            wait(pass < 20 ? 0 : 5);
        verify(delivered, "the calls put off to the end of the step have run");
        if (isPolishScheduled(Window.window))
            verify(waitForPolish(Window.window, 5000), "the items were arranged");
    }

    // The reports of failed parts (`{"failed": ...}`), once there are at least `count` of them.
    // Other reports (the photo, the large view) may reach the mock before them: counting all
    // reports would stop the waiting too early.
    function failures(count: int): var {
        let failed = [];
        for (let attempt = 0; attempt < 40; attempt++) {
            failed = reports(0).filter(report => report.failed !== undefined);
            if (failed.length >= count)
                break;
            wait(50);
        }
        return failed;
    }

    // Taps a button that fades in with the controls, once it is there.
    function tapWhenShown(x: real, y: real) {
        tryVerify(() => stage.controls.shown);
        wait(250);
        mouseClick(harness, x, y);
    }
}
