import QtQuick
import Frame.Host
import ".."

// A display that starts after a crash: what the watchdog of the one before wrote down counts
// (PluginCatalog.takeEarlier). The way of the real program is tests/crash_restart.py.
Harness {
    id: harness

    // Has the record of an earlier display, and notes what is dropped of it and what the service
    // said about the plugin by then.
    ScriptWatchdog {
        id: earlier

        property var aborts: []
        property var dropped: []

        function recorded(): var {
            return aborts;
        }

        function forget(directory: string) {
            dropped = dropped.concat([[directory, harness.serviceState.plugin("probe")?.display_failure ?? ""]]);
        }
    }

    FrameTestCase {
        name: "PluginCrash"
        harness: harness

        readonly property string directory: decodeURIComponent(Qt.resolvedUrl("../plugins/probe").toString().replace(/^file:\/\//, ""))

        function ids(): var {
            return harness.stage.catalog.entries.map(entry => entry.id);
        }

        // Shows the probe for the first time, with aborts that long ago on record.
        function startAfter(aborts: var, probe: var) {
            const catalog = harness.stage.catalog;
            start({});
            catalog.watchdog = earlier;
            catalog.refused = [];
            catalog.strikes = ({});
            catalog.lastStrikes = ({});
            catalog.earlierTaken = false;
            earlier.dropped = [];
            earlier.aborts = aborts.map(agoMs => ({
                        "file": "file://" + directory + "/Card.qml",
                        "agoMs": agoMs
                    }));
            start({
                "plugins": {
                    "probe": probe
                }
            });
            compare(harness.serviceState.plugin("probe").path, directory);
            verify(catalog.earlierTaken);
        }

        function test_one_abort_may_be_a_slow_moment() {
            startAfter([9000], {
                "data": {}
            });
            compare(harness.stage.catalog.strikes["probe"], 1);
            verify(ids().includes("probe"));
            compare(earlier.dropped, []);
        }

        function test_two_aborts_keep_the_plugin_out() {
            startAfter([60000, 9000, 1000], {
                "data": {}
            });
            // Never compiled, so none of its code has run.
            compare(harness.stage.catalog.records["probe"], undefined);
            verify(!ids().includes("probe"));
            verify(ids().includes("clock"));
            compare(failures(1), [
                {
                    "failed": {
                        "plugin": "probe",
                        "reason": "blocked"
                    }
                }
            ]);
        }

        // A display that crashes again before the service knows leaves the record to the next one.
        function test_the_record_is_dropped_only_once_the_service_knows() {
            startAfter([9000, 1000], {
                "data": {}
            });
            tryVerify(() => earlier.dropped.length > 0);
            compare(earlier.dropped, [[directory, "blocked"]]);
        }

        function test_aborts_far_apart_do_not_count() {
            startAfter([harness.stage.catalog.strikeMemoryMs + 9000, 1000], {
                "data": {}
            });
            verify(ids().includes("probe"));
        }

        function test_a_plugin_switched_off_since_starts_afresh() {
            startAfter([9000, 1000], {
                "enabled": false
            });
            compare(harness.stage.catalog.strikes["probe"], undefined);
            verify(!harness.stage.catalog.refused.includes("probe"));
            compare(earlier.dropped.length, 2);
        }
    }
}
