import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The news: mapping of `data`, the shared position of card and large view, turning pages,
// Arabic items, and the buttons of the large view.
Item {
    id: root

    readonly property string files: "http://127.0.0.1:18042/api/v2/plugins/news/files/"
    // When the sources delivered the items, Unix seconds. The clock stands ten minutes later.
    readonly property int fetchedS: 1782287976
    readonly property real nowMs: (fetchedS + 600) * 1000
    readonly property var headlines: [
        {
            "title": "Stadtbibliothek öffnet künftig auch am Sonntag",
            "topline": "Kultur",
            "text": "Nach einem Probejahr bleibt der Lesesaal geöffnet.",
            "source": "Beispielnachrichten",
            "fetched": root.fetchedS,
            "site": "nachrichten.example",
            "credit": "Beispielbild",
            "breaking": false,
            "language": "de",
            "image": "file:photo-03.png",
            "image_large": "file:photo-04.png",
            "image_aspect": 1.7778,
            "image_large_aspect": 1.3333,
            "image_url": "https://example.org/elsewhere.jpg",
            "image_large_url": "https://example.org/elsewhere-large.jpg"
        },
        {
            "title": "المكتبة العامة تفتح أبوابها أيام الأحد أيضًا",
            "topline": "ثقافة",
            "text": "بعد عام تجريبي تبقى قاعة القراءة مفتوحة.",
            "source": "أخبار تجريبية",
            "fetched": root.fetchedS,
            "site": "akhbar.example",
            "credit": null,
            "breaking": true,
            "language": "ar",
            "image": null,
            "image_large": null,
            "image_url": "https://example.org/elsewhere.jpg"
        },
        {
            "title": "Stadtlauf meldet Rekord",
            "topline": null,
            "text": null,
            "source": "Beispielnachrichten",
            "fetched": root.fetchedS,
            "image": "file:photo-01.png",
            "image_large": null,
            "image_aspect": 1.5
        }
    ]
    readonly property var example: ({
            "categories": {
                "headlines": root.headlines,
                "tech": [root.headlines[2]],
                "world": [root.headlines[1]]
            },
            "fetched": {
                "beispiel-headlines": root.fetchedS,
                "beispiel-tech": root.fetchedS,
                "akhbar-world": root.fetchedS
            }
        })
    property var requested: null

    width: 900
    height: 500

    Frame.Session {
        id: shared
    }

    NewsWords {
        id: words
    }

    NewsModel {
        id: model

        content: root.example
        files: root.files
        session: shared
    }

    Card {
        id: card

        width: 255
        height: 170
        content: root.example
        files: root.files
        session: shared
    }

    Detail {
        id: detail

        x: 270
        width: 600
        height: 500
        content: root.example
        files: root.files
        session: shared
        onSettingsChangeRequested: changes => root.requested = changes
    }

    PluginTestCase {
        name: "News"

        function label(part: Item, text: string): var {
            let found = null;
            const visit = item => {
                if (item.text === text)
                    found = item;
                for (const child of item.children)
                    visit(child);
            };
            visit(part);
            return found;
        }

        // Sets the clock of the device and lets every model read it.
        function standClock(ms: real) {
            Frame.Device.frozenNowMs = ms;
            for (const news of [model, card.news, detail.news])
                news.renew();
        }

        function init() {
            standClock(root.nowMs);
            shared.set("position", 0);
            card.active = false;
            detail.active = false;
            detail.controls = false;
            root.requested = null;
        }

        function test_mapping() {
            compare(model.count, 3);
            compare(model.items[0].image, root.files + "photo-03.png");
            compare(model.items[0].imageLarge, root.files + "photo-04.png");
            compare(model.items[1].image, "", "the addresses the pictures come from are never used");
            compare(model.items[2].imageLarge, root.files + "photo-01.png", "without a large picture the small one serves");
            compare(model.items[0].aspect, 1.7778, "the shape of the small picture");
            compare(model.items[0].aspectLarge, 1.3333, "the shape of the large one");
            compare(model.items[2].aspectLarge, 1.5, "without a large picture the small one serves");
            compare(model.items[0].kicker, "Kultur");
            compare(model.items[0].credit, "Beispielbild");
            compare(model.items[1].breaking, true);
            compare(model.items[2].breaking, false);
            compare(model.category, "headlines");
        }

        function test_settings_choose_the_list() {
            model.settings = {
                "category": "tech"
            };
            compare(model.count, 1);
            model.settings = {
                "category": "world"
            };
            compare(model.items.map(item => item.title), [root.headlines[1].title]);
            model.settings = {
                "category": "sports"
            };
            compare(model.count, 0, "a category without items");
            model.settings = {
                "category": "nonsense"
            };
            compare(model.category, "headlines");
            model.settings = {};
        }

        function test_only_the_categories_of_the_chosen_sources_are_offered() {
            model.content = Object.assign({}, root.example, {
                "offered": ["world", "tech"]
            });
            compare(model.categories.join(" "), "world tech", "in the order of the buttons");
            compare(model.category, "world", "the first offered one stands in for the headlines");
            model.settings = {
                "category": "headlines"
            };
            compare(model.category, "world", "a category of no chosen source is not shown");
            model.settings = {};
            model.content = root.example;
            compare(model.categories.length, 7, "data without the list offers every category");
        }

        function test_without_items_no_card_and_a_sentence_in_the_large_view() {
            card.settings = detail.settings = {
                "category": "sports"
            };
            verify(card.empty && label(detail, words.noItems).visible);
            card.settings = detail.settings = {};
            verify(!card.empty && !label(detail, words.noItems).visible);
        }

        // heise and the BBC ask for a link next to their news. The tablet prints the address
        // (docs/data-sources.md). Nothing of the line may be cut off.
        function test_footer_of_the_large_view_names_the_source_with_its_address() {
            const footer = findChild(detail, "footer");
            compare(footer.text, "Meldung 1 von 3, Schlagzeilen, Beispielnachrichten (nachrichten.example), Foto: Beispielbild");
            // The widths of the large view in landscape and portrait.
            for (const width of [587, 543]) {
                detail.width = width;
                for (const controls of [false, true]) {
                    detail.controls = controls;
                    settle();
                    verify(!footer.truncated, "nothing is cut off at width " + width);
                    verify(footer.lineCount <= 2);
                    verify(footer.height <= footer.parent.height, "the lines stay within the footer");
                }
            }
            compare(textFaults(detail), []);
            detail.controls = false;
            detail.width = 600;
        }

        function cleanupTestCase() {
            Frame.Device.frozenNowMs = NaN;
        }

        // The data part drops old items only when it runs, which it does not without a network.
        function test_items_run_out_two_hours_after_their_source_delivered_them() {
            const runsOut = (root.fetchedS + 7200) * 1000;
            standClock(runsOut - 1000);
            compare(model.count, 3);
            verify(!card.empty);
            standClock(runsOut);
            compare(model.count, 0);
            verify(card.empty, "without an item there is no card");
            compare(detail.pages, 0);
            const later = JSON.parse(JSON.stringify(root.example));
            later.categories.headlines[2].fetched = root.fetchedS + 3600;
            model.content = later;
            compare(model.items.map(item => item.title), [root.headlines[2].title], "each item by its own time");
            model.content = root.example;
        }

        function test_an_item_without_its_time_is_not_shown() {
            const untimed = JSON.parse(JSON.stringify(root.example));
            delete untimed.categories.headlines[0].fetched;
            untimed.categories.headlines[1].fetched = "1782287976";
            model.content = untimed;
            compare(model.items.map(item => item.title), [root.headlines[2].title]);
            model.content = root.example;
        }

        function test_a_clock_set_back_keeps_the_items() {
            standClock((root.fetchedS - 86400) * 1000);
            compare(model.count, 3);
        }

        // Out of view no clock of the card runs. The model sets a timer for the moment itself.
        function test_the_items_go_when_they_run_out_while_nothing_new_comes() {
            const runsOut = (root.fetchedS + 7200) * 1000;
            standClock(runsOut - 200);
            verify(card.news.expiry.running);
            verify(card.news.expiry.interval <= 1200, "set for the moment the items run out");
            Frame.Device.frozenNowMs = runsOut;
            tryVerify(() => card.empty, 3000);
            verify(!card.news.expiry.running, "nothing left to run out");
        }

        function test_lines() {
            compare(words.sourceLine(model.items[0]), "Beispielnachrichten, Foto: Beispielbild");
            compare(words.sourceLine(model.items[2]), "Beispielnachrichten");
            compare(words.footerLine(model.items[0], 0, 3, "headlines"), "Meldung 1 von 3, Schlagzeilen, Beispielnachrichten (nachrichten.example), Foto: Beispielbild");
            compare(words.footerLine(model.items[2], 2, 3, "headlines"), "Meldung 3 von 3, Schlagzeilen, Beispielnachrichten", "an item without the address of its source");
            compare(words.category("business"), "Wirtschaft");
        }

        function test_card_and_large_view_show_the_same_item() {
            verify(card.turnPage(1));
            compare(shared.values.position, 1);
            verify(label(detail, root.headlines[1].title) !== null);
            verify(detail.turnPage(-1));
            verify(label(card, root.headlines[0].title) !== null);
            verify(card.turnPage(-1), "before the first item comes the last");
            compare(shared.values.position, 2);
        }

        function test_the_item_beside_shows_while_the_card_is_moved() {
            tryVerify(() => label(card, root.headlines[1].title) !== null, 5000, "the page beside is made ahead");
            const shown = label(card, root.headlines[0].title);
            const beside = label(card, root.headlines[1].title);
            const pitch = card.width + Frame.Style.photoSwipeGap;
            const at = shown.mapToItem(card, 0, 0).x;
            verify(shown.visible && !beside.visible, "at rest only the item that is showing");
            card.pageOffset = 0.25;
            verify(shown.visible && beside.visible);
            fuzzyCompare(shown.mapToItem(card, 0, 0).x, at - 0.25 * pitch, 0.01);
            fuzzyCompare(beside.mapToItem(card, 0, 0).x - shown.mapToItem(card, 0, 0).x, pitch, 0.01, "a gap apart");
            card.pageOffset = 0;
            verify(!beside.visible);
            tryVerify(() => label(card, root.headlines[2].title) !== null, 5000, "the last item is made ahead too");
            const last = label(card, root.headlines[2].title);
            card.pageOffset = -0.25;
            verify(shown.visible && last.visible && !beside.visible, "before the first item stands the last");
            fuzzyCompare(shown.mapToItem(card, 0, 0).x - last.mapToItem(card, 0, 0).x, pitch, 0.01);
            card.pageOffset = 0;
            tryVerify(() => label(detail, root.headlines[2].title) !== null, 5000);
            detail.pageOffset = -0.25;
            verify(label(detail, root.headlines[2].title).visible, "in the large view as well");
            detail.pageOffset = 0;
            compare(card.page, 0);
            verify(card.turnPage(1));
            compare(card.page, 1);
        }

        function test_every_visit_of_the_card_shows_the_next_item() {
            card.active = true;
            compare(model.position, 0, "the first visit shows the first item");
            card.active = false;
            card.active = true;
            compare(model.position, 1);
        }

        function test_arabic_item_runs_from_right_to_left_in_its_own_typeface() {
            shared.set("position", 1);
            // Every item is a page of its own, made a moment after it is wanted.
            tryVerify(() => label(detail, root.headlines[1].title) !== null);
            const headline = label(detail, root.headlines[1].title);
            verify(headline.arabic);
            tryCompare(headline.font, "family", Frame.Style.fontFamilyArabic);
            tryCompare(headline, "effectiveHorizontalAlignment", Text.AlignRight); // set by the layout
            compare(headline.textStyle.lineHeight, 1.45);
            tryVerify(() => label(card, root.headlines[1].title) !== null); // made a moment later, too
            compare(label(card, root.headlines[1].title).textStyle.size, 16);
            shared.set("position", 0);
            tryVerify(() => label(detail, root.headlines[0].title) !== null);
            tryCompare(label(detail, root.headlines[0].title), "effectiveHorizontalAlignment", Text.AlignLeft);
        }

        function test_buttons_of_the_large_view_only_with_controls() {
            const next = label(detail, "Nächste Meldung");
            const tech = label(detail, "Tech");
            verify(!next.visible && !tech.visible);
            detail.controls = true;
            tryVerify(() => next.visible && tech.visible);
            wait(250);
            mouseClick(next);
            compare(model.position, 1);
            mouseClick(tech);
            compare(root.requested, {
                "category": "tech"
            });
            root.requested = null;
            mouseClick(label(detail, "Schlagzeilen"));
            compare(root.requested, null, "the chosen category asks for nothing");
        }

        function test_one_item_has_nothing_to_turn() {
            const single = {
                "categories": {
                    "headlines": [root.headlines[0]]
                }
            };
            card.content = single;
            compare(card.pages, 1);
            verify(!card.turnPage(1));
            card.content = root.example;
        }

        function test_missing_or_wrong_data_fails_nothing() {
            failOnWarning(/.?/);
            for (const content of [null,
                {},
                {
                    "items": 7
                },
                {
                    "items": [null,
                        {}
                    ]
                }
            ]) {
                card.content = content;
                detail.content = content;
            }
            card.content = root.example;
            detail.content = root.example;
        }
    }
}
