import QtQuick
import Frame
import ".."

// The rows of the section Widgets: name, sentence, tag and pill of each plugin, its drawing, and
// the group it stands in by where it runs.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsWidgetList"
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

        function test_list_names_every_plugin_with_its_state() {
            openAt({
                "plugins": {
                    "sky": {
                        "enabled": false
                    },
                    "stocks": {
                        "status": "setup",
                        "message": "Für Aktienkurse den Zugangsschlüssel eintragen."
                    },
                    "waste": {
                        "status": "error",
                        "message": "plugin.json: version is not valid"
                    }
                }
            }, "widgets");
            const expected = {
                "clock": ["Uhr", "Aktiv"],
                "weather": ["Wetter", "Aktiv"],
                "stocks": ["Aktien", "Einrichten"],
                "news": ["Nachrichten", "Aktiv"],
                "waste": ["Müllabfuhr", "Gestört"],
                "sky": ["Sonne und Mond", "Hinzufügen"]
            };
            for (const id in expected) {
                const row = part("plugin:" + id);
                compare(row.title, expected[id][0]);
                compare(findChild(row, "pill").text, expected[id][1], id);
                compare(row.subtitle, plugin(id).summary, id + " says what it is");
            }
            compare(part("plugin:news").tag, "Inhalte auf Deutsch, Englisch, Spanisch, Italienisch, Französisch und Arabisch", "the languages of the content come first");
            compare(part("plugin:stocks").tag, plugin("stocks").coverage.note, "then the limit of the plugin");
            compare(part("plugin:clock").tag, "Weltweit");
        }

        function test_rows_carry_the_drawing_of_the_state() {
            openAt(withEvery, "widgets");
            tryCompare(part("plugin:weather"), "symbolColor", "#32ade6");
            verify(part("plugin:weather").symbol.startsWith("M7.5 18"));
            compare(part("plugin:every").symbol, Symbols.tileNeutral, "a plugin without a drawing gets the neutral one");
        }

        function test_plugins_for_other_countries_stand_in_their_own_group() {
            openAt(withEvery, "widgets");
            tryCompare(page.away, "value", ["abroad"]);
            compare(page.local.value, []);
            openAt(Object.assign({
                "state": {
                    "context": {
                        "country": "FR"
                    }
                }
            }, withEvery), "widgets");
            tryCompare(page.local, "value", ["abroad"]);
            compare(page.away.value, []);
            compare(findChild(page, "localHeading").text, "Für dein Land: Frankreich");
        }
    }
}
