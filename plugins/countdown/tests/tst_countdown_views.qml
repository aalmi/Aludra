import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The display part of the countdown plugin, second half: what card and large view show and in
// which order, the card reporting itself on a round day, the narrow card, the pages of many
// entries, and the layout rules at every size.
Item {
    id: root

    CountdownExamples {
        id: examples
    }

    width: 1000
    height: 660

    Card {
        id: card

        width: 255
        height: 170
        content: examples.plain
    }

    Card {
        id: narrowCard

        x: 265
        width: 132
        height: 220
        content: examples.plain
    }

    Detail {
        id: detail

        x: 410
        width: 587
        height: 543
        content: examples.plain
        active: true
    }

    // The frame in a language written from right to left: everything mirrored.
    Item {
        y: 300
        width: 1000
        height: 360
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: mirroredCard

            width: 255
            height: 170
            content: examples.plain
        }

        Card {
            id: mirroredNarrowCard

            x: 265
            width: 132
            height: 220
            content: examples.plain
        }

        Detail {
            id: mirroredDetail

            x: 410
            width: 587
            height: 543
            content: examples.plain
            active: true
        }
    }

    PluginTestCase {
        name: "CountdownViews"

        function init() {
            failOnWarning(/.?/);
            card.content = examples.plain;
            narrowCard.content = examples.plain;
            detail.content = examples.plain;
        }

        function cleanup() {
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_in_arabic_everything_is_mirrored_and_keeps_the_rules() {
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            tryCompare(findChild(mirroredCard, "others"), "shownCount", 2);
            const labels = textBoxes(mirroredCard);
            const count = labels.find(label => label.item.text === "٢٤٧");
            // The word after the number, in whatever the Arabic file calls the days.
            const unit = labels[labels.indexOf(count) + 1];
            verify(count !== undefined && unit !== undefined, JSON.stringify(labels.map(label => label.item.text)));
            verify(unit.rect.x + unit.rect.width <= count.rect.x + 0.01, "the unit stands left of the number");
            for (const part of [mirroredCard, mirroredNarrowCard, mirroredDetail])
                compare(layoutFaults(part), []);
        }

        function test_card_shows_the_nearest_large_and_further_entries_below() {
            tryCompare(findChild(card, "others"), "shownCount", 2);
            compare(texts(card), ["Noch", "247", "Tage", "Sommerurlaub", "Mia", "979 Tage", "Einzug", "2653 Tage"]);
            verify(!card.urgent, "an ordinary day is nothing to report");
            card.height = 120;
            tryCompare(findChild(card, "others"), "shownCount", 0);
            compare(texts(card), ["Noch", "247", "Tage", "Sommerurlaub"]);
            card.height = 170;
        }

        function test_card_reports_itself_on_a_round_day_and_on_the_day_itself() {
            card.content = examples.round;
            verify(card.urgent);
            compare(texts(card).slice(0, 4), ["Heute", "1000", "Tage", "Mia"]);
            card.content = examples.leading(examples.entry("Sommerurlaub", "today", 0, "2026-11-05", {}));
            verify(card.urgent);
            compare(texts(card).slice(0, 2), ["Heute", "Sommerurlaub"]);
            card.content = examples.leading(examples.entry("Mia", "since", 999, "2024-02-10", {
                "soon": true,
                "next": examples.coming("Mia", "days", 1000, "2026-11-06", 1)
            }));
            verify(!card.urgent, "the day before is announced, not reported");
            compare(texts(card).slice(0, 4), ["Morgen", "1000", "Tage", "Mia"]);
            card.content = examples.plain;
            verify(!card.urgent);
        }

        function test_narrow_card_puts_the_unit_below_the_number_and_values_below_names() {
            verify(narrowCard.narrow && !card.narrow);
            tryVerify(() => texts(narrowCard).includes("Mia"));
            const boxes = textBoxes(narrowCard);
            const box = text => boxes.find(found => found.item.text === text).rect;
            verify(box("Tage").y >= box("247").y + box("247").height - 0.01, "the unit stands below the number");
            verify(box("979 Tage").y >= box("Mia").y + box("Mia").height - 0.01, "the value stands below the name");
            compare(textFaults(narrowCard), []);
            narrowCard.content = examples.leading(examples.entry("Erster Schultag von Jonas", "since", 1, "2026-11-04", {}));
            tryVerify(() => texts(narrowCard).includes("Gestern"));
            compare(textFaults(narrowCard), [], "a word in place of the number fits a narrow card");
        }

        function test_large_view_lists_every_entry_and_the_round_numbers_to_come() {
            tryVerify(() => texts(detail).includes("Einzug"));
            const shown = texts(detail);
            compare(shown.slice(0, 2), ["Wachstumskalender", "Donnerstag, 5. November 2026"]);
            compare(shown.slice(2, 5), ["Sommerurlaub", "Sa, 10. Juli 2027", "in 247 Tagen"]);
            compare(shown.slice(5, 8), ["Mia", "1. März 2024 · 2 Jahre, 8 Monate, 4 Tage · 139 Wochen", "979 Tage"]);
            const section = shown.indexOf("Als Nächstes rund");
            verify(section > shown.indexOf("Einzug"), "the round numbers stand below the entries");
            compare(shown.slice(section + 1), ["1000 Tage Mia", "Do, 26. November 2026 · in 21 Tagen", "3 Jahre Mia", "Mo, 1. März 2027 · in 116 Tagen", "3000 Tage Einzug", "Mo, 18. Oktober 2027 · in 347 Tagen"]);
        }

        function test_large_view_on_a_round_day_and_without_round_numbers() {
            detail.content = examples.round;
            tryVerify(() => texts(detail).includes("1000 Tage · 1. März 2024 · 2 Jahre, 8 Monate, 25 Tage · 142 Wochen"));
            compare(texts(detail).slice(2, 5), ["Mia", "1000 Tage · 1. März 2024 · 2 Jahre, 8 Monate, 25 Tage · 142 Wochen", "Heute"]);
            detail.content = examples.many;
            tryVerify(() => !texts(detail).includes("Als Nächstes rund"), 1000, "no heading without round numbers");
        }

        function test_weeks_are_left_out_where_the_line_has_no_room_for_them() {
            const before = detail.width;
            tryVerify(() => texts(detail).includes("1. März 2024 · 2 Jahre, 8 Monate, 4 Tage · 139 Wochen"));
            detail.width = 440;
            tryVerify(() => texts(detail).includes("1. März 2024 · 2 Jahre, 8 Monate, 4 Tage"), 1000, "left out, not cut off");
            compare(textFaults(detail), []);
            detail.width = before;
        }

        function test_many_entries_stand_on_pages() {
            detail.content = examples.many;
            const list = findChild(detail, "entries");
            tryVerify(() => list.shownCount > 2 && list.shownCount < 20);
            const perPage = list.shownCount;
            compare(detail.pages, Math.ceil(20 / perPage));
            compare(texts(detail)[1], "Donnerstag, 5. November 2026 · 1–" + perPage + " von 20");
            verify(!detail.turnPage(-1), "there is no page before the first");
            verify(detail.turnPage(1));
            tryVerify(() => texts(detail).includes("Anlass " + (perPage + 1)));
            verify(!texts(detail).includes("Anlass 1"));
            for (let page = 2; page < detail.pages; page += 1)
                verify(detail.turnPage(1));
            verify(!detail.turnPage(1), "there is no page after the last");
            tryVerify(() => texts(detail).includes("Anlass 20"));
            detail.content = examples.plain;
            compare(detail.first, 0, "other entries begin with the first page");
            compare(detail.pages, 1);
        }

        // The service hands the same data anew after every hourly fetch.
        function test_the_same_entries_anew_keep_the_page() {
            detail.content = examples.many;
            tryVerify(() => detail.pages > 1);
            verify(detail.turnPage(1));
            detail.content = JSON.parse(JSON.stringify(examples.many));
            compare(detail.page, 1, "still the second page");
            const later = JSON.parse(JSON.stringify(examples.many));
            later.today = "2026-11-06";
            detail.content = later;
            compare(detail.page, 0, "another day begins with the first page");
            detail.content = examples.plain;
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get_data(): var {
            const sizes = [
                {
                    "tag": "card in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 170
                },
                {
                    "tag": "card in the bar, portrait",
                    "part": card,
                    "width": 132,
                    "height": 220
                },
                {
                    "tag": "card, lowest",
                    "part": card,
                    "width": 255,
                    "height": 120
                },
                {
                    "tag": "card, narrow and low",
                    "part": card,
                    "width": 140,
                    "height": 170
                },
                {
                    "tag": "card alone in the bar, portrait",
                    "part": card,
                    "width": 495,
                    "height": 220
                },
                {
                    "tag": "card alone in the stack, landscape",
                    "part": card,
                    "width": 259,
                    "height": 511
                },
                {
                    "tag": "large view, landscape",
                    "part": detail,
                    "width": 587,
                    "height": 543
                },
                {
                    "tag": "large view, portrait",
                    "part": detail,
                    "width": 543,
                    "height": 641
                }
            ];
            const longName = examples.leading(examples.entry("Erster Schultag von Jonas im Ort", "since", 28759, "1948-02-29", examples.spanOf(78, 8, 24, 4108)));
            const contents = {
                "plain": examples.plain,
                "round": examples.round,
                "many": examples.many,
                "long": longName
            };
            const rows = [];
            for (const size of sizes) {
                for (const key in contents)
                    rows.push(Object.assign({}, size, {
                        "tag": size.tag + ", " + key,
                        "content": contents[key]
                    }));
            }
            return rows;
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            const before = Qt.size(size.part.width, size.part.height);
            size.part.width = size.width;
            size.part.height = size.height;
            size.part.content = size.content;
            compare(layoutFaults(size.part), []);
            size.part.width = before.width;
            size.part.height = before.height;
        }
    }
}
