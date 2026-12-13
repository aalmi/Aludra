import QtQuick
import Frame
import ".."
import "../../qml/app"

// Pairing: the code a phone asked for stands large in a
// box above everything until it is typed, ends or is closed. The page "Gekoppelte Geräte" lists
// the paired phones and computers and removes one after a question.
Harness {
    id: harness

    PairingCountdown {
        id: probe

        visible: false
    }

    SettingsTestCase {
        name: "Pairing"
        harness: harness

        readonly property var dialog: harness.pairingDialog
        readonly property var asked: ({
                "state": {
                    "pairing": {
                        "code": "042917",
                        "expires": 1782288681,
                        "remaining_ms": 105000
                    }
                }
            })
        readonly property var twoPaired: ({
                "state": {
                    "pairing": {
                        "devices": [
                            {
                                "id": "a1b2c3d4",
                                "kind": "iphone",
                                "paired_at": 1782200000
                            },
                            {
                                "id": "e5f60718",
                                "kind": "windows",
                                "paired_at": 1782280000
                            }
                        ]
                    }
                }
            })

        // The countdown under the code, and the clock for durations stood at `ms` after `start`.
        readonly property var countdown: dialog.detailItem
        property real startedAt: 0

        function standAt(ms: real) {
            Device.frozenElapsedMs = startedAt + ms;
            dialog.step();
        }

        function startCounting(scenario: var) {
            // A whole number: the end it gives is exact, as in operation up to a hair (see above).
            startedAt = Math.round(Device.elapsedMs());
            Device.frozenElapsedMs = startedAt;
            start(scenario);
            tryVerify(() => dialog.visible);
        }

        // The same code again would be no news to the display: it would keep the end it knows,
        // which a test may have reached already.
        function cleanup() {
            Device.frozenElapsedMs = NaN;
            start({});
        }

        function devices(): var {
            return harness.serviceState.pairing.devices.map(device => device.id);
        }

        function test_no_code_no_box() {
            start({});
            verify(!dialog.visible);
        }

        function test_the_code_stands_large_in_two_groups() {
            start(asked);
            tryVerify(() => dialog.visible);
            compare(dialog.title, "Code zum Koppeln");
            compare(dialog.figure, "042 917");
            compare(dialog.text, "Diesen Code auf dem Handy oder Computer eingeben.");
            const figure = findChild(dialog, "figure");
            verify(figure.visible);
            compare(figure.font.pixelSize, Style.fontDialogFigure.size);
            verify(dialog.cancelButton.visible && !dialog.confirmButton.visible, "only Abbrechen");
            compare(dialog.cancelButton.width, dialog.box.width, "across the whole box");
        }

        function test_the_countdown_says_how_long_the_code_is_valid() {
            startCounting(asked);
            compare(countdown.label.text, "Gültig noch 1:45");
            fuzzyCompare(countdown.arc.sweepAngle, 360 * 105 / 120, 0.01, "the ring is as full as the time left");
            fuzzyCompare(countdown.arc.startAngle + countdown.arc.sweepAngle, 270, 0.01, "what is left ends at the top");
            const width = countdown.label.implicitWidth;
            standAt(45000 + 1);
            compare(countdown.label.text, "Gültig noch 1:00");
            standAt(45000 + 1000);
            compare(countdown.label.text, "Gültig noch 0:59");
            compare(countdown.label.implicitWidth, width, "digits of equal width: the line does not jump");
            Device.frozenNowMs = harness.frozenNow + 3600000;
            standAt(45000 + 1000);
            Device.frozenNowMs = harness.frozenNow;
            compare(countdown.label.text, "Gültig noch 0:59", "setting the clock does not move it");
        }

        // An end measured from a fractional clock value comes out a hair off: never shown as 2:01.
        function test_the_seconds_are_whole_and_never_above_the_lifetime() {
            const cases = [[120000.00000001, "2:00"], [125000, "2:00"], [104000.0000001, "1:44"], [104000.6, "1:45"], [0.4, "0:00"]];
            for (const [ms, shown] of cases) {
                probe.leftMs = ms;
                compare(probe.label.text, "Gültig noch " + shown, String(ms));
            }
        }

        function test_the_last_ten_seconds_are_red() {
            startCounting(asked);
            standAt(105000 - 10001);
            compare(countdown.label.text, "Gültig noch 0:11");
            verify(!countdown.ending);
            verify(Qt.colorEqual(countdown.label.color, Style.colorTextSecondary));
            standAt(105000 - 10000);
            compare(countdown.label.text, "Gültig noch 0:10");
            verify(countdown.ending);
            tryVerify(() => Qt.colorEqual(countdown.label.color, Style.colorDestructive), 2000, "red after a soft change");
            verify(Qt.colorEqual(countdown.tint, Style.colorDestructive), "the ring as well");
        }

        function test_at_the_end_the_box_goes_at_once() {
            startCounting(asked);
            standAt(105000 - 1);
            compare(countdown.label.text, "Gültig noch 0:01");
            verify(dialog.visible);
            Device.frozenElapsedMs = startedAt + 105000;
            tryVerify(() => !dialog.visible, 2000, "the steps of the countdown see the end");
            compare(harness.serviceState.pairing.code, "042917", "without waiting for the service");
        }

        function test_a_new_code_starts_the_countdown_afresh() {
            startCounting(asked);
            standAt(105000);
            verify(!dialog.visible);
            start({
                "state": {
                    "pairing": {
                        "code": "718204",
                        "expires": 1782288696,
                        "remaining_ms": 120000
                    }
                }
            });
            tryVerify(() => dialog.visible);
            compare(dialog.figure, "718" + Texts.thinSpace + "204");
            compare(dialog.detailItem.label.text, "Gültig noch 2:00");
            compare(dialog.detailItem.arc.sweepAngle, 360, "the ring is full again");
            verify(!dialog.detailItem.ending);
        }

        function test_without_a_time_left_no_countdown() {
            start({
                "state": {
                    "pairing": {
                        "code": "042917",
                        "expires": 1782288696
                    }
                }
            });
            tryVerify(() => dialog.visible);
            compare(dialog.detailItem, null);
        }

        function test_closing_the_box_ends_the_code() {
            start(asked);
            tryVerify(() => dialog.visible);
            mouseClick(dialog.cancelButton);
            compare(posted("/api/v2/pairing/cancel"), {});
            tryVerify(() => !dialog.visible, 5000, "the service no longer names a code");
        }

        function test_the_box_goes_when_the_code_is_gone() {
            start(asked);
            tryVerify(() => dialog.visible);
            harness.apply({});
            tryVerify(() => !dialog.visible, 5000);
        }

        // In the night rest the service leaves the screen dark. The code waits
        // under the cover, and the tap that wakes the screen shows it instead of closing it.
        function test_in_the_night_rest_the_code_appears_after_a_tap() {
            startedAt = Math.round(Device.elapsedMs());
            Device.frozenElapsedMs = startedAt;
            start({
                "state": {
                    "device": {
                        "night": true,
                        "screen": "night"
                    },
                    "pairing": asked.state.pairing
                }
            });
            verify(harness.night.covering);
            verify(!dialog.visible, "the code waits under the cover");
            Device.frozenElapsedMs = startedAt + 30000;
            mouseClick(harness, 640, 400);
            verify(!harness.night.covering);
            verify(dialog.visible, "the tap shows the code");
            compare(countdown.label.text, "Gültig noch 1:15", "with the time left now");
            compare(posted("/api/v2/device"), {
                "action": "wake"
            });
            verify(!harness.lastCalls.some(call => call.path === "/api/v2/pairing/cancel"), "the tap did not close it");
        }

        function test_switched_off_the_code_waits_for_the_button() {
            start({
                "state": {
                    "device": {
                        "night": true,
                        "screen": "off"
                    },
                    "pairing": asked.state.pairing
                }
            });
            verify(!dialog.visible);
            mouseClick(harness, 640, 400);
            wait(Style.wakeTapGuard + 100);
            verify(!dialog.visible, "a tap does not switch the screen on, nor show the code");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "nor does it close the code");
        }

        function test_the_row_in_general_counts_the_devices() {
            openAt(twoPaired, "general");
            tryVerify(() => hasPart("pairedDevices"));
            compare(part("pairedDevices").title, "Gekoppelte Geräte");
            compare(part("pairedDevices").value, "2");
            verify(part("pairedDevices").chevron);
        }

        function test_the_page_lists_the_devices() {
            openAt(twoPaired, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            compare(page.title, "Gekoppelte Geräte");
            compare(part("device:a1b2c3d4/name").title, "iPhone");
            compare(part("device:a1b2c3d4/name").subtitle, "Gekoppelt am " + Texts.fullDate(1782200000 * 1000));
            compare(part("device:e5f60718/name").title, "Windows-Computer");
            compare(part("device:e5f60718/remove").title, "Gerät entfernen");
            compare(part("status").text, "");
        }

        // While a code is shown the pairing changes with every state. The devices stay the same,
        // and a list of the same content builds no row anew.
        function test_a_new_state_leaves_the_rows_under_the_finger() {
            openAt(twoPaired, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            const row = placed("device:a1b2c3d4/remove");
            mousePress(row);
            // As a state from the service: every part of it is a new object.
            harness.serviceState.pairing = Object.assign(JSON.parse(JSON.stringify(harness.serviceState.pairing)), {
                "expires": 1782288700
            });
            compare(part("device:a1b2c3d4/remove"), row, "the row was not built anew");
            mouseRelease(row);
            verify(sheet.dialog.open, "the press was not lost");
            mouseClick(sheet.dialog.cancelButton);
        }

        function test_removing_a_device_asks_first() {
            openAt(twoPaired, "general");
            tap("pairedDevices");
            tryCompare(sheet.stack, "depth", 2);
            const box = sheet.dialog;
            tap("device:a1b2c3d4/remove");
            verify(box.open);
            compare(box.title, "Gerät entfernen?");
            compare(box.text, "Das iPhone kann Aludra erst wieder einstellen, wenn es neu gekoppelt wird.");
            compare(box.confirmLabel, "Entfernen");
            mouseClick(box.cancelButton);
            compare(devices(), ["a1b2c3d4", "e5f60718"]);
            tap("device:a1b2c3d4/remove");
            mouseClick(box.confirmButton);
            compare(posted("/api/v2/pairing/forget"), {
                "id": "a1b2c3d4"
            });
            tryCompare(part("notice"), "text", "iPhone entfernt.");
            tryVerify(() => !hasPart("device:a1b2c3d4"));
            tap("device:e5f60718/remove");
            mouseClick(box.confirmButton);
            tryCompare(part("status"), "text", "Noch kein Handy oder Computer gekoppelt.");
        }
    }
}
