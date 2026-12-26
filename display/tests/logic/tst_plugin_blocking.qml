import QtQuick
import ".."
import "../../qml/app"

// A part whose JavaScript never ends is counted against its plugin whatever sets the loop off:
// the frame handing it something while it lives (it comes into view, its page is turned) or one
// of the frame's building blocks stepping inside it (which file the watchdog names for that. The
// abort itself is tests/units/tst_script_watchdog.cpp). The loop on new data is tst_plugins.qml.
Harness {
    id: harness

    PluginSlot {
        id: slot

        width: 300
        height: 100
        serviceState: harness.serviceState
        actions: harness.actions
    }

    // The frame's own code sets things off, as a timer of the stack does. Not the test function:
    // an abort would end it too.
    Timer {
        id: later

        // What it does when due: "show" brings the part into view, "turn" turns its page.
        property string step: ""
        property var turned: null

        interval: 1
        onTriggered: {
            if (step === "turn")
                turned = slot.turnPage(1);
            else
                slot.active = true;
        }
    }

    FrameTestCase {
        name: "PluginBlocking"
        harness: harness

        readonly property var catalog: harness.stage.catalog
        property int limit: 0
        // An abort takes 1.5 s of processor time, on a crowded machine many seconds.
        readonly property int patience: 60000

        // Loads the blocking card into the slot of this test with `data`.
        function hand(data: var) {
            start({
                "plugins": {
                    "blocking": {
                        "data": data
                    }
                }
            });
            const entry = catalog.entries.find(candidate => candidate.id === "blocking");
            verify(entry !== undefined);
            slot.entry = entry;
            slot.part = entry.card;
            tryVerify(() => slot.handed);
        }

        function init() {
            limit = harness.stage.watchdog.limitMs;
            harness.stage.watchdog.limitMs = 1500;
            catalog.strikes = ({});
            catalog.lastStrikes = ({});
        }

        function cleanup() {
            harness.stage.watchdog.limitMs = limit;
            slot.active = false;
            slot.part = null;
            slot.entry = null;
        }

        function test_a_loop_when_the_part_comes_into_view() {
            ignoreWarning(/JavaScript aborted in file:.*blocking/);
            hand({
                "blockWhenActive": true
            });
            later.step = "show";
            later.start();
            tryVerify(() => catalog.strikes["blocking"] === 1, patience);
            verify(slot.member("turns") > 0);
        }

        function test_a_loop_when_the_page_is_turned() {
            ignoreWarning(/JavaScript aborted in file:.*blocking/);
            hand({
                "blockOnTurn": true
            });
            later.turned = null;
            later.step = "turn";
            later.start();
            tryVerify(() => catalog.strikes["blocking"] === 1, patience);
            compare(later.turned, false, "the frame's code went on after the abort");
        }

        // The slot says whose part is being created, and that it is done (the loop itself is
        // tests/crash_restart.py).
        function test_a_part_being_created_is_known() {
            hand({});
            compare(catalog.makings, []);
            const entry = slot.entry;
            slot.part = null;
            slot.part = entry.card;
            compare(catalog.creating, "file://" + harness.serviceState.plugin("blocking").path + "/");
            tryVerify(() => slot.handed);
            compare(catalog.creating, "");
            // Another part follows while this one is still being created.
            slot.part = null;
            slot.part = entry.card;
            verify(!catalog.makings[0].large);
            slot.entry = Object.assign({}, entry, {
                "card": null,
                "detail": entry.card
            });
            verify(catalog.makings[0].large);
            slot.entry = entry;
            // Gone in the middle of it.
            slot.part = null;
            slot.part = entry.card;
            slot.entry = null;
            compare(catalog.makings, []);
        }

        function test_of_several_parts_the_only_large_view_is_meant() {
            const [one, two, three] = [slot, harness.stage, harness.surface];
            catalog.noteMaking(one, "/plugins/a b", false, true);
            compare(catalog.creating, "file:///plugins/a%20b/");
            catalog.noteMaking(two, "/plugins/two", false, true);
            compare(catalog.creating, "", "one of two cards: nobody knows which");
            catalog.noteMaking(three, "/plugins/three", true, true);
            compare(catalog.creating, "file:///plugins/three/");
            for (const maker of [one, two, three])
                catalog.noteMaking(maker, "", false, false);
            compare(catalog.creating, "");
        }

        // The timer that steps a `Pace` is declared in the frame's file. The handlers it sets off
        // are the part's.
        function test_a_building_block_stands_for_the_part_that_uses_it() {
            hand({});
            const watchdog = harness.stage.watchdog;
            const pace = findChild(slot, "blockingPace");
            verify(pace !== null);
            const timer = Array.from(pace.resources).find(resource => resource.interval !== undefined);
            verify(timer !== undefined, "the timer inside Pace");
            const card = "file://" + harness.serviceState.plugin("blocking").path + "/Card.qml";
            compare(watchdog.fileOf(timer), card);
            compare(watchdog.fileOf(pace), card);
            // A block the frame uses itself is the frame's.
            verify(watchdog.fileOf(later).endsWith("/tst_plugin_blocking.qml"));
            verify(watchdog.fileOf(harness.stage).indexOf("/plugins/") < 0);
        }
    }
}
