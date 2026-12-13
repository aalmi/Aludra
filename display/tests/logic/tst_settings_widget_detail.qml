import QtQuick
import Frame
import ".."

// The page of a plugin as an app store shows it: the head with the large tile, the name, the
// group and the main button, the block "Wo es läuft", and for a plugin that does not run here the
// resting surface instead of the button and no settings.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsWidgetDetail"
        harness: harness

        function plugin(id: string): var {
            return harness.serviceState.plugin(id);
        }

        function openPage(scenario: var, id: string) {
            openAt(scenario, "widgets");
            if (findChild(page, "away") !== null && !page.awayOpen && page.away.value.includes(id))
                tap("away/heading");
            tap("plugin:" + id);
            tryCompare(sheet.stack, "depth", 2);
            arranged();
        }

        function test_head_names_the_plugin_its_group_and_what_to_do() {
            openPage({}, "news");
            compare(part("headName").text, "Nachrichten");
            compare(part("headCategory").text, "Nachrichten und Geld");
            compare(part("headTile").color, plugin("news").icon.color);
            compare(part("headTile").width, Style.pluginHeadTileSize);
            compare(part("mainButton").text, "Entfernen");
            verify(!part("resting").visible);
            compare(part("note").text, "Schlagzeilen im Wechsel, mit Foto, wo die Quelle es erlaubt.");
        }

        function test_where_it_runs_says_what_the_service_says() {
            openPage({}, "news");
            compare(part("whereCountries").value, "Alle");
            compare(part("whereFrame").value, "Deutschland, passt");
            compare(part("whereFrame").valueColor, Style.colorTextSecondary);
            compare(part("whereContent").value, "Deutsch, Englisch, Spanisch, Italienisch, Französisch und Arabisch", "the word of the row is not said twice");
            compare(part("whereSources").title, "Quellen");
            verify(part("whereSources").value.startsWith("tagesschau.de, heise online, "));
            verify(part("whereSources").value.endsWith(" und Deutsche Welle"));
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            tap("plugin:waste");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("whereCountries").value, "Deutschland");
            compare(part("whereContent").value, plugin("waste").coverage.note);
        }

        function test_off_it_offers_to_add() {
            openPage({
                "plugins": {
                    "sky": {
                        "enabled": false
                    }
                }
            }, "sky");
            compare(part("mainButton").text, "Hinzufügen");
            compare(part("mainButton").fill, Style.colorAccent);
            verify(!hasPart("whereSources"), "no sources, no row");
            tap("mainButton");
            tryVerify(() => plugin("sky").enabled === true);
            compare(part("mainButton").text, "Entfernen");
        }

        function test_missing_setting_leads_to_the_settings_and_can_be_removed() {
            openPage({
                "plugins": {
                    "stocks": {
                        "status": "setup",
                        "message": "Für Aktienkurse den Zugangsschlüssel eintragen."
                    }
                }
            }, "stocks");
            compare(part("mainButton").text, "Jetzt einrichten");
            tryVerify(() => hasPart("setting:symbols"));
            arranged();
            compare(page.contentY, 0);
            tap("mainButton");
            verify(page.contentY > 0, "the settings come up");
            compare(part("removePlugin").title, "Entfernen");
            tap("removePlugin");
            tryVerify(() => plugin("stocks").enabled === false);
        }

        function test_elsewhere_and_off_it_rests_and_shows_no_settings() {
            openPage({
                "only": ["clock", "abroad", "faraway"],
                "plugins": {
                    "abroad": {
                        "enabled": false
                    },
                    "faraway": {
                        "enabled": false
                    }
                }
            }, "abroad");
            verify(!part("mainButton").visible);
            compare(part("resting").text, "In deinem Land nicht verfügbar (Deutschland)");
            compare(part("whereCountries").value, "Frankreich");
            compare(part("whereFrame").value, "Deutschland, nicht unterstützt");
            compare(part("whereFrame").valueColor, Style.colorDestructive);
            compare(part("headTile").opacity, Style.opacityMuted);
            mouseClick(part("resting"));
            wait(300);
            compare(plugin("abroad").enabled, false, "the surface does nothing");
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            tap("plugin:faraway");
            tryCompare(sheet.stack, "depth", 2);
            compare(part("resting").text, "Dein Ort liegt außerhalb des Gebiets");
            compare(part("whereFrame").value, "Deutschland, Ort außerhalb des Gebiets");
            compare(part("whereCountries").value, "Nur in einem bestimmten Gebiet");
        }

        function test_elsewhere_but_on_it_can_be_removed() {
            openPage({
                "only": ["clock", "abroad"],
                "plugins": {
                    "abroad": {
                        "enabled": true
                    }
                }
            }, "abroad");
            verify(!part("mainButton").visible, "as on the phone: it rests here");
            compare(part("resting").text, "In deinem Land nicht verfügbar (Deutschland)");
            compare(part("removePlugin").title, "Entfernen");
            tap("removePlugin");
            tryVerify(() => plugin("abroad").enabled === false);
            tryVerify(() => !part("removePlugin").present, 3000, "off, it cannot come back here");
        }

        function test_set_up_without_description_asks_again() {
            openPage({
                "plugins": {
                    "stocks": {
                        "status": "setup",
                        "message": "Für Aktienkurse den Zugangsschlüssel eintragen."
                    }
                }
            }, "stocks");
            tryVerify(() => hasPart("setting:symbols"));
            const descriptions = page.host.descriptions;
            descriptions.byId = Object.assign({}, descriptions.byId, {
                "stocks": {
                    "problem": "Keine Verbindung."
                }
            });
            tryVerify(() => !hasPart("setting:symbols"));
            compare(part("notDescribed").text, "Die Einstellungen dieses Widgets ließen sich nicht laden.");
            tap("mainButton");
            tryVerify(() => hasPart("setting:symbols"), 5000, "asked once more, the settings come");
            compare(part("notDescribed").text, "");
        }
    }
}
