import QtQuick
import ".."

// Loading plugins from the list of the service: one by one, a broken one is only missing, and
// each display part gets exactly what the contract names.
Harness {
    id: harness

    FrameTestCase {
        name: "Plugins"
        harness: harness

        function ids(): var {
            return harness.stage.catalog.entries.map(entry => entry.id);
        }

        function probe(): var {
            tryVerify(() => findChild(harness, "probeCard") !== null);
            return findChild(harness, "probeCard");
        }

        // A test that failed half way leaves no large view open for the tests after it.
        function cleanup() {
            harness.stage.openedId = "";
        }

        function test_lists_enabled_plugins_in_the_order_of_the_service() {
            start({
                "only": ["sky", "clock", "weather"],
                "plugins": {
                    "weather": {
                        "enabled": false
                    }
                }
            });
            compare(ids(), ["sky", "clock"]);
        }

        function test_broken_plugin_is_only_missing() {
            ignoreWarning(/plugin broken: left out/);
            start({
                "plugins": {
                    "broken": {}
                }
            });
            compare(ids(), ["clock", "weather", "stocks", "news", "waste", "sky"]);
            tryVerify(() => harness.stage.bar.stack.shownIds.length === 4);
            verify(cell("weather").visible);
        }

        function test_plugin_failing_at_run_time_does_not_disturb_the_others() {
            ignoreWarning(/the crashing test plugin fails on purpose/);
            ignoreWarning(/Cannot read property 'deeper' of undefined/);
            start({
                "plugins": {
                    "crashing": {
                        "data": {
                            "anything": 1
                        }
                    }
                }
            });
            verify(ids().includes("crashing"));
            // Its card was made with the others (start): QML tells the failure of its binding
            // only once no part is being made any more.
            verify(harness.stage.bar.stack.cardOf("crashing").loaded);
            verify(harness.stage.bar.stack.shownIds.includes("news"));
            verify(cell("clock").visible);
        }

        // The real thing: a part whose JavaScript never ends when it is handed data. The watchdog
        // (tests/units/tst_script_watchdog.cpp) aborts it each time and names the plugin, although
        // the loop runs inside the frame's own code. The second time the plugin is switched off.
        function test_plugin_that_blocks_the_display_is_stopped_and_reported() {
            const limit = harness.stage.watchdog.limitMs;
            harness.stage.watchdog.limitMs = 1500;
            ignoreWarning(/JavaScript aborted in file:.*blocking/);
            ignoreWarning(/JavaScript aborted in file:.*blocking/);
            try {
                start({
                    "plugins": {
                        "blocking": {
                            "data": {
                                "block": true
                            }
                        }
                    }
                });
                tryVerify(() => harness.stage.catalog.strikes["blocking"] === 1, 60000);
                verify(ids().includes("blocking"), "once may be a slow moment of the device");
                start({
                    "plugins": {
                        "blocking": {
                            "data": {
                                "block": true,
                                "again": 1
                            }
                        }
                    }
                });
                tryVerify(() => !ids().includes("blocking"), 60000);
                const failed = failures(1);
                compare(failed, [
                    {
                        "failed": {
                            "plugin": "blocking",
                            "reason": "blocked"
                        }
                    }
                ]);
                verify(cell("clock").visible);
            } finally {
                harness.stage.watchdog.limitMs = limit;
            }
        }

        // What the frame makes of an abort, whatever the cause.
        function test_plugin_whose_javascript_blocked_twice_is_switched_off_and_reported() {
            start({
                "plugins": {
                    "probe": {
                        "data": {}
                    }
                }
            });
            const file = "file://" + harness.serviceState.plugin("probe").path + "/Card.qml";
            // The handler runs at once (a signal emitted from QML): nothing to wait for.
            harness.stage.watchdog.interrupted(file);
            compare(harness.stage.catalog.strikes["probe"], 1);
            verify(ids().includes("probe"), "once may be a slow moment of the device");
            harness.stage.watchdog.interrupted("file:///somewhere/else/Main.qml");
            harness.stage.watchdog.interrupted(file);
            tryVerify(() => !ids().includes("probe"));
            const failed = failures(1);
            compare(failed, [
                {
                    "failed": {
                        "plugin": "probe",
                        "reason": "blocked"
                    }
                }
            ]);
            verify(cell("clock").visible);
        }

        // Two slow moments far apart (here: further apart than a shortened memory) are no reason.
        function test_strikes_far_apart_do_not_switch_a_plugin_off() {
            start({
                "plugins": {
                    "probe": {
                        "data": {}
                    }
                }
            });
            const catalog = harness.stage.catalog;
            const memory = catalog.strikeMemoryMs;
            const file = "file://" + harness.serviceState.plugin("probe").path + "/Card.qml";
            try {
                catalog.strikeMemoryMs = 50;
                harness.stage.watchdog.interrupted(file);
                wait(150);
                harness.stage.watchdog.interrupted(file);
                compare(catalog.strikes["probe"], 1);
                verify(ids().includes("probe"));
            } finally {
                catalog.strikeMemoryMs = memory;
            }
        }

        function test_card_that_does_not_load_is_reported() {
            ignoreWarning(/plugin broken: left out/);
            start({
                "plugins": {
                    "broken": {}
                }
            });
            const failed = failures(1);
            compare(failed, [
                {
                    "failed": {
                        "plugin": "broken",
                        "reason": "load"
                    }
                }
            ]);
        }

        function test_plugin_switched_off_by_an_earlier_display_is_not_loaded() {
            start({
                "plugins": {
                    "probe": {
                        "status": "error",
                        "display_failure": "blocked",
                        "data": {}
                    }
                }
            });
            verify(!ids().includes("probe"));
            verify(ids().includes("clock"));
        }

        function test_nonsense_data_does_not_disturb_the_others() {
            start({
                "plugins": {
                    "weather": {
                        "data": "nonsense"
                    },
                    "stocks": {
                        "data": {
                            "quotes": 5
                        }
                    },
                    "news": {
                        "data": {
                            "items": {}
                        }
                    },
                    "waste": {
                        "data": {
                            "pickups": [3, null]
                        }
                    },
                    "sky": {
                        "data": []
                    }
                }
            });
            tryVerify(() => harness.stage.bar.stack.shownIds.length === 4);
            verify(cell("clock").visible);
        }

        function test_plugin_outside_the_allowed_directories_is_refused() {
            ignoreWarning(/refused: outside the program and plugin directories/);
            ignoreWarning(/plugin outside: left out/);
            start({
                "plugins": {
                    "outside": {
                        "path": "display/tests-outside/plugin"
                    }
                }
            });
            verify(!ids().includes("outside"));
            verify(ids().includes("clock"));
        }

        function test_part_gets_what_the_contract_names() {
            start({
                "only": ["probe"],
                "plugins": {
                    "probe": {
                        "data": {
                            "x": 2
                        },
                        "settings": {
                            "a": 1
                        },
                        "has_detail": true
                    }
                }
            });
            const card = probe();
            tryCompare(card, "active", true);
            compare(card.content.x, 2);
            compare(card.settings.a, 1);
            compare(card.context.place.name, "Berlin");
            compare(card.status, "ok");
            compare(card.message, "");
            verify(card.session !== null);
            compare(card.files.toString(), harness.service + "/api/v2/plugins/probe/files/");
        }

        function test_card_and_large_view_share_one_session() {
            start({
                "only": ["probe"],
                "plugins": {
                    "probe": {
                        "data": {},
                        "has_detail": true
                    }
                }
            });
            const card = probe();
            harness.stage.open("probe");
            // The large view is there before the frame has handed it anything.
            made();
            verify(card.session !== null);
            compare(findChild(harness, "probeDetail").session, card.session);
            harness.stage.close();
        }

        function test_unchanged_state_sets_nothing_again() {
            start({
                "only": ["probe", "clock"],
                "plugins": {
                    "probe": {
                        "data": {
                            "x": 1
                        }
                    }
                }
            });
            const card = probe();
            const before = card.contentChanges;
            // The state asked for once more is the same: waits for that answer, however long it takes.
            const asked = harness.serviceState.refresh();
            tryVerify(() => harness.serviceState.shownTicket >= asked);
            // Another plugin changes: the probe must not be touched.
            harness.actions.changePluginSettings("clock", {
                "seconds": false
            });
            tryVerify(() => harness.serviceState.plugin("clock").settings.seconds === false);
            compare(card.contentChanges, before);
        }

        function test_states_are_drawn_by_the_frame() {
            start({
                "only": ["weather", "stocks", "news"],
                "plugins": {
                    "weather": {
                        "status": "setup",
                        "data": null,
                        "message": "Für das Wetter in den Einstellungen einen Ort wählen."
                    },
                    "stocks": {
                        "status": "empty",
                        "data": null
                    },
                    "news": {
                        "status": "error",
                        "data": null
                    }
                }
            });
            const weather = cell("weather");
            verify(weather.visible);
            compare(weather.stateText, "Für das Wetter in den Einstellungen einen Ort wählen.");
            verify(!weather.opens);
            mouseClick(weather);
            compare(harness.stage.detailId, "");
            const stack = stage.bar.stack;
            compare(stack.cardOf("stocks").stateText, "Aktien: Die Daten werden geladen …");
            compare(stack.cardOf("news").stateText, "Nachrichten ist gerade nicht verfügbar.");
            verify(!stack.cardOf("stocks").opens);
        }
    }
}
