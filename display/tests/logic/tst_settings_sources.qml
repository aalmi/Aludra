import QtQuick
import Frame
import ".."

// What the terms of the sources ask of the settings (docs/data-sources.md): the place names of the
// photos can be switched off and asked elsewhere, and the sources are named where their data
// are shown.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsSources"
        harness: harness

        readonly property string ownService: "https://orte.example.org/reverse"

        function placeNames(): var {
            return harness.serviceState.slideshow.place_names;
        }

        function openPlaceNames(scenario: var) {
            openAt(scenario, "slideshow");
            tap("placeNames");
            tryCompare(sheet.stack, "depth", 2);
            compare(page.title, "Ortsnamen");
        }

        // The page of the test plugin `every`, which has a search of its own and uses the place.
        function openEvery() {
            openAt({
                "only": ["clock", "weather", "every"],
                "plugins": {
                    "every": {}
                }
            }, "widgets");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:motto"));
            arranged();
        }

        function test_place_search_names_its_source_next_to_the_hits() {
            openEvery();
            tap("framePlace");
            tryVerify(() => sheet.keyboard.shown);
            verify(!part("credit").visible, "no hits, no source");
            type("ber");
            tryVerify(() => hasPart("hit:1"));
            compare(part("credit").text, "Ortsdaten: GeoNames (CC BY 4.0), über Open-Meteo.com");
            verify(part("credit").visible);
            verify(part("credit").y > part("hits").y, "it stands below the hits");
            page.searchField.field.clear();
            type("xyz");
            tryCompare(part("credit"), "text", "");
        }

        function test_search_of_a_plugin_is_not_the_place_search() {
            openEvery();
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            type("markt");
            tryVerify(() => hasPart("hit:1"));
            compare(part("credit").text, "");
        }

        // Busy with two other searches (given up here, still running there), the service is
        // asked once more after a pause. Busy again, that is told.
        function test_search_the_service_is_busy_for_is_asked_once_more() {
            openAt({
                "only": ["clock", "weather", "every"],
                "plugins": {
                    "every": {}
                },
                "busy_searches": 3
            }, "widgets");
            tap("plugin:every");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:motto"));
            arranged();
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            for (let i = 0; i < 3; i++)
                ignoreWarning(/service: GET .* failed \(status 503\)/);
            // Two letters: one search by itself, however slowly they are typed.
            type("ma");
            tryVerify(() => part("status").failed, Style.delaySearchBusy + 3000, "busy twice");
            compare(part("status").text, Texts.searchBusy, "told as busy, not as a fault");
            pressKey("action");
            tryVerify(() => hasPart("hit:1"), Style.delaySearchBusy + 3000, "busy once, then the hits");
            compare(findChild(sheet.stack.current, "hit:0").title, "Ma Energie");
        }

        function openAbout(scenario: var) {
            openAt(scenario, "general");
            tap("about");
            tryCompare(sheet.stack, "depth", 2);
            compare(page.title, "Lizenzen und Quellen");
        }

        function rowTitles(group: string): var {
            const found = [];
            const inside = part(group);
            for (let index = 0; findChild(inside, "row:" + index) !== null; index++)
                found.push(findChild(inside, "row:" + index).title);
            return found;
        }

        function test_about_lists_the_parts_and_the_sources_the_service_names() {
            openAbout({});
            tryCompare(page, "phase", "shown");
            compare(page.groups.length, 3);
            compare(part("group:0/heading").text, "Software");
            const parts = rowTitles("group:0");
            verify(parts.includes("Qt 6") && parts.includes("Mondkarte"), parts.join());
            const qt = part("group:0/row:" + parts.indexOf("Qt 6"));
            verify(qt.subtitle.includes("GNU Lesser General Public License, Version 3"));
            verify(!qt.tappable, "a row only says something");
            verify(part("group:0/note").text.includes("/usr/share/common-licenses"));
            compare(part("group:1/heading").text, "Daten des Geräts");
            compare(rowTitles("group:1"), ["OpenStreetMap", "GeoNames", "Unicode CLDR"]);
            verify(part("group:0/note").text.includes("/usr/local/share/doc/aludra"), "where the Unicode licence lies");
            verify(part("group:1/row:0").subtitle.includes("openstreetmap.org/copyright"), "the address is readable without a browser");
            compare(part("group:2/heading").text, "Daten der Widgets");
            const sources = rowTitles("group:2");
            verify(sources.includes("Open-Meteo.com") && sources.includes("tagesschau.de"), sources.join());
            compare(part("group:2/row:" + sources.indexOf("Open-Meteo.com")).subtitle, "Wetter: Vorhersage · CC BY 4.0 · open-meteo.com");
        }

        function test_about_names_only_the_sources_of_the_plugins_there_are() {
            openAbout({
                "only": ["clock", "weather"]
            });
            tryCompare(page, "phase", "shown");
            const sources = rowTitles("group:2");
            verify(sources.includes("Open-Meteo.com"));
            verify(!sources.includes("tagesschau.de"), sources.join());
        }

        function test_about_that_cannot_be_loaded_says_so() {
            openAt({}, "general");
            serviceDown(true);
            ignoreWarning(/service: GET \/api\/v2\/about failed/);
            tap("about");
            tryCompare(part("status"), "text", "Aludra ist gerade nicht erreichbar.", 15000);
            verify(part("status").failed);
            compare(page.groups.length, 0);
            serviceDown(false);
        }

        function test_place_names_are_looked_up_at_openstreetmap_unless_changed() {
            openAt({}, "slideshow");
            compare(part("placeNames").value, "Ein");
            tap("placeNames");
            tryCompare(sheet.stack, "depth", 2);
            verify(part("lookUp").on);
            compare(part("service").value, "OpenStreetMap");
            verify(part("serviceHint").text.includes("operations.osmfoundation.org/policies/nominatim"), "the rules of the service are named");
        }

        function test_source_of_the_place_names_is_named() {
            openPlaceNames({});
            compare(part("credit").text, "Ortsnamen: © OpenStreetMap-Mitwirkende, Open Database License (openstreetmap.org/copyright)");
            tap("lookUp");
            tryVerify(() => placeNames().enabled === false);
            verify(part("credit").visible, "known names stay, so does their source");
        }

        function test_place_names_can_be_switched_off() {
            openPlaceNames({});
            tap("lookUp");
            verify(!part("lookUp").on, "off at once");
            tryVerify(() => placeNames().enabled === false);
            compare(posted("/api/v2/settings").place_names, false);
            tryVerify(() => !part("service").present);
            compare(part("serviceHint").text, "");
            sheet.stack.pop();
            compare(part("placeNames").value, "Aus");
        }

        function test_another_service_is_typed_and_saved() {
            openPlaceNames({});
            tap("service");
            tryVerify(() => sheet.keyboard.shown);
            compare(page.title, "Dienst");
            compare(page.field.text, "", "the public service has no address to show");
            type(ownService);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => placeNames().service === ownService);
            compare(part("service").value, "orte.example.org");
            tap("service");
            tryVerify(() => sheet.keyboard.shown);
            compare(page.field.text, ownService, "the stored address is there to be changed");
            page.field.clear();
            pressKey("action");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => placeNames().service === "");
            compare(part("service").value, "OpenStreetMap", "an empty field is the public service again");
        }

        function test_refused_address_is_told_below_the_field() {
            openPlaceNames({});
            tap("service");
            tryVerify(() => sheet.keyboard.shown);
            type("orte");
            ignoreWarning(/service: POST \/api\/v2\/settings failed/);
            pressKey("action");
            tryVerify(() => part("problem").text.startsWith("Diese Angabe passt nicht."));
            compare(sheet.stack.depth, 3, "the page stays");
            compare(placeNames().service, "");
        }
    }
}
