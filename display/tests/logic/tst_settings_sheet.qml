import QtQuick
import Frame
import ".."

// The sheet of the settings: opening and closing, the sections, the way into pages and back, and
// that the picture behind it rests while it is open.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsSheet"
        harness: harness

        function test_opens_from_the_dock_and_closes_with_done() {
            start({});
            stage.settingsOpen = false;
            if (stage.sheet !== null)
                stage.sheet.lastSection = "photos";
            stage.controls.show();
            tryVerify(() => stage.dock.opacity === 1);
            wait(400);
            mouseClick(stage.dock.settingsButton);
            tryVerify(() => stage.sheet !== null && stage.covered);
            compare(sheet.section, "photos");
            compare(sheet.header.label.text, "Fotos");
            verify(!stage.photos.visible, "the photo behind the sheet rests");
            mouseClick(sheet.header.doneButton);
            tryVerify(() => !sheet.visible);
            verify(!stage.covered);
            verify(stage.photos.visible);
        }

        function test_every_section_shows_its_page() {
            openAt({}, "");
            const titles = {
                "photos": "Fotos",
                "slideshow": "Diashow",
                "display": "Anzeige & Helligkeit",
                "widgets": "Widgets",
                "wifi": "WLAN",
                "general": "Allgemein"
            };
            for (const name in titles) {
                mouseClick(findChild(sheet.sections, "section:" + name));
                tryCompare(sheet, "section", name);
                compare(sheet.header.label.text, titles[name]);
                compare(sheet.stack.depth, 1);
                verify(findChild(sheet.sections, "section:" + name).selected);
                verify(!sheet.header.backButton.visible, "a section has no way back in the wide layout");
            }
        }

        function test_the_last_section_is_shown_again() {
            openAt({}, "general");
            stage.settingsOpen = false;
            tryVerify(() => !sheet.visible);
            stage.openSettings();
            tryVerify(() => stage.covered);
            compare(sheet.section, "general");
        }

        function test_sections_show_the_number_of_photos_and_the_network() {
            openAt({}, "photos");
            compare(findChild(sheet.sections, "section:photos").value, "8");
            compare(findChild(sheet.sections, "section:wifi").value, "Lakeview");
            const wifi = state => ({
                        "state": {
                            "device": {
                                "wifi": state
                            }
                        }
                    });
            openAt(wifi({
                "connected": false
            }), "photos");
            compare(findChild(sheet.sections, "section:wifi").value, "Nicht verbunden");
            openAt(wifi({
                "connected": false,
                "ssid": null
            }), "photos");
            compare(findChild(sheet.sections, "section:wifi").value, "Nicht eingerichtet");
            openAt(wifi({
                "present": false,
                "connected": false,
                "ssid": null
            }), "photos");
            compare(findChild(sheet.sections, "section:wifi").value, "Nicht vorhanden");
        }

        function test_into_a_page_and_back_keeps_the_scroll_position() {
            openAt({}, "widgets");
            const widgets = page;
            placed("mainArea");
            // At the end of the page, where "Große Fläche" is in sight.
            const kept = widgets.contentHeight - widgets.height;
            verify(kept > 0);
            widgets.contentY = kept;
            tap("mainArea");
            tryCompare(sheet.stack, "depth", 2);
            compare(sheet.header.label.text, "Große Fläche");
            verify(sheet.header.backButton.visible);
            compare(sheet.header.backButton.text, "Widgets");
            compare(page.contentY, 0, "a page that is entered begins at the top");
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            compare(page, widgets);
            compare(page.contentY, kept);
        }

        function test_long_name_of_the_page_before_becomes_back() {
            openAt({}, "display");
            sheet.stack.push("MainAreaPage", {
                "title": "Ein sehr langer Titel für diese eine Seite hier"
            });
            compare(sheet.header.backButton.text, "Zurück");
        }

        function test_the_picture_behind_rests_and_draws_nothing() {
            openAt({
                "only": ["clock", "news"]
            }, "photos");
            Device.frozenNowMs = NaN;
            // About 5 s after the scenario began the window draws once for some 200 ms (seen with
            // the clock alone as well, the cause is still open). Counted after that.
            wait(5500);
            // Work that was under way when the sheet came ends by itself and is waited out. What
            // keeps drawing never comes to rest and fails here or below.
            rested();
            harness.frames = 0;
            wait(2500);
            Device.frozenNowMs = harness.frozenNow;
            compare(harness.frames, 0, "neither the clock nor the news bar nor the slideshow draw");
            verify(!stage.bar.visible);
            verify(!stage.slideshow.visible);
        }

        function test_touches_keep_the_screen_on_while_the_night_rest_is_set() {
            openAt({}, "slideshow");
            sheet.keptAwakeAt = -Infinity;
            tap("shuffle");
            compare(posted("/api/v2/device"), {
                "action": "wake"
            });
            tap("shuffle");
            tap("caption");
            wait(600);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.filter(call => call.path === "/api/v2/device").length, 1, "told at most every half minute");
            openAt({
                "state": {
                    "device": {
                        "night_rest": {
                            "enabled": false
                        }
                    }
                }
            }, "slideshow");
            sheet.keptAwakeAt = -Infinity;
            tap("shuffle");
            posted("/api/v2/settings");
            compare(harness.lastCalls.filter(call => call.path === "/api/v2/device").length, 0, "without a night rest nothing is told");
        }

        // The clock is set back an hour while the settings are open at night: the screen is still
        // kept on (measured as "time since the last request", that was negative for an hour). The
        // time of day of the frame is Device.now() (tests/static/qml_rules.py, rule 3).
        function test_screen_is_kept_on_when_the_clock_is_set_back() {
            openAt({}, "slideshow");
            sheet.keepAwakeEvery = 300;
            sheet.keptAwakeAt = -Infinity;
            try {
                tap("shuffle");
                posted("/api/v2/device");
                Device.frozenNowMs = harness.frozenNow - 3600000;
                wait(400);
                tap("caption");
                let asked = 0;
                for (let attempt = 0; attempt < 40 && asked < 2; attempt++) {
                    harness.fetchCalls();
                    tryVerify(() => harness.lastCalls !== null);
                    asked = harness.lastCalls.filter(call => call.path === "/api/v2/device").length;
                    if (asked < 2)
                        wait(100);
                }
                compare(asked, 2, "asked again after the pause");
                // The two switches are stored before the next test begins.
                posted("/api/v2/settings", body => body.caption !== undefined);
            } finally {
                Device.frozenNowMs = harness.frozenNow;
                sheet.keepAwakeEvery = Style.nightWakeRepeat;
            }
        }

        function test_closing_gives_the_picture_back_at_once() {
            openAt({}, "photos");
            stage.settingsOpen = false;
            verify(!stage.covered, "a sheet that is moving out hides nothing");
            verify(sheet.visible, "it is still moving");
            tryVerify(() => !sheet.visible);
        }

        function test_scrolling_asks_the_service_nothing_and_builds_nothing() {
            openAt({}, "widgets");
            wait(400);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            const rows = page.contentItem.children.length;
            const first = part("plugin:weather");
            drag(harness.px(600), harness.px(400), 0, -harness.px(200), 200);
            wait(600);
            drag(harness.px(600), harness.px(300), 0, harness.px(200), 200);
            wait(600);
            compare(page.contentItem.children.length, rows);
            compare(part("plugin:weather"), first, "the rows are the same objects");
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls.length, 0);
        }

        function test_notice_tells_a_failed_change() {
            openAt({
                "refuse": ["/api/v2/settings"]
            }, "slideshow");
            ignoreWarning(/service: POST \/api\/v2\/settings failed/);
            tap("shuffle");
            verify(part("shuffle").on, "the switch follows the finger at once");
            tryCompare(sheet.notice, "text", "Die Änderung wurde nicht gespeichert. Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            verify(!part("shuffle").on, "and goes back when the service refuses");
        }

        // Qt's XMLHttpRequest hands out no body for some statuses (409, 410): the code of the
        // error would be lost. Every status the service uses must bring it, and the sentence
        // comes from the code, not from the German note beside it.
        function test_sentence_of_the_service_arrives_with_every_status_it_uses_data(): var {
            return [400, 403, 404, 411, 413, 415, 422, 500, 502, 503, 507].map(status => ({
                        "tag": String(status),
                        "status": status
                    }));
        }

        function test_sentence_of_the_service_arrives_with_every_status_it_uses(data: var) {
            openAt({}, "photos");
            let told = null;
            ignoreWarning(/service: GET \/mock\/error.* failed/);
            sheet.host.client.get("/mock/error?status=" + data.status, (problem, answer) => told = problem);
            tryVerify(() => told !== null);
            compare(told, "Dieses Widget gibt es nicht.");
        }

        function test_service_gone_is_told_in_a_sentence() {
            openAt({}, "slideshow");
            serviceDown(true);
            ignoreWarning(/service: POST \/api\/v2\/settings failed/);
            tap("caption");
            tryCompare(sheet.notice, "text", "Die Änderung wurde nicht gespeichert. Aludra ist gerade nicht erreichbar.", 15000);
            serviceDown(false);
        }
    }
}
