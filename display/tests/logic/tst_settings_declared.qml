import QtQuick
import Frame
import ".."

// What the settings make of the declarations of a plugin beyond its settings: the switches for
// what the user allows it, the sentence at a secret it makes visible, where the data it brings
// along come from, and "Andere Länder" for a plugin whose area the frame lies outside of. The test
// plugins `declared` and `faraway` declare all of it.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsDeclared"
        harness: harness

        readonly property var cast: ["clock", "weather", "every", "declared", "faraway"]
        readonly property var permissions: ["photos", "current_photo", "attention", "slideshow"]

        function scenario(changes: var): var {
            return {
                "only": cast,
                "plugins": Object.assign({
                    "every": {},
                    "declared": {},
                    "faraway": {}
                }, changes)
            };
        }

        function openPlugin(id: string, changes: var) {
            openAt(scenario(changes), "widgets");
            tap("plugin:" + id);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => page.description !== null);
            arranged();
        }

        // Where a part of the page stands from its top.
        function topOf(name: string): real {
            const found = part(name);
            return found.mapToItem(page.contentItem, 0, 0).y;
        }

        function test_permissions_stand_in_a_group_of_their_own_in_a_fixed_order() {
            openPlugin("declared", {});
            compare(harness.serviceState.plugin("declared").uses, ["slideshow", "attention", "place", "current_photo", "photos"], "the plugin names them in another order");
            compare(part("allowHeading").text, "Dieses Widget darf");
            verify(part("allowHeading").visible);
            const tops = permissions.map(name => topOf("allow:" + name));
            compare(tops, tops.slice().sort((a, b) => a - b));
            verify(topOf("allowHeading") < tops[0] && topOf("mainButton") < topOf("allowHeading"));
            verify(tops[3] < topOf("setting:password"), "before the plugin's own settings");
            compare(permissions.map(name => part("allow:" + name).title), ["Fotoliste lesen", "Gezeigtes Foto kennen", "Sich melden", "Fotos für die Diashow vorschlagen"]);
            compare(part("allow:photos").subtitle, "Aufnahmezeit, Ort und Koordinaten aller Fotos, keine Bilder.");
            compare(part("allow:current_photo").subtitle, "Ort, Koordinaten und Farben des Fotos, das gerade zu sehen ist.");
            compare(part("allow:attention").subtitle, "Die Karte kommt nach vorn, wenn sie etwas Dringendes hat.");
            compare(part("allow:slideshow").subtitle, "Vorgeschlagene Fotos kommen häufiger, mit einer Zeile darüber.");
            compare(permissions.map(name => part("allow:" + name).on), [false, false, true, true], "as the service says: a plugin of the user is given the photos first");
        }

        function test_group_follows_the_place_of_the_frame() {
            openPlugin("declared", {});
            verify(part("framePlace").present);
            verify(topOf("framePlace") < topOf("allowHeading"));
        }

        function test_tap_changes_a_permission_at_once_and_tells_the_service() {
            openPlugin("declared", {});
            tap("allow:photos");
            compare(part("allow:photos").on, true, "shown at once");
            tap("allow:attention");
            compare(posted("/api/v2/plugins/declared"), {
                "allow": {
                    "photos": true,
                    "attention": false
                }
            });
            tryVerify(() => harness.serviceState.plugin("declared").allow.photos === true);
            compare(harness.serviceState.plugin("declared").allow.attention, false);
            compare(permissions.map(name => part("allow:" + name).on), [true, false, false, true]);
        }

        function test_refused_change_is_taken_back() {
            openAt(Object.assign({
                "refuse": ["/api/v2/plugins/declared"]
            }, scenario({})), "widgets");
            tap("plugin:declared");
            tryVerify(() => hasPart("allow:photos"));
            ignoreWarning(/service: POST \/api\/v2\/plugins\/declared failed/);
            tap("allow:slideshow");
            compare(part("allow:slideshow").on, false, "shown at once");
            tryCompare(part("allow:slideshow"), "on", true, 5000, "and back when the service refuses");
        }

        function test_no_group_while_the_plugin_is_off_or_names_no_permission() {
            openPlugin("declared", {
                "declared": {
                    "enabled": false
                }
            });
            verify(!hasPart("allowHeading"));
            verify(!hasPart("allow:photos"));
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            tap("plugin:every");
            tryVerify(() => hasPart("setting:motto"));
            verify(!hasPart("allowHeading"));
            verify(!hasPart("allow:attention"));
        }

        function test_secret_that_becomes_visible_says_so_at_its_row_and_at_its_field() {
            openPlugin("declared", {});
            const sentence = "Dieser Wert wird im Widget sichtbar: für alle, die das Gerät sehen.";
            compare(part("setting:password/reveals").text, sentence);
            verify(part("setting:password/reveals").visible);
            verify(!part("setting:token/reveals").visible, "a secret that stays one says nothing");
            tap("setting:password/row");
            tryCompare(sheet.stack, "depth", 3);
            compare(part("reveals").text, sentence);
            verify(part("reveals").visible);
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 2);
            arranged();
            tap("setting:token/row");
            tryCompare(sheet.stack, "depth", 3);
            verify(!part("reveals").visible);
        }

        // The page says "Zum Ändern einen neuen eintragen": an empty field leaves a stored secret
        // as it is instead of deleting it and saying "Gespeichert.".
        function test_an_empty_field_keeps_a_stored_secret() {
            openPlugin("every", {});
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            type("abc123");
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => harness.serviceState.plugin("every").settings.token === true);
            arranged();
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            compare(page.field.text, "");
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2);
            wait(500);
            compare(harness.serviceState.plugin("every").settings.token, true, "still stored");
            verify(!calls().some(call => call.body?.settings?.token === ""), "nothing was sent");
        }

        // "Entfernen" deletes a stored secret on purpose, after a question. Without
        // one it is not there.
        function test_a_stored_secret_can_be_removed() {
            openPlugin("every", {});
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            verify(!part("remove").present, "nothing stored, nothing to remove");
            type("abc123");
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2);
            tryCompare(part("setting:token/row"), "value", "Gespeichert");
            arranged();
            tap("setting:token/row");
            tryVerify(() => sheet.keyboard.shown);
            verify(part("remove").present);
            compare(part("remove").title, "Entfernen");
            compare(part("remove").titleColor, Style.colorDestructive);
            verify(topOf("remove") > page.saveButton.mapToItem(page.contentItem, 0, 0).y, "below the field and Sichern");
            const dialog = sheet.dialog;
            tap("remove");
            verify(dialog.open);
            compare(dialog.title, "Schlüssel entfernen?");
            compare(dialog.text, "Das Plugin kann danach keine Daten mehr abrufen, bis ein neuer eingetragen ist.");
            compare(dialog.confirmLabel, "Entfernen");
            verify(dialog.destructive);
            mouseClick(dialog.cancelButton);
            wait(300);
            compare(sheet.stack.depth, 3, "Abbrechen: the page stays");
            compare(harness.serviceState.plugin("every").settings.token, true, "... and the secret too");
            verify(!calls().some(call => call.body?.settings?.token === ""), "... nothing was sent");
            tap("remove");
            mouseClick(dialog.confirmButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => harness.serviceState.plugin("every").settings.token === false);
            verify(calls().some(call => call.body?.settings?.token === ""), "the service was asked to delete it");
            compare(part("setting:token/row").value, "Fehlt");
        }

        // Where an area ends (edges, the date line) the service decides
        // (service/tests/test_availability.py). The page only follows `availability`.
        function test_plugin_whose_area_the_frame_lies_outside_of_stands_with_other_countries() {
            openAt(scenario({}), "widgets");
            tryCompare(page.away, "value", ["faraway"]);
            compare(findChild(page, "plugin:faraway").title, "Weit weg");
            compare(findChild(page, "plugin:faraway").tag, "Nur in einem bestimmten Gebiet");
        }

        function test_inside_the_area_or_without_a_place_it_stands_with_the_worldwide_ones() {
            const wellington = {
                "name": "Wellington",
                "lat": -41.29,
                "lon": 174.78
            };
            for (const place of [wellington, null]) {
                openAt(Object.assign({
                    "state": {
                        "context": {
                            "place": place
                        }
                    }
                }, scenario({})), "widgets");
                tryCompare(page.away, "value", []);
                const groups = page.worldwide.value.filter(group => group.ids.includes("faraway"));
                compare(groups.length, 1, JSON.stringify(place));
            }
        }
    }
}
