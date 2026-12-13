import QtQuick
import ".."

// A search that makes suggestions (`browse`): the test plugin `suggesting` suggests three
// sources as soon as its search opens, each with a second line (`note`). A search without
// `browse` (`every`, Straße) still waits for the first letters. The page for phone and computer
// is checked the same way (remote/tests/search_browse.test.mjs).
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsBrowse"
        harness: harness

        function setting(key: string): var {
            return harness.serviceState.plugin("suggesting").settings[key];
        }

        function openPlugin(id: string) {
            openAt({
                "only": ["clock", "every", "suggesting"],
                "plugins": {
                    "every": {},
                    "suggesting": {
                        "settings": {
                            "sources": []
                        }
                    }
                }
            }, "widgets");
            tap("plugin:" + id);
            tryCompare(sheet.stack, "depth", 2);
            arranged();
        }

        function openSuggestions() {
            openPlugin("suggesting");
            tryVerify(() => hasPart("setting:sources"));
            tap("setting:sources/add");
            tryVerify(() => sheet.keyboard.shown);
        }

        function test_suggestions_come_without_a_letter_typed() {
            openSuggestions();
            compare(page.title, "Quellen");
            tryVerify(() => hasPart("hit:2"));
            compare(part("hit:0").title, "Nordblatt");
            compare(part("hit:1").title, "Küstenbote");
            compare(part("hit:2").title, "World Courier");
            compare(part("status").text, "", "no hint above them");
        }

        function test_note_is_the_second_line_of_a_hit() {
            openSuggestions();
            tryVerify(() => hasPart("hit:2"));
            compare(part("hit:0").subtitle, "Deutsch, für Deutschland");
            compare(part("hit:2").subtitle, "Englisch");
        }

        function test_typed_letters_narrow_and_an_empty_field_brings_them_back() {
            openSuggestions();
            tryVerify(() => hasPart("hit:2"));
            type("bote");
            tryVerify(() => !hasPart("hit:1"));
            compare(part("hit:0").title, "Küstenbote");
            page.searchField.field.clear();
            page.search(false);
            tryVerify(() => hasPart("hit:2"));
        }

        function test_chosen_suggestion_is_added_without_its_note() {
            openSuggestions();
            tryVerify(() => hasPart("hit:1"));
            tap("hit:1");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => setting("sources").length === 1);
            const stored = setting("sources")[0];
            compare(Object.keys(stored).sort().join(), "label,value");
            compare(stored.value + "|" + stored.label, "coast|Küstenbote");
            compare(sheet.notice.text, "Küstenbote hinzugefügt.");
            // Its label names the chosen entry. The value is an id and stays out of sight.
            compare(part("setting:sources/entry:coast").title, "Küstenbote");
            compare(part("setting:sources/entry:coast").subtitle, "");
        }

        function test_search_without_browse_waits_for_letters() {
            openPlugin("every");
            tryVerify(() => hasPart("setting:street"));
            tap("setting:street/row");
            tryVerify(() => sheet.keyboard.shown);
            wait(300);
            compare(part("status").text, "Die ersten Buchstaben eintippen.");
            verify(!hasPart("hit:0"));
        }
    }
}
