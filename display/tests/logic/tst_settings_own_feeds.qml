import QtQuick
import ".."

// A list whose entries are checked before they are stored (`check`, the own feeds of the news):
// the test plugin `feeding`. The mock service refuses an address with the function of the
// service and answers for the plugin as it would (tests/mock_entry_check.py). Landscape, where
// the keyboard takes most of the height: the field for the address stays above it.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsOwnFeeds"
        harness: harness

        function openFeeding(feeds = []) {
            openAt({
                "only": ["clock", "feeding"],
                "plugins": {
                    "feeding": {
                        "settings": {
                            "feeds": feeds
                        }
                    }
                }
            }, "widgets");
            tap("plugin:feeding");
            tryCompare(sheet.stack, "depth", 2);
            tryVerify(() => hasPart("setting:feeds"));
            arranged();
        }

        function addEntry() {
            tap("setting:feeds/add");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => hasPart("setting:address"));
            tryVerify(() => sheet.keyboard.shown, 3000, "a new entry begins with typing");
        }

        // Types an address into the field, replacing what stands there, and saves.
        function attempt(address: string) {
            const field = part("setting:address/field").field;
            if (!field.active)
                mouseClick(field, 20, field.height / 2);
            field.clear();
            type(address);
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
        }

        function test_the_address_field_stays_above_the_keyboard_in_landscape() {
            openFeeding();
            verify(sheet.width > sheet.height, "landscape");
            addEntry();
            const row = part("setting:address/field");
            compare(row.field.placeholder, "Adresse des Feeds");
            compare(row.field.maximumLength, 500, "an address may be longer than a text");
            type("blog.example.org/feed");
            const top = row.mapToItem(sheet, 0, 0).y;
            const keyboardTop = sheet.keyboard.mapToItem(sheet, 0, 0).y;
            verify(top >= 0 && top + row.height <= keyboardTop, "the field is not covered by the keyboard");
            compare(row.field.text, "blog.example.org/feed");
        }

        function test_the_keyboard_brings_the_signs_of_an_address_beside_the_space_key() {
            openFeeding();
            addEntry();
            const bottom = () => sheet.keyboard.keys.filter(key => key.row === 4).map(key => key.text || key.kind);
            compare(bottom(), ["layer", ".", "/", ":", "space", "-", "@", "hide", "action"]);
            pressKey("shift");
            compare(bottom(), ["layer", ".", "/", ":", "space", "-", "@", "hide", "action"], "capitals as well");
            const name = part("setting:name/field").field;
            mouseClick(name, 20, name.height / 2);
            tryVerify(() => name.active);
            compare(bottom(), ["layer", "space", "hide", "action"], "a name has no address signs");
        }

        function test_refused_addresses_say_why_and_nothing_is_stored() {
            openFeeding();
            addEntry();
            attempt("http://blog.example.org/feed");
            tryCompare(part("problem"), "text", "Die Adresse muss mit https:// beginnen.");
            attempt("https://192.168.178.1/feed");
            tryCompare(part("problem"), "text", "Diese Adresse darf Aludra nicht abrufen.");
            attempt("blog.example.org/kein-feed");
            tryCompare(part("problem"), "text", "Unter dieser Adresse liegt kein Feed (RSS oder Atom).");
            verify(part("problem").failed);
            compare(sheet.stack.depth, 3, "the page stays with what was typed");
            compare(harness.serviceState.plugin("feeding").settings.feeds, []);
        }

        function test_a_good_address_is_checked_then_stored_with_the_name_of_the_feed() {
            openFeeding();
            addEntry();
            attempt("blog.example.org/langsam");
            tryCompare(part("checking"), "text", "Die Adresse wird geprüft …");
            verify(!page.saveButton.enabled, "once is enough");
            tryCompare(sheet.stack, "depth", 2, 8000);
            compare(posted("/api/v2/plugins/feeding").settings.feeds, [
                {
                    "address": "https://blog.example.org/langsam",
                    "name": "Mein Feed",
                    "language": "de"
                }
            ]);
            compare(sheet.notice.text, "Mein Feed hinzugefügt.");
            tryCompare(part("setting:feeds/item:0"), "title", "Mein Feed");
        }

        function test_the_same_address_is_not_stored_twice() {
            const feed = {
                "address": "https://blog.example.org/feed",
                "name": "Blog",
                "language": "de"
            };
            openFeeding([feed]);
            addEntry();
            attempt("blog.example.org/feed");
            tryCompare(part("problem"), "text", "Diese Adresse steht schon in der Liste.", 8000);
            compare(sheet.stack.depth, 3, "the page stays with what was typed");
            compare(harness.serviceState.plugin("feeding").settings.feeds, [feed]);
        }

        function test_a_new_entry_starts_with_the_language_of_the_frame() {
            for (const language of ["de", "it"]) {
                openAt({
                    "only": ["clock", "feeding"],
                    "state": {
                        "context": {
                            "language": language
                        }
                    }
                }, "widgets");
                tap("plugin:feeding");
                tryCompare(sheet.stack, "depth", 2);
                tryVerify(() => hasPart("setting:feeds"));
                addEntry();
                compare(page.draft.language, language);
                verify(part("setting:language/option:" + language).checked, language);
            }
        }

        function test_an_entry_saved_unchanged_is_not_fetched_again() {
            const feed = {
                "address": "https://blog.example.org/feed",
                "name": "Blog",
                "language": "en"
            };
            openFeeding([feed]);
            tap("setting:feeds/item:0");
            tryCompare(sheet.stack, "depth", 3);
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2);
            harness.fetchCalls();
            tryVerify(() => harness.lastCalls !== null);
            verify(!harness.lastCalls.some(call => call.path.endsWith("/check")), "no check");
        }
    }
}
