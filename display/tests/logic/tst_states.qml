import QtQuick
import Frame
import ".."

// States of the whole display: service not there yet, service gone and back, night rest,
// no photos, no widgets, bar on the left.
Harness {
    id: harness

    FrameTestCase {
        name: "States"
        harness: harness

        // Runs first (the names of the other tests sort after it): the display starts before the service.
        function test_0_waits_for_a_service_that_is_not_there_yet() {
            ignoreWarning(/service: state not available/);
            harness.apply({
                "down": true
            });
            tryVerify(() => harness.wantedRevision >= 0);
            harness.serviceState.service = harness.service;
            tryVerify(() => harness.serviceState.failures > 0);
            verify(!harness.serviceState.known);
            verify(!stage.bar.visible, "a black stage until the first state has arrived");
            verify(!stage.photos.visible);
            verify(harness.night.power.lit && !harness.night.power.dark, "the panel stays on without a state");
            harness.apply({});
            tryVerify(() => harness.serviceState.known, 10000);
            tryVerify(() => stage.bar.visible);
            tryVerify(() => stage.photos.front.ready);
        }

        function test_service_gone_keeps_the_last_state_and_says_so() {
            start({});
            ignoreWarning(/service: state not available/);
            harness.apply({
                "down": true
            });
            compare(stage.notice.text, "");
            tryCompare(stage.notice, "text", Texts.serviceUnreachable, Style.intervalStateSync * (Style.stateSyncFailuresBeforeNotice + 1));
            verify(cell("weather").visible, "the last state stays");
            harness.apply({});
            tryCompare(stage.notice, "text", "", 10000);
        }

        function battery(percent: int, charging: bool, warning: var): var {
            return {
                "state": {
                    "device": {
                        "battery": {
                            "percent": percent,
                            "charging": charging,
                            "warning": warning
                        }
                    }
                }
            };
        }

        function test_battery_warning_stands_until_the_service_takes_it_back() {
            start(battery(12, false, "low"));
            tryCompare(stage.notice, "text", "Akku bei 12 %. Bitte das Netzteil anschließen.");
            stage.notice.show(Texts.actionFailed);
            compare(stage.notice.text, Texts.actionFailed, "a passing sentence goes before it");
            stage.notice.passing = "";
            compare(stage.notice.text, "Akku bei 12 %. Bitte das Netzteil anschließen.", "and it is back after it");
            const cases = [[battery(40, true, "weak_charger"), Texts.batteryWeakCharger], [battery(4, false, "shutdown"), Texts.batteryShutdown], [battery(12, true, null), ""], [battery(12, false, "overheated"), ""], [battery(99, true, null), ""]];
            for (const [scenario, expected] of cases) {
                start(scenario);
                compare(stage.notice.text, expected, JSON.stringify(scenario));
            }
        }

        function test_battery_warning_gives_way_to_a_frame_that_does_not_answer() {
            start(battery(12, false, "low"));
            tryVerify(() => stage.notice.text !== "");
            ignoreWarning(/service: state not available/);
            harness.apply({
                "down": true
            });
            tryCompare(stage.notice, "text", Texts.serviceUnreachable, Style.intervalStateSync * (Style.stateSyncFailuresBeforeNotice + 1));
            harness.apply(battery(12, false, "low"));
            tryVerify(() => stage.notice.text.startsWith("Akku bei 12 %"), 10000);
        }

        function test_night_rest_covers_everything_and_a_tap_wakes() {
            start({
                "state": {
                    "device": {
                        "night": true
                    }
                }
            });
            verify(harness.night.covering);
            verify(!stage.visible, "everything under the night rest rests");
            verify(!harness.night.power.lit);
            tryVerify(() => harness.night.power.dark, 1000, "the panel goes off behind the cover");
            mouseClick(harness, 1060, 300);
            verify(!harness.night.covering);
            verify(harness.night.power.lit && !harness.night.power.dark, "on in the moment of the tap");
            verify(stage.visible);
            compare(stage.detailId, "", "the waking tap opens nothing");
            compare(calls()[0], {
                "path": "/api/v2/device",
                "body": {
                    "action": "wake"
                }
            });
            mouseClick(harness, 1060, 300);
            compare(stage.detailId, "", "nor does a tap right after it");
            wait(Style.wakeTapGuard + 100);
            mouseClick(harness, 1060, 300);
            compare(stage.detailId, "weather");
            stage.openedId = "";
        }

        function test_screen_switched_off_with_the_button_wakes_by_the_button_only() {
            start({});
            tryVerify(() => harness.serviceState.eventsConnected);
            harness.pressPowerButton();
            tryVerify(() => harness.night.covering, 500, "off at once");
            verify(!stage.visible, "everything under it rests");
            tryVerify(() => harness.night.power.dark, 1000, "the panel goes off behind the cover");
            mouseClick(harness, 1060, 300);
            wait(Style.wakeTapGuard + 100);
            verify(harness.night.covering, "a tap does not switch it on");
            verify(harness.night.power.dark, "nor the panel");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "nor does it ask the service to");
            harness.pressPowerButton();
            tryVerify(() => !harness.night.covering, 500, "the button switches it on");
            verify(harness.night.power.lit && !harness.night.power.dark, "and the panel with it");
            verify(stage.visible);
            mouseClick(harness, 1060, 300);
            compare(stage.detailId, "weather", "and a tap works at once: it did not wake anything");
            stage.openedId = "";
        }

        function test_no_photos_says_what_to_do() {
            start({
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 0,
                            "revision": 5
                        }
                    }
                }
            });
            tryVerify(() => stage.photos.empty);
            verify(!stage.slideshow.canStep);
        }

        function test_without_widgets_the_photo_fills_the_screen() {
            start({
                "only": []
            });
            tryVerify(() => !stage.bar.visible);
            compare(stage.photos.width, stage.width);
            compare(stage.photos.height, stage.height);
            compare(stage.photos.radius, 0);
        }

        function test_bar_on_the_left() {
            start({
                "state": {
                    "layout": {
                        "bar_side": "left"
                    }
                }
            });
            compare(stage.bar.x, 0);
            compare(stage.photos.mapToItem(stage, 0, 0).x, Style.arrangement.barSize);
        }

        function test_settings_of_the_slideshow_are_followed() {
            start({
                "state": {
                    "slideshow": {
                        "interval_s": 1,
                        "fit": "cover",
                        "caption": false
                    }
                }
            });
            compare(stage.slideshow.interval, Style.slideshowMinInterval, "never faster than the minimum");
            verify(stage.slideshow.cover);
            verify(!stage.slideshow.captions);
        }

        function test_list_fetched_anew_with_the_same_photo_shows_it_without_waiting() {
            // Three lists in a row with the one photo: each layer has shown it once by then.
            for (const revision of [5, 6, 7]) {
                start({
                    "state": {
                        "slideshow": {
                            "photos": {
                                "count": 1,
                                "revision": revision
                            }
                        }
                    }
                });
                tryVerify(() => stage.photos.front.ready && stage.photos.pending < 0, 3000, "list " + revision);
            }
        }

        function test_picture_turns_with_the_setting_of_the_service() {
            const main = Qt.createComponent("../../qml/app/Main.qml");
            compare(main.status, Component.Ready, main.errorString());
            harness.apply({
                "state": {
                    "device": {
                        "rotation": 90
                    }
                }
            });
            tryVerify(() => harness.wantedRevision >= 0);
            const window = createTemporaryObject(main, harness, {
                "service": harness.service,
                "windowedWidth": 800,
                "windowedHeight": 1280
            });
            tryCompare(window, "turn", 90, 10000);
            verify(window.sideways);
            compare(window.pixelScale, 1.42);
            // A new rotation is followed by the running display: the service does not restart it.
            harness.apply({
                "state": {
                    "device": {
                        "rotation": 180
                    }
                }
            });
            tryCompare(window, "turn", 180, 10000);
            verify(!window.sideways);
        }
    }
}
