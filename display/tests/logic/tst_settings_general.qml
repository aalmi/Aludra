import QtQuick
import Frame
import ".."

// What the section Allgemein does: the diagnosis report, restarting and switching off after a
// question, and date, time and time zone.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsGeneral"
        harness: harness

        function test_diagnosis_report_tells_how_it_ended() {
            openAt({}, "general");
            compare(part("diagnosisNote").text, Texts.diagnosisHint);
            scrollTo(part("diagnosis"));
            mouseClick(part("diagnosis"));
            compare(part("diagnosisNote").text, Texts.diagnosisRunning);
            verify(!part("diagnosis").enabled, "the row waits");
            tryCompare(part("diagnosisNote"), "text", Texts.diagnosisWritten);
            verify(part("diagnosis").enabled);
            openAt({
                "diagnosis": "failed"
            }, "general");
            tap("diagnosis");
            tryCompare(part("diagnosisNote"), "text", Texts.diagnosisFailed);
            verify(part("diagnosisNote").failed);
        }

        // Between the answer to the request and the state that knows of it, the state still tells
        // of the report before: that is not what this one came to.
        function test_diagnosis_report_never_tells_of_the_one_before() {
            openAt({
                "state": {
                    "device": {
                        "diagnosis": "failed"
                    }
                }
            }, "general");
            const note = part("diagnosisNote");
            const seen = [];
            const record = () => seen.push(note.text);
            note.textChanged.connect(record);
            scrollTo(part("diagnosis"));
            mouseClick(part("diagnosis"));
            tryCompare(note, "text", Texts.diagnosisWritten);
            note.textChanged.disconnect(record);
            compare(seen, [Texts.diagnosisRunning, Texts.diagnosisWritten]);
            verify(!note.failed);
        }

        function test_restart_and_shutdown_ask_first() {
            openAt({}, "general");
            const dialog = sheet.dialog;
            tap("shutdown");
            verify(dialog.open);
            compare(dialog.title, "Aludra ausschalten?");
            compare(dialog.text, "Zum Einschalten später den Knopf am Tablet drücken.");
            compare(dialog.confirmLabel, "Ausschalten");
            mouseClick(dialog.cancelButton);
            verify(!dialog.open);
            wait(200);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0, "cancelled: nothing was asked of the service");
            tap("restart");
            compare(dialog.title, "Aludra neu starten?");
            mouseClick(dialog.confirmButton);
            compare(posted("/api/v2/device"), {
                "action": "restart"
            });
            tryVerify(() => dialog.open && !dialog.answerable);
            compare(dialog.title, "Aludra startet neu …");
            verify(sheet.host.serviceState.leaving, "the start view shows the logo until the end");
            sheet.host.serviceState.leaving = false;
            dialog.close();
        }

        function test_date_and_time_are_set_part_by_part() {
            openAt({}, "general");
            tap("dateTime");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("hour").value, "10");
            compare(part("minute").value, "09");
            compare(part("month").value, "Juni");
            const step = (name, direction, times) => {
                const stepper = findChild(part(name), "stepper");
                for (let i = 0; i < times; i++)
                    mouseClick(stepper, direction > 0 ? stepper.width - 10 : 10, stepper.height / 2);
            };
            step("minute", -1, 10);
            compare(part("minute").value, "59", "a part runs around at its end");
            step("day", 1, 7);
            compare(part("day").value, "1", "June has 30 days");
            step("day", -1, 1);
            step("month", -1, 4);
            compare(part("month").value, "Februar");
            compare(part("day").value, "28", "a shorter month takes the day along");
            step("year", -1, 2);
            compare(part("year").value, "2099");
            mouseClick(page.applyButton);
            compare(posted("/api/v2/clock"), {
                "local": "2099-02-28T10:59"
            });
            tryCompare(sheet.stack, "depth", 1);
        }

        // The page stood open for a while: what is set is the clock as it is then, with what the
        // user changed, not the minute the page was opened in.
        function test_the_moment_to_set_goes_on_with_the_clock() {
            openAt({}, "general");
            tap("dateTime");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("minute").value, "09");
            const stepper = findChild(part("hour"), "stepper");
            mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            compare(part("hour").value, "11");
            try {
                Device.frozenNowMs = harness.frozenNow + 53 * 60000;
                page.clock.renew();
                compare(part("hour").value, "12", "an hour later than the clock, as the user set it");
                compare(part("minute").value, "02");
                mouseClick(page.applyButton);
                compare(posted("/api/v2/clock"), {
                    "local": "2026-06-24T12:02"
                });
            } finally {
                Device.frozenNowMs = harness.frozenNow;
            }
        }

        function test_time_zone_is_chosen_by_region_and_place() {
            openAt({}, "general");
            tap("dateTime");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("timeZone").value, "Berlin");
            tap("timeZone");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => hasPart("zone:America"));
            compare(part("zone:Europe").value, "Berlin", "the region of the zone names its place");
            compare(part("zone:Asia").title, "Asien");
            tap("zone:America");
            tryCompare(sheet.stack, "depth", 4);
            compare(part("zone:America.Argentina.Buenos_Aires").title, "Buenos Aires");
            verify(!part("zone:America.New_York").checked);
            tap("zone:America.New_York");
            compare(posted("/api/v2/settings"), {
                "time_zone": "America/New_York"
            });
            tryVerify(() => part("zone:America.New_York").checked, 3000, "the check mark moves");
            mouseClick(sheet.header.backButton);
            tryCompare(part("zone:America"), "value", "New York");
            mouseClick(sheet.header.backButton);
            tryCompare(part("timeZone"), "value", "New York");
        }

        function test_refused_clock_is_told_on_the_page() {
            openAt({
                "refuse": ["/api/v2/clock"]
            }, "general");
            tap("dateTime");
            tryCompare(sheet.stack, "depth", 2);
            ignoreWarning(/service: POST \/api\/v2\/clock failed/);
            mouseClick(page.applyButton);
            tryCompare(part("problem"), "text", "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            compare(sheet.stack.depth, 2);
        }
    }
}
