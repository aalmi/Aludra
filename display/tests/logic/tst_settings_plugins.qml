import QtQuick
import Frame
import ".."

// The section Widgets, generated from the plugins of the state and their descriptions: the list,
// the arrangement, and the page of a plugin with a part for every type of setting.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsPlugins"
        harness: harness

        readonly property var withEvery: ({
                "only": ["clock", "weather", "every", "abroad"],
                "plugins": {
                    "every": {},
                    "abroad": {}
                }
            })

        function plugin(id: string): var {
            return harness.serviceState.plugin(id);
        }

        function openEvery(changes = {}) {
            openAt(Object.assign({}, withEvery, {
                "plugins": {
                    "every": changes,
                    "abroad": {}
                }
            }), "widgets");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:motto"));
            arranged();
        }

        function setting(key: string): var {
            return plugin("every").settings[key];
        }

        function test_bar_side_and_main_area() {
            openAt({}, "widgets");
            const control = placed("barSide");
            scrollTo(control);
            mouseClick(control, 20, control.height / 2);
            compare(control.value, "left", "the thumb follows at once");
            tryVerify(() => harness.serviceState.layout.bar_side === "left");
            compare(part("mainArea").value, "Fotos");
            tap("mainArea");
            tryCompare(sheet.stack, "depth", 2);
            verify(part("main:photos").checked);
            tap("main:sky");
            verify(part("main:sky").checked);
            tryCompare(stage, "mainId", "sky");
            tryCompare(stage, "detailId", "sky", 5000, "it opens behind the settings at once");
            mouseClick(sheet.header.backButton);
            compare(part("mainArea").value, "Sonne und Mond");
        }

        function test_order_is_changed_with_the_fields_of_a_row() {
            openAt({}, "widgets");
            tap("order");
            tryCompare(sheet.stack, "depth", 2);
            const ids = () => harness.serviceState.plugins.map(entry => entry.id);
            compare(ids(), ["clock", "weather", "stocks", "news", "waste", "sky"]);
            const down = findChild(placed("order:clock"), "stepper");
            verify(!down.lessEnabled, "the first cannot go further up");
            mouseClick(down, down.width - 10, down.height / 2);
            tryVerify(() => ids()[1] === "clock");
            compare(ids(), ["weather", "clock", "stocks", "news", "waste", "sky"]);
            const up = findChild(placed("order:sky"), "stepper");
            verify(!up.moreEnabled);
            mouseClick(up, 10, up.height / 2);
            tryVerify(() => ids()[4] === "sky");
        }

        function test_switch_of_a_plugin() {
            openEvery();
            compare(page.title, "Alles");
            compare(part("note").text, "Ein Widget mit jeder Art von Einstellung.");
            compare(part("mainButton").text, "Entfernen");
            tap("mainButton");
            compare(part("mainButton").text, "Hinzufügen", "the button follows at once");
            tryVerify(() => plugin("every").enabled === false);
            tryVerify(() => !hasPart("setting:motto"), 3000, "a plugin that is off shows no settings");
            tap("mainButton");
            tryVerify(() => hasPart("setting:motto"));
        }

        function test_state_setup_shows_its_sentence() {
            openEvery({
                "status": "setup",
                "message": "Bitte den Heimatort wählen."
            });
            compare(part("note").text, "Bitte den Heimatort wählen.");
            verify(part("note").failed);
        }

        function test_type_switch() {
            openEvery();
            tap("setting:compact/row");
            tryVerify(() => setting("compact") === true);
        }

        function test_type_number_stays_within_its_limits() {
            openEvery();
            const row = inSight("setting:rows/row");
            compare(row.value, "3");
            const stepper = findChild(row, "stepper");
            for (let i = 0; i < 4; i++)
                mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            compare(row.value, "5");
            tryVerify(() => setting("rows") === 5);
            for (let i = 0; i < 6; i++)
                mouseClick(stepper, 10, stepper.height / 2);
            compare(row.value, "1");
        }

        function test_type_choice_in_its_three_forms() {
            openEvery();
            compare(part("setting:unit").form, "segment");
            const segments = findChild(inSight("setting:unit"), "segments");
            mouseClick(segments, segments.width - 20, segments.height / 2);
            tryVerify(() => setting("unit") === "imperial");
            compare(part("setting:colour").form, "list");
            verify(part("setting:colour/option:Rot").checked);
            tap("setting:colour/option:Blau");
            verify(part("setting:colour/option:Blau").checked);
            tryVerify(() => setting("colour") === "Blau");
            compare(part("setting:month").form, "link");
            compare(part("setting:month/row").value, "Januar");
            tap("setting:month/row");
            tryCompare(sheet.stack, "depth", 3);
            compare(page.title, "Monat");
            tap("option:Oktober");
            verify(part("option:Oktober").checked);
            tryVerify(() => setting("month") === "Oktober");
        }

        function test_type_text_is_typed_and_saved() {
            openEvery();
            compare(part("setting:motto/row").value, "Nicht festgelegt");
            tap("setting:motto/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(InputFocus.field.actionLabel, "Sichern");
            type("Guten Tag");
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("motto") === "Guten Tag");
            compare(part("setting:motto/row").value, "Guten Tag");
            tap("setting:motto/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(page.field.text, "Guten Tag", "the stored text is there to be changed");
        }

        function test_refused_text_is_told_below_the_field() {
            openAt(Object.assign({
                "refuse": ["/api/v2/plugins/every"]
            }, withEvery), "widgets");
            tap("plugin:every");
            tryVerify(() => hasPart("setting:motto"));
            arranged();
            tap("setting:motto/row");
            tryVerify(() => sheet.keyboard.shown);
            type("x1");
            ignoreWarning(/service: POST \/api\/v2\/plugins\/every failed/);
            pressKey("action");
            tryCompare(part("problem"), "text", "Aludra ist gerade beschäftigt. Bitte gleich noch einmal versuchen.");
            compare(sheet.stack.depth, 3, "the page stays");
        }

        function test_type_secret_is_never_shown() {
            openEvery();
            compare(part("setting:token/row").value, "Fehlt");
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            verify(page.field.secret);
            compare(page.field.text, "");
            type("abc123");
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2);
            compare(posted("/api/v2/plugins/every").settings, {
                "token": "abc123"
            });
            tryCompare(part("setting:token/row"), "value", "Gespeichert");
            compare(setting("token"), true);
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(page.field.text, "", "a stored secret does not come back");
        }

        function test_type_place_is_searched_and_chosen() {
            openEvery();
            compare(part("setting:home/row").value, "Nicht festgelegt");
            tap("setting:home/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(part("status").text, "Stadt oder Ort eintippen und suchen.");
            type("ber");
            tryVerify(() => hasPart("hit:3"), 3000, "it searches by itself after a moment");
            compare(part("hit:1").title, "Bern");
            compare(part("hit:1").subtitle, "Bern, Schweiz");
            tap("hit:1");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("home")?.name === "Bern");
            compare(setting("home").lat, 46.948);
            compare(part("setting:home/row").value, "Bern");
        }

        function test_place_of_the_frame_is_offered_to_plugins_that_use_it() {
            openEvery();
            compare(part("framePlace").value, "Berlin");
            tap("framePlace");
            tryVerify(() => sheet.keyboard.shown);
            type("ber");
            tryVerify(() => hasPart("hit:1"));
            verify(part("hit:0").checked, "the place of today has the check mark");
            tap("hit:1");
            tryVerify(() => harness.serviceState.context.place.name === "Bern");
            openAt({}, "widgets");
            tap("plugin:clock");
            tryCompare(sheet.stack, "depth", 2);
            wait(300);
            verify(!hasPart("framePlace"), "the clock does not use the place");
        }

        function test_type_search_with_one_hit() {
            openEvery();
            compare(part("setting:street/row").value, "Nicht gewählt");
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(part("status").text, "Die ersten Buchstaben eintippen.");
            verify(!part("clear").present, "nothing chosen, nothing to take back");
            type("a");
            pressKey("action");
            compare(part("status").text, "Bitte mindestens zwei Buchstaben eintippen.");
            mouseClick(page.searchField.field, 10, 10);
            type("lm");
            tryVerify(() => hasPart("hit:1"));
            compare(part("hit:0").title, "Alm Energie");
            compare(part("hit:0").subtitle, "");
            tap("hit:0");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("street")?.value === "ALM");
            compare(part("setting:street/row").value, "Alm Energie");
        }

        function test_single_hit_can_be_taken_back() {
            openEvery({
                "settings": {
                    "street": {
                        "value": "ALM",
                        "label": "Alm Energie"
                    }
                }
            });
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(part("clear").title, "Auswahl aufheben");
            tap("clear");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("street") === null);
            compare(part("setting:street/row").value, "Nicht gewählt");
        }

        function test_search_tells_nothing_found_and_errors() {
            openEvery();
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            type("xyz");
            tryCompare(part("status"), "text", "Dazu wurde nichts gefunden.");
            verify(!part("status").failed);
            page.searchField.field.clear();
            ignoreWarning(/service: GET \/api\/v2\/plugins\/every\/search failed/);
            type("setup");
            tryCompare(part("status"), "text", "Bitte zuerst den Zugangsschlüssel eintragen.");
            verify(part("status").failed);
            page.searchField.field.clear();
            ignoreWarning(/service: GET .* failed/);
            type("offline");
            tryCompare(part("status"), "text", "Die Suche braucht eine Internetverbindung.");
        }

        function test_type_search_with_several_hits() {
            openEvery({
                "settings": {
                    "shares": [
                        {
                            "value": "NRDL",
                            "label": "Nordlicht Energie"
                        },
                        {
                            "value": "HAFN",
                            "label": "Hafenwerk Logistik"
                        }
                    ]
                }
            });
            compare(part("setting:shares").form, "entries");
            compare(part("setting:shares/entry:NRDL").title, "Nordlicht Energie");
            compare(part("setting:shares/entry:NRDL").subtitle, "NRDL", "show_value: the symbol below");
            const button = findChild(part("setting:shares/entry:NRDL"), "remove");
            scrollTo(button);
            mouseClick(button);
            tryVerify(() => setting("shares").length === 1);
            verify(!hasPart("entry:NRDL"));
            tap("setting:shares/add");
            tryVerify(() => sheet.keyboard.shown);
            type("alpen");
            tryVerify(() => hasPart("hit:1"));
            compare(part("hit:0").subtitle, "ALPE");
            tap("hit:0");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("shares").length === 2);
            compare(setting("shares").map(hit => hit.value), ["HAFN", "ALPE"]);
            compare(sheet.notice.text, "Alpen Energie hinzugefügt.");
            tap("setting:shares/add");
            tryVerify(() => sheet.keyboard.shown);
            type("berg");
            tryVerify(() => hasPart("hit:1"));
            tap("hit:1");
            tryVerify(() => setting("shares").length === 3);
            tryVerify(() => !part("setting:shares/add").enabled, 3000, "the list is full at three");
        }

        function test_every_shipped_plugin_gets_a_page_from_its_description() {
            openAt({}, "widgets");
            for (const id of ["clock", "weather", "stocks", "news", "waste", "sky"]) {
                tap("plugin:" + id);
                tryCompare(sheet.stack, "depth", 2);
                tryVerify(() => part("note").text !== "", 3000, id + " tells what it is");
                verify(id === "waste" ? part("notice").text.includes("eigene Verantwortung") : part("notice").text === "", id + ": notice");
                compare(page.title, plugin(id).name);
                for (const key of Object.keys(plugin(id).settings))
                    tryVerify(() => hasPart("setting:" + key), 3000, id + "." + key);
                mouseClick(sheet.header.backButton);
                tryCompare(sheet.stack, "depth", 1);
                arranged();
            }
        }
    }
}
