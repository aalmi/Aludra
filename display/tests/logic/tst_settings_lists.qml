import QtQuick
import Frame
import ".."

// The setting types `date` and `list` on the generated page of a plugin: the page of a day, the
// rows of a list and the page of one entry. The mock service checks days and lists as the real
// service does (tests/mock_values.py), so a refusal here is one the frame would give.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsLists"
        harness: harness

        readonly property var oma: ({
                "name": "Oma",
                "day": "02-29",
                "weight": 2,
                "yearly": true,
                "kind": "birthday"
            })
        readonly property var fair: ({
                "name": "Kirmes",
                "day": "08-15",
                "weight": 1,
                "yearly": false,
                "kind": "other"
            })
        readonly property var grandpa: ({
                "name": "Opa",
                "day": "",
                "weight": 1,
                "yearly": false,
                "kind": "holiday"
            })
        readonly property var blank: ({
                "name": "",
                "day": "",
                "weight": 1,
                "yearly": false,
                "kind": "birthday"
            })

        function openEvery(settings = {}, more = {}) {
            openAt(Object.assign({
                "only": ["clock", "every"],
                "plugins": {
                    "every": {
                        "settings": settings
                    }
                }
            }, more), "widgets");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:events"));
            arranged();
        }

        function setting(key: string): var {
            return harness.serviceState.plugin("every").settings[key];
        }

        // Taps a field of the stepper in the row `path`, `times` times.
        function step(path: string, direction: int, times = 1) {
            const stepper = findChild(part(path), "stepper");
            scrollTo(stepper);
            for (let i = 0; i < times; i++)
                mouseClick(stepper, direction > 0 ? stepper.width - 10 : 10, stepper.height / 2);
        }

        function openEntry(row: string) {
            tap("setting:events/" + row);
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => hasPart("setting:name"));
            arranged();
        }

        function test_days_are_written_as_the_frame_writes_them() {
            compare(Texts.dateText("2027-12-24"), "24. Dezember 2027");
            compare(Texts.dateText("12-24"), "24. Dezember");
            compare(Texts.dateText("2028-02-09"), "9. Februar 2028");
            for (const none of ["", "24.12.2027", "2027-12", null, undefined, 5])
                compare(Texts.dateText(none), "", "no day: " + none);
            compare(Texts.dateParts("2027-12-24"), {
                "month": 12,
                "day": 24,
                "year": 2027
            });
            compare(Texts.dateParts("02-29"), {
                "month": 2,
                "day": 29
            });
            compare(Texts.dateValue({
                "year": 2027,
                "month": 3,
                "day": 9
            }), "2027-03-09");
            compare(Texts.dateValue({
                "month": 3,
                "day": 9
            }), "03-09");
        }

        function test_row_of_an_entry_follows_the_pattern() {
            openEvery();
            const spec = part("setting:events").spec;
            const title = (entry, item) => sheet.host.entryTitle(Object.assign({}, spec, {
                    "item": item ?? spec.item
                }), entry, 3);
            compare(title(oma), "Oma · 29. Februar · Jedes Jahr");
            compare(title(fair), "Kirmes · 15. August", "a switch that is off says nothing, and nothing is left of it");
            compare(title(blank), "Eintrag 3", "nothing to read: the place names the entry");
            compare(title(oma, "{kind}: {name} ({weight})"), "Geburtstag: Oma (2)");
            compare(title(oma, "{name}"), "Oma");
            compare(title(Object.assign({}, oma, {
                "weight": 1234
            }), "{weight} g"), "1.234 g", "a number as the frame writes numbers");
            compare(title(Object.assign({}, oma, {
                "weight": -5
            }), "{name}: {weight}"), "Oma: −5");
            compare(title(Object.assign({}, oma, {
                "name": ""
            }), "{name} - {day}"), "29. Februar");
            compare(title(oma, "Tag {nothing}"), "Tag {nothing}", "an unknown name stays as written");
        }

        function test_date_starts_at_today_and_is_saved() {
            openEvery();
            compare(part("setting:start").form, "link");
            compare(part("setting:start/row").value, "Nicht festgelegt");
            tap("setting:start/row");
            tryCompare(sheet.stack, "depth", 3);
            compare(page.title, "Beginn");
            compare([part("day").value, part("month").value, part("year").value], ["24", "Juni", "2026"]);
            verify(!part("clear").present, "nothing stored, nothing to take back");
            verify(!sheet.keyboard.shown, "a day needs no keyboard");
            step("day", 1, 7);
            compare(part("day").value, "1", "June has 30 days");
            step("month", -1, 5);
            step("year", 1, 1);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "nothing is sent before Sichern");
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            compare(posted("/api/v2/plugins/every").settings, {
                "start": "2027-01-01"
            });
            tryCompare(part("setting:start/row"), "value", "1. Januar 2027");
        }

        function test_stored_date_is_shown_and_can_be_removed() {
            openEvery({
                "start": "2027-12-24"
            });
            compare(part("setting:start/row").value, "24. Dezember 2027");
            tap("setting:start/row");
            tryCompare(sheet.stack, "depth", 3);
            compare([part("day").value, part("month").value, part("year").value], ["24", "Dezember", "2027"]);
            step("year", 1, 172);
            compare(part("year").value, "2199");
            step("year", 1, 1);
            compare(part("year").value, "1900", "the years run around at the limits of the service");
            compare(part("clear").title, "Datum entfernen");
            tap("clear");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("start") === "");
            compare(part("setting:start/row").value, "Nicht festgelegt");
        }

        function test_date_without_year_has_29_days_in_february() {
            openEvery({
                "birthday": "03-31"
            });
            compare(part("setting:birthday/row").value, "31. März");
            tap("setting:birthday/row");
            tryCompare(sheet.stack, "depth", 3);
            verify(!hasPart("year"), "a day of any year has no year");
            step("month", -1, 1);
            compare([part("day").value, part("month").value], ["29", "Februar"]);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("birthday") === "02-29");
            compare(part("setting:birthday/row").value, "29. Februar");
        }

        function test_refused_date_is_told_on_the_page() {
            openEvery({}, {
                "refuse": ["/api/v2/plugins/every"]
            });
            tap("setting:start/row");
            tryCompare(sheet.stack, "depth", 3);
            ignoreWarning(/service: POST \/api\/v2\/plugins\/every failed/);
            mouseClick(page.saveButton);
            tryCompare(part("problem"), "text", "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            compare(sheet.stack.depth, 3, "the page stays");
            verify(page.saveButton.enabled, "and can be sent again");
        }

        function test_empty_list_offers_to_add() {
            openEvery();
            const events = part("setting:events");
            compare(events.form, "records");
            compare(part("setting:events/heading").text, "Anlässe");
            compare(part("setting:events/add").title, "Hinzufügen");
            verify(part("setting:events/add").enabled);
            verify(!hasPart("item:0"));
        }

        function test_entry_without_anything_to_read_is_named_by_its_place() {
            openEvery({
                "events": [oma, blank]
            });
            compare(part("setting:events/item:0").title, "Oma · 29. Februar · Jedes Jahr");
            compare(part("setting:events/item:1").title, "Eintrag 2");
        }

        function test_entry_is_added_field_by_field() {
            openEvery();
            openEntry("add");
            compare(page.title, "Neuer Eintrag");
            compare(page.saveButton.text, "Hinzufügen");
            tryVerify(() => sheet.keyboard.shown, 3000, "a new entry begins with typing");
            compare(part("setting:name/field").field.placeholder, "Name");
            verify(!part("position").present && !part("remove").present, "what is not there yet has no place");
            type("Oma");
            pressKey("hide");
            tryVerify(() => !sheet.keyboard.shown);
            compare(part("setting:day").form, "day");
            compare([part("setting:day/dayRows/day").value, part("setting:day/dayRows/month").value], ["24", "Juni"]);
            verify(!hasPart("year"));
            step("setting:day/dayRows/month", 1, 2);
            step("setting:weight/row", 1, 6);
            compare(part("setting:weight/row").value, "5", "a number stays within its limits");
            tap("setting:yearly/row");
            compare(part("setting:kind").form, "list");
            tap("setting:kind/option:holiday");
            verify(part("setting:kind/option:holiday").checked);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            compare(harness.lastCalls, [], "the page works on a draft");
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            compare(posted("/api/v2/plugins/every").settings.events, [
                {
                    "name": "Oma",
                    "day": "08-24",
                    "weight": 5,
                    "yearly": true,
                    "kind": "holiday"
                }
            ]);
            compare(sheet.notice.text, "Oma · 24. August · Jedes Jahr hinzugefügt.");
            tryCompare(part("setting:events/item:0"), "title", "Oma · 24. August · Jedes Jahr");
            verify(part("setting:events/item:0").chevron);
        }

        function test_entry_is_changed_and_moved() {
            openEvery({
                "events": [oma, fair, grandpa]
            });
            compare(part("setting:events/item:1").title, "Kirmes · 15. August");
            compare(part("setting:events/item:2").title, "Opa");
            verify(!part("setting:events/add").enabled, "the list is full at three");
            compare(part("setting:events/add").opacity, Style.opacityDisabled);
            openEntry("item:1");
            compare(page.title, "Kirmes · 15. August");
            compare(page.saveButton.text, "Sichern");
            verify(!sheet.keyboard.shown, "an entry that exists is only shown at first");
            compare(part("setting:name/field").field.text, "Kirmes");
            compare(part("position").value, "2 von 3");
            const field = part("setting:name/field").field;
            mouseClick(field, field.width - 5, field.height / 2);
            tryVerify(() => sheet.keyboard.shown);
            type("x");
            pressKey("hide");
            step("position", -1, 1);
            compare(part("position").value, "1 von 3");
            verify(!findChild(part("position"), "stepper").lessEnabled, "the first cannot go further up");
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("events")[0].name === "Kirmesx");
            compare(setting("events").map(entry => entry.name), ["Kirmesx", "Oma", "Opa"]);
            compare(part("setting:events/item:0").title, "Kirmesx · 15. August");
        }

        function test_entry_is_removed() {
            openEvery({
                "events": [oma, fair]
            });
            openEntry("item:0");
            compare(part("remove").title, "Eintrag entfernen");
            tap("remove");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("events").length === 1);
            compare(setting("events")[0].name, "Kirmes");
            compare(part("setting:events/item:0").title, "Kirmes · 15. August");
            verify(!hasPart("item:1"));
        }

        function test_single_entry_has_no_place_to_change() {
            openEvery({
                "events": [oma]
            });
            openEntry("item:0");
            verify(!part("position").present);
            verify(part("remove").present);
        }

        function test_entry_the_service_refuses_stays_with_the_reason() {
            openEvery({
                "events": [oma]
            });
            openEntry("add");
            tryVerify(() => sheet.keyboard.shown);
            type("a<b");
            pressKey("hide");
            ignoreWarning(/service: POST \/api\/v2\/plugins\/every failed/);
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(part("problem"), "text", "Diese Angabe passt nicht.");
            verify(part("problem").failed);
            compare(sheet.stack.depth, 3, "the page stays");
            compare(part("setting:name/field").field.text, "a<b", "with what was typed");
            compare(setting("events").length, 1);
        }

        function test_entry_gone_from_elsewhere_leads_back() {
            openEvery({
                "events": [oma, fair]
            });
            openEntry("item:1");
            harness.actions.post("/api/v2/plugins/every", {
                "settings": {
                    "events": [oma]
                }
            });
            tryCompare(sheet.stack, "depth", 2, 5000, "the entry is gone, so is its page");
            compare(page.title, "Alles");
            verify(!hasPart("item:1"));
        }

        function test_entry_moved_from_elsewhere_is_followed() {
            openEvery({
                "events": [oma, fair]
            });
            openEntry("item:1");
            harness.actions.post("/api/v2/plugins/every", {
                "settings": {
                    "events": [fair, oma, grandpa]
                }
            });
            tryCompare(part("position"), "value", "1 von 3");
            compare(sheet.stack.depth, 3);
            tap("setting:yearly/row");
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("events")[0].yearly === true);
            compare(setting("events").map(entry => entry.name), ["Kirmes", "Oma", "Opa"]);
        }
    }
}
