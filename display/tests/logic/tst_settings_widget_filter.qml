import QtQuick
import Frame
import ".."

// The widget page in the manner of an app store: the groups by where a plugin runs, the pills,
// the group "Andere Länder" that opens on a tap or for a search, the search and the chips, and
// what the keyboard leaves in sight.
Harness {
    id: harness

    SettingsTestCase {
        name: "SettingsWidgetFilter"
        harness: harness

        readonly property var cast: ["clock", "weather", "news", "waste", "sky", "abroad", "faraway"]
        readonly property var store: ({
                "only": cast,
                "plugins": {
                    "sky": {
                        "enabled": false
                    },
                    "abroad": {
                        "enabled": false
                    },
                    "faraway": {
                        "enabled": false
                    }
                }
            })

        function shown(id: string): bool {
            return page.filter.hits[id] === true && findChild(page, "plugin:" + id).implicitHeight > 0;
        }

        function away(): var {
            return part("away");
        }

        function search(text: string) {
            tap("widgetSearch");
            tryVerify(() => sheet.keyboard.shown);
            type(text);
        }

        function test_groups_follow_where_a_plugin_runs() {
            openAt(store, "widgets");
            compare(page.local.value, ["waste"]);
            compare(part("plugin:waste").tag, "Nur Gemeinden mit dem Abfall-Navi von regio iT", "its own limit first");
            compare(part("localHeading").text, "Für dein Land: Deutschland", "a country without an article");
            compare(page.worldwide.value.map(group => group.category), ["time_weather", "news_money"]);
            compare(page.away.value, ["abroad", "faraway"]);
            verify(!away().open, "the group of other countries starts closed");
            compare(findChild(away(), "title").text, "Andere Länder");
            compare(findChild(away(), "count").text, "2");
            verify(!findChild(away(), "group").visible);
            verify(part("mainArea").visible, "the arrangement stands below");
        }

        function test_a_plugin_for_this_country_names_it_in_its_tag() {
            openAt({
                "only": ["clock", "fuel"]
            }, "widgets");
            compare(part("plugin:fuel").tag, "Nur Deutschland");
            compare(part("plugin:clock").tag, "Weltweit");
        }

        function test_tags_name_languages_and_limit_before_an_area() {
            const area = {
                "scope": "area",
                "countries": [],
                "languages": [],
                "fits": true
            };
            openAt({
                "only": ["clock", "weather"],
                "plugins": {
                    "clock": {
                        "coverage": Object.assign({}, area, {
                            "languages": [
                                {
                                    "code": "de",
                                    "name": "Deutsch"
                                }
                            ]
                        })
                    },
                    "weather": {
                        "coverage": area
                    }
                }
            }, "widgets");
            compare(part("plugin:clock").tag, "Inhalte auf Deutsch", "the languages before the area");
            compare(part("plugin:weather").tag, "Nur in einem bestimmten Gebiet");
        }

        function test_rows_for_other_countries_are_dimmed_but_open_their_page() {
            openAt(store, "widgets");
            tap("away/heading");
            verify(away().open);
            const row = placed("plugin:abroad");
            compare(row.symbolOpacity, Style.opacityMuted);
            compare(row.titleColor, Style.colorTextSecondary);
            compare(row.tag, "Nur Frankreich");
            compare(part("plugin:faraway").tag, "Nur in einem bestimmten Gebiet");
            const pill = findChild(row, "pill");
            compare(pill.text, "Nicht hier");
            verify(!pill.enabled, "the pill does nothing of its own");
            mouseClick(pill);
            tryCompare(sheet.stack, "depth", 2, 3000, "a tap there is a tap on the row");
            compare(page.pluginId, "abroad");
            mouseClick(sheet.header.backButton);
            tryCompare(sheet.stack, "depth", 1);
            verify(away().open, "the group stays open while the page lives");
        }

        function test_pill_add_switches_on_without_opening() {
            openAt(store, "widgets");
            const pill = findChild(placed("plugin:sky"), "pill");
            compare(pill.text, "Hinzufügen");
            compare(pill.Accessible.name, "Sonne und Mond hinzufügen");
            scrollTo(pill);
            mouseClick(pill);
            compare(pill.text, "Aktiv", "the pill follows at once");
            wait(200);
            compare(sheet.stack.depth, 1, "the page stays");
            compare(posted("/api/v2/plugins/sky").enabled, true);
            mouseClick(pill);
            tryCompare(sheet.stack, "depth", 2, 3000, "\"Aktiv\" opens the page");
            compare(page.pluginId, "sky");
        }

        function test_search_shows_the_hits_and_hides_the_arrangement() {
            openAt(store, "widgets");
            search("vorhersage");
            tryVerify(() => shown("weather"));
            verify(!shown("clock") && !shown("news") && !shown("waste"));
            verify(!part("mainArea").visible, "no arrangement while searching");
            verify(!away().visible, "no hits there, no group");
            page.searchField.field.clear();
            tryVerify(() => shown("clock"));
            verify(part("mainArea").visible);
        }

        function test_search_finds_by_group_tag_and_without_accents() {
            openAt(store, "widgets");
            search("zuhause");
            tryVerify(() => shown("waste"));
            verify(!shown("weather"));
            page.searchField.field.clear();
            type("arabisch");
            tryVerify(() => shown("news"), 3000, "the tag names the languages");
            page.searchField.field.clear();
            type("mull");
            tryVerify(() => shown("waste"), 3000, "Müll without its dots");
            compare(Texts.searchable("MÜLL Café"), "mull cafe");
            compare(Texts.searchable("أَخْبَار"), "اخبار", "Arabic without its vowel signs and hamza");
            compare(Texts.searchable("\u0627\u0610\u061a\u0640\u0628"), "\u0627\u0628", "nor its Quranic marks and stretching");
        }

        function test_hits_in_other_countries_open_the_group_with_every_new_search() {
            openAt(store, "widgets");
            search("anders");
            tryVerify(() => away().open);
            compare(findChild(away(), "title").text, "1 in anderen Ländern");
            compare(findChild(away(), "count").text, "");
            verify(shown("abroad") && !shown("faraway"), "only the hits");
            tap("away/heading");
            verify(!away().open, "closed by hand");
            type("w");
            wait(50);
            verify(!away().open, "the same search keeps it closed");
            page.searchField.field.clear();
            tryVerify(() => !away().open, 3000, "at rest as the user left it, at first closed");
            tap("away/heading");
            verify(away().open);
            tap("widgetSearch");
            type("anders");
            tryVerify(() => away().open, 3000, "a new search opens it again");
            tap("away/heading");
            verify(!away().open);
            page.searchField.field.clear();
            tryVerify(() => away().open, 3000, "opened by hand at rest, it is open again without text");
        }

        function test_chips_filter_and_keep_other_countries_only_where_they_fit() {
            openAt(store, "widgets");
            compare(findChild(part("chips"), "choice:all").textColor, Style.colorOnPillSelected);
            tap("chips/choice:off");
            tryVerify(() => !shown("clock"));
            verify(shown("sky"));
            verify(away().visible, "under \"Aus\" the other countries stay");
            verify(!part("mainArea").visible);
            tap("chips/choice:active");
            tryVerify(() => shown("clock"));
            verify(!shown("sky"));
            verify(!away().visible, "under \"Aktiv\" they do not");
            tap("chips/choice:setup");
            tryVerify(() => part("nothingFound").present);
            compare(part("nothingFound").title, "Nichts gefunden");
            tap("resetFilter");
            compare(page.filter.chip, "all");
            tryVerify(() => shown("clock") && shown("sky"));
            verify(!part("nothingFound").present);
        }

        function test_a_plugin_on_where_it_does_not_run_keeps_its_pill() {
            openAt({
                "only": cast,
                "plugins": {
                    "abroad": {
                        "enabled": true
                    },
                    "faraway": {
                        "enabled": false
                    }
                }
            }, "widgets");
            tap("away/heading");
            compare(findChild(placed("plugin:abroad"), "pill").text, "Aktiv");
            tap("away/heading");
            tap("chips/choice:active");
            tryVerify(() => shown("abroad"), 3000, "an active one is found under \"Aktiv\"");
            verify(away().open, "open for its hits although closed at rest");
            compare(findChild(away(), "title").text, "1 in anderen Ländern");
            tap("away/heading");
            verify(!away().open);
            tap("chips/choice:all");
            verify(!away().open);
            tap("chips/choice:active");
            verify(away().open, "every chip opens it again");
        }

        function test_screen_readers_hear_names_states_and_numbers() {
            openAt(store, "widgets");
            compare(page.searchField.field.Accessible.name, "Widgets durchsuchen");
            const chips = part("chips");
            compare(chips.Accessible.name, "Widgets filtern");
            verify(findChild(chips, "choice:all").Accessible.checked);
            verify(!findChild(chips, "choice:off").Accessible.checked);
            compare(findChild(part("plugin:clock"), "pill").Accessible.name, "Uhr: Aktiv");
            compare(findChild(away(), "heading").Accessible.name, "Andere Länder, 2");
            compare(part("hitCount").Accessible.name, "");
            tap("chips/choice:off");
            tryVerify(() => findChild(chips, "choice:off").Accessible.checked);
            compare(part("hitCount").Accessible.name, page.filter.hitCount + " Treffer");
        }

        function test_the_blue_key_puts_the_keyboard_away() {
            openAt(store, "widgets");
            search("uhr");
            compare(page.searchField.field.actionLabel, "Fertig", "there is nothing to send");
            const key = sheet.keyboard.keys.find(entry => entry.kind === "action");
            mouseClick(sheet.keyboard, key.x + key.width / 2, key.y + key.height / 2);
            tryVerify(() => !sheet.keyboard.shown);
            verify(shown("clock"), "the hits stay");
        }

        function test_the_keyboard_leaves_the_list_in_sight() {
            openAt(store, "widgets");
            search("e");
            const bottom = page.mapToItem(null, 0, page.height).y;
            const top = sheet.keyboard.mapToItem(null, 0, 0).y;
            verify(bottom <= top + 1, "the page ends above the keyboard");
            const row = placed("plugin:weather");
            scrollTo(row);
            const seen = row.mapToItem(null, 0, 0).y;
            verify(seen >= page.mapToItem(null, 0, 0).y && seen + row.height <= top + 1, "a hit can be brought into sight");
        }

        // Filtering runs in the thread of the surface, so a key may cost it at most 4 ms
        // (REGELN 6). Measured here with 100 plugins, a pass per query and chip.
        function test_filtering_a_hundred_plugins_takes_less_than_four_ms() {
            openAt(store, "widgets");
            const many = [];
            for (let i = 0; i < 100; i++) {
                const base = harness.serviceState.plugins[i % cast.length];
                many.push(Object.assign({}, base, {
                    "id": base.id + i,
                    "name": base.name + " " + i
                }));
            }
            // The page's own filter, taken off the state for the measurement.
            const filter = page.filter;
            filter.plugins = many;
            const queries = ["w", "we", "wet", "wett", "wetter", "", "m", "mu", "mül", "müll", "z", "zu", "zuh", ""];
            const started = Date.now();
            for (const query of queries) {
                filter.query = query;
                verify(filter.hitCount >= 0);
            }
            const each = (Date.now() - started) / queries.length;
            console.info("widget filter: " + each.toFixed(2) + " ms per key with 100 plugins");
            verify(each < 4, each + " ms per key");
        }
    }
}
