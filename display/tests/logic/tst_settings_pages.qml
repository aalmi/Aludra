import QtQuick
import Frame
import ".."

// The sections Fotos, Diashow, Anzeige & Helligkeit and what Allgemein says about the device:
// every setting changes what it says, and what the pages show follows the state. What Allgemein
// does (report, restart, clock) is tst_settings_general.qml.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsPages"
        harness: harness

        function rowValue(title: string): string {
            let row;
            tryVerify(() => {
                const rows = [];
                collect(page.contentItem, rows);
                row = rows.find(entry => entry.title === title && entry.visible);
                return row !== undefined;
            }, 3000, "a row " + title);
            return row.value;
        }

        function collect(item: var, rows: var) {
            if (item.title !== undefined && item.value !== undefined)
                rows.push(item);
            for (const child of item.children)
                collect(child, rows);
        }

        function test_photos_page_counts_and_names_the_address() {
            openAt({
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 14,
                            "internal": 6,
                            "revision": 9
                        }
                    }
                }
            }, "photos");
            compare(rowValue("Fotos hinzufügen"), "http://192.168.0.42");
            compare(rowValue("Insgesamt"), "14 Fotos");
            compare(rowValue("Im Gerät"), "6 Fotos");
            compare(rowValue("Auf der SD-Karte"), "8 Fotos");
            compare(rowValue("Freier Speicher im Gerät"), "5,2 GB");
            verify(!hasPart("setUpWifi"));
        }

        function test_photos_page_without_wifi_leads_to_wifi() {
            openAt({
                "state": {
                    "device": {
                        "wifi": {
                            "connected": false,
                            "address": null
                        },
                        "storage": {
                            "card": null,
                            "free_mb": 812
                        }
                    },
                    "slideshow": {
                        "photos": {
                            "count": 1,
                            "internal": 1,
                            "revision": 9
                        }
                    }
                }
            }, "photos");
            compare(rowValue("Fotos hinzufügen"), "Nur mit WLAN");
            compare(rowValue("Insgesamt"), "1 Foto");
            compare(rowValue("Auf der SD-Karte"), "Nicht eingesteckt");
            compare(rowValue("Freier Speicher im Gerät"), "812 MB");
            tap("setUpWifi");
            tryCompare(sheet, "section", "wifi");
        }

        function test_slideshow_switches_change_their_setting() {
            openAt({}, "slideshow");
            const switches = {
                "shuffle": ["shuffle", true],
                "transition": ["transition", false],
                "caption": ["caption", false],
                "fit": ["fit", "cover"]
            };
            for (const name in switches) {
                const key = switches[name][0];
                const before = part(name).on;
                tap(name);
                compare(part(name).on, !before, name + " follows the finger at once");
                tryVerify(() => harness.serviceState.slideshow[key] === switches[name][1], 3000, name);
                compare(part(name).on, !before);
            }
            compare(posted("/api/v2/settings", body => "fit" in body).fit, "cover");
        }

        function test_fullscreen_brings_its_zoom_and_its_time() {
            openAt({}, "slideshow");
            verify(!hasPart("fullscreenZoom") && !hasPart("fullscreenClock"), "of no use without it");
            tap("fullscreen");
            tryVerify(() => hasPart("fullscreenZoom") && hasPart("fullscreenClock"));
            verify(part("fullscreenZoom").on && !part("fullscreenClock").on);
            tap("fullscreenZoom");
            tap("fullscreenClock");
            tryVerify(() => harness.serviceState.slideshow.fullscreen_clock === true);
            compare(harness.serviceState.slideshow.fullscreen, true);
            compare(harness.serviceState.slideshow.fullscreen_zoom, false);
        }

        function test_fullscreen_schedule_shows_its_times() {
            openAt({
                "state": {
                    "slideshow": {
                        "fullscreen": true
                    }
                }
            }, "slideshow");
            verify(!hasPart("fullscreenFrom") && !hasPart("fullscreenUntil"));
            tap("fullscreenSchedule");
            tryVerify(() => hasPart("fullscreenFrom") && hasPart("fullscreenUntil"));
            compare(part("fullscreenFrom").value, "18:00 Uhr");
            const stepper = findChild(part("fullscreenFrom"), "stepper");
            stepper.stepped(-1);
            compare(part("fullscreenFrom").value, "17:30 Uhr");
            tryVerify(() => harness.serviceState.slideshow.fullscreen_schedule.from === "17:30");
            compare(harness.serviceState.slideshow.fullscreen_schedule.enabled, true);
        }

        function test_changes_of_one_moment_are_sent_together() {
            openAt({}, "slideshow");
            tap("shuffle");
            tap("caption");
            const body = posted("/api/v2/settings");
            compare(body, {
                "shuffle": true,
                "caption": false
            });
            compare(harness.lastCalls.length, 1);
        }

        function test_duration_slider_has_ten_steps() {
            openAt({}, "slideshow");
            const slider = page.durationRow.slider;
            compare(slider.steps, 10);
            compare(slider.position, 1);
            compare(rowValue("Anzeigedauer pro Foto"), "10 Sekunden");
            mousePress(slider, slider.width - 20, slider.height / 2);
            compare(rowValue("Anzeigedauer pro Foto"), "10 Sekunden", "a finger coming down sets nothing");
            mouseMove(slider, slider.width - 2, slider.height / 2);
            compare(rowValue("Anzeigedauer pro Foto"), "1 Stunde", "the value follows the finger");
            mouseMove(slider, slider.width * 0.5, slider.height / 2);
            mouseMove(slider, 14 + (slider.width - 28) * 4 / 9, slider.height / 2);
            compare(rowValue("Anzeigedauer pro Foto"), "1 Minute");
            verify(slider.dragging);
            mouseRelease(slider, 14 + (slider.width - 28) * 4 / 9, slider.height / 2);
            tryVerify(() => harness.serviceState.slideshow.interval_s === 60);
            compare(slider.position, 4);
        }

        function test_slider_under_the_finger_ignores_the_state() {
            openAt({}, "slideshow");
            const slider = page.durationRow.slider;
            mousePress(slider, slider.width - 20, slider.height / 2);
            mouseMove(slider, slider.width - 2, slider.height / 2);
            wait(Style.delaySaveSettings + 300);
            harness.actions.post("/api/v2/settings", {
                "interval_s": 5
            });
            tryVerify(() => harness.serviceState.slideshow.interval_s === 5);
            compare(slider.shown, 9, "the thumb stays under the finger");
            mouseRelease(slider, slider.width - 2, slider.height / 2);
            compare(slider.shown, 0, "and follows the state once the finger is gone");
        }

        // A duration between the steps (set from elsewhere) stands at the closest one, as on the phone.
        function test_duration_between_two_steps_stands_at_the_closest() {
            openAt({}, "slideshow");
            compare(page.durationStep(7), 0);
            compare(page.durationStep(8), 1);
            compare(page.durationStep(90), 4, "of two equally close the shorter");
            compare(page.durationStep(100), 5);
            compare(page.durationStep(86400), 9);
        }

        function test_brightness_is_set_in_steps_of_five() {
            openAt({}, "display");
            const slider = page.brightnessRow.slider;
            compare(slider.steps, 20);
            compare(slider.position, 13, "70 %");
            mouseClick(slider, 2, slider.height / 2);
            tryVerify(() => harness.serviceState.device.brightness === 5);
            mouseClick(slider, slider.width - 2, slider.height / 2);
            tryVerify(() => harness.serviceState.device.brightness === 100);
        }

        // A finger that comes down on the slider and scrolls the page must not set the brightness
        // (it stood at the darkest step, wherever the finger happened to land).
        function test_scrolling_from_the_slider_sets_nothing() {
            openAt({}, "display");
            const slider = page.brightnessRow.slider;
            const from = slider.mapToItem(harness, 2, slider.height / 2);
            drag(from.x, from.y, 6, -120, 200);
            compare(slider.shown, 13, "the thumb stayed");
            wait(Style.delaySaveSettings + 300);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "nothing was sent");
            compare(harness.serviceState.device.brightness, 70);
        }

        function test_brightness_is_missing_where_the_device_cannot_set_it() {
            openAt({
                "state": {
                    "device": {
                        "brightness_adjustable": false
                    }
                }
            }, "display");
            verify(!page.brightnessRow.visible);
            compare(page.brightnessRow.height, 0);
        }

        function test_night_rest_switch_shows_and_hides_its_times() {
            openAt({}, "display");
            verify(part("nightFrom").visible);
            compare(part("nightFrom").value, "23:00 Uhr");
            tap("night");
            tryVerify(() => !part("nightFrom").visible && !part("nightUntil").visible);
            tryVerify(() => harness.serviceState.device.night_rest.enabled === false);
            tap("night");
            tryVerify(() => part("nightUntil").visible);
        }

        function test_night_times_step_by_half_hours_over_midnight() {
            openAt({}, "display");
            const stepper = findChild(part("nightFrom"), "stepper");
            mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            compare(part("nightFrom").value, "23:30 Uhr");
            mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            compare(part("nightFrom").value, "00:00 Uhr");
            mouseClick(stepper, 10, stepper.height / 2);
            mouseClick(stepper, 10, stepper.height / 2);
            mouseClick(stepper, 10, stepper.height / 2);
            compare(part("nightFrom").value, "22:30 Uhr");
            tryVerify(() => harness.serviceState.device.night_rest.from === "22:30");
        }

        function test_holding_a_stepper_keeps_counting() {
            openAt({}, "display");
            const stepper = findChild(part("nightUntil"), "stepper");
            mousePress(stepper, stepper.width - 10, stepper.height / 2);
            // Held until it has counted several times, not for a time: a busy machine counts late.
            tryVerify(() => !["07:00 Uhr", "07:30 Uhr"].includes(part("nightUntil").value), 5000, "counted several times");
            mouseRelease(stepper, stepper.width - 10, stepper.height / 2);
            const value = part("nightUntil").value;
            wait(300);
            compare(part("nightUntil").value, value, "letting go does not count once more");
        }

        function test_rotation_turns_by_ninety_degrees_at_once() {
            openAt({}, "display");
            compare(part("rotation").value, "0°");
            tap("rotation");
            compare(part("rotation").value, "90°");
            compare(posted("/api/v2/settings").rotation, 90);
            harness.actions.post("/api/v2/settings", {
                "rotation": 0
            });
            tryVerify(() => harness.serviceState.device.rotation === 0);
        }

        // A regular question was sent after the change and answered before it, unchanged.
        function test_a_change_does_not_jump_back_when_a_question_overtakes_it() {
            openAt({}, "display");
            const row = part("rotation");
            scrollTo(row);
            const seen = [];
            const note = () => seen.push(row.value);
            row.valueChanged.connect(note);
            mouseClick(row);
            const state = harness.serviceState;
            verify(state.noteAnswer(null, state.ticket()));
            tryVerify(() => state.device.rotation === 90);
            tryVerify(() => Object.keys(page.edits.core).length === 0);
            row.valueChanged.disconnect(note);
            compare(seen, ["90°"], "the old value does not come back in between");
            harness.actions.post("/api/v2/settings", {
                "rotation": 0
            });
            tryVerify(() => state.device.rotation === 0);
        }

        function test_general_page_shows_the_device() {
            openAt({}, "general");
            compare(rowValue("Adresse im WLAN"), "http://192.168.0.42");
            compare(rowValue("Akku"), "99 %");
            compare(rowValue("Freier Speicher"), "5,2 GB");
            compare(rowValue("Softwareversion"), "2026.11.0");
            compare(rowValue("Datum und Uhrzeit"), "24.06.2026, 10:09 Uhr");
            compare(part("dateTime").subtitle, "Wird über das WLAN automatisch gestellt");
            openAt({
                "state": {
                    "device": {
                        "battery": {
                            "percent": 40,
                            "charging": false
                        },
                        "software": "2026-06-01",
                        "clock_synchronised": false
                    }
                }
            }, "general");
            compare(rowValue("Akku"), "40 %, lädt nicht");
            compare(rowValue("Softwareversion"), "01.06.2026");
            compare(part("dateTime").subtitle, "");
            openAt({
                "state": {
                    "device": {
                        "battery": null,
                        "software": ""
                    }
                }
            }, "general");
            verify(!part("battery").visible);
            verify(!part("software").visible);
        }

        function test_general_page_tells_the_last_start_and_how_the_run_before_ended() {
            openAt({}, "general");
            compare(rowValue("Letzter Neustart"), "24.06.2026, 08:09 Uhr");
            compare(part("lastStart").subtitle, "Neu gestartet für ein Update");
            const ends = {
                "shutdown_power_button": "Ausgeschaltet mit dem Einschaltknopf",
                "battery_empty": "Der Akku war leer",
                "unexpected": "Unerwartet aus: Absturz oder Stromausfall",
                "first": "Erster Start"
            };
            for (const end of Object.keys(ends)) {
                openAt({
                    "state": {
                        "device": {
                            "last_start": {
                                "at": 1782288576 - 60,
                                "previous_end": end,
                                "previous_end_at": null
                            }
                        }
                    }
                }, "general");
                compare(part("lastStart").subtitle, ends[end], end);
                compare(rowValue("Letzter Neustart"), "24.06.2026, 10:08 Uhr");
            }
            openAt({
                "state": {
                    "device": {
                        "last_start": null
                    }
                }
            }, "general");
            verify(!part("lastStart").visible, "a service that recorded no start: no row");
        }
    }
}
