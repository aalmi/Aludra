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

        // An address that is a secret comes back only as a handle. The page says that one is
        // stored, and the entry is renamed without typing it again.
        function test_a_secret_address_is_never_shown_and_survives_a_new_name() {
            openFeeding();
            tap("setting:private/add");
            tryCompare(sheet.stack, "depth", 3);
            tryVerify(() => hasPart("setting:address"));
            compare(part("setting:address/field").field.placeholder, "Private Adresse");
            compare(part("setting:address/kept").text, "");
            attempt("https://cal.example.org/token-4711/basic.ics");
            tryCompare(sheet.stack, "depth", 2, 8000);
            const handle = harness.serviceState.plugin("feeding").settings.private[0].address;
            verify(handle.startsWith("kept:"), handle);
            tap("setting:private/item:0");
            tryCompare(sheet.stack, "depth", 3);
            const field = part("setting:address/field").field;
            compare(field.text, "", "the address is not shown");
            compare(field.placeholder, "Gespeichert");
            compare(part("setting:address/kept").text, "Ein Wert ist gespeichert. Zum Ändern einen neuen eintragen.");
            mouseClick(field, 20, field.height / 2);
            type("x");
            compare(page.draft.address, "x");
            pressKey("backspace");
            compare(page.draft.address, handle, "typed and cleared again it stays");
            const name = part("setting:name/field").field;
            mouseClick(name, 20, name.height / 2);
            tryVerify(() => name.active);
            name.clear();
            type("familie");
            scrollTo(page.saveButton);
            mouseClick(page.saveButton);
            tryCompare(sheet.stack, "depth", 2, 8000);
            const stored = harness.serviceState.plugin("feeding").settings.private;
            compare(stored.length, 1);
            compare(stored[0].address, handle);
            compare(stored[0].name.toLowerCase(), "familie");
        }

        // While the service fetches the address, another device turns the list round.
        function test_an_entry_moved_during_its_check_replaces_itself() {
            const feed = name => ({
                        "address": "https://blog.example.org/" + name,
                        "name": name,
                        "language": "de"
                    });
            openFeeding([feed("eins"), feed("zwei")]);
            tap("setting:feeds/item:0");
            tryCompare(sheet.stack, "depth", 3);
            attempt("https://blog.example.org/langsam");
            tryVerify(() => page.checking);
            harness.actions.post("/api/v2/plugins/feeding", {
                "settings": {
                    "feeds": [feed("zwei"), feed("eins")]
                }
            });
            tryCompare(sheet.stack, "depth", 2, 8000);
            const stored = harness.serviceState.plugin("feeding").settings.feeds;
            compare(stored.map(entry => entry.address), ["https://blog.example.org/zwei", "https://blog.example.org/langsam"]);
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
