import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The waste collection: mapping of `data`, the names of the days, and rows that do not fit.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin.
    readonly property double moment: 1782288576000
    readonly property int midnight: 1782252000
    readonly property var example: ({
            "street": {
                "value": "1001",
                "label": "Beispielweg"
            },
            "collections": ["2026-06-23", "2026-06-24", "2026-06-25", "2026-06-26", "2026-06-30", "2026-07-02", "2026-07-10", "2026-07-14", "2026-07-16"].map(date => ({
                        "date": date,
                        "kinds": [
                            {
                                "name": "Bioabfall",
                                "color": "#A2845E"
                            },
                            {
                                "name": null
                            }
                        ]
                    })),
            "fetched": 1782280000
        })
    readonly property var chosen: ({
            "provider": "beispiel",
            "town": {
                "value": "1",
                "label": "Musterstadt"
            },
            "street": {
                "value": "1001",
                "label": "Beispielweg"
            }
        })

    width: 800
    height: 500

    WasteWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    WasteWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    // The frame in a language written from right to left: everything mirrored.
    Item {
        y: 430
        width: 800
        height: 500
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: mirroredCard

            width: 255
            height: 170
            content: root.example
            settings: root.chosen
            active: true
        }

        Detail {
            id: mirroredDetail

            x: 270
            width: 530
            height: 500
            content: root.example
            settings: root.chosen
            active: true
        }
    }

    WasteLook {
        id: look
    }

    WasteModel {
        id: model

        content: root.example
        settings: root.chosen
        fallbackColor: look.colorKindFallback
        unnamedKind: words.unnamedKind
        now: root.moment
    }

    Card {
        id: card

        width: 255
        height: 170
        content: root.example
        settings: root.chosen
        active: true
    }

    Detail {
        id: detail

        x: 270
        width: 530
        height: 500
        content: root.example
        settings: root.chosen
        active: true
    }

    Card {
        id: narrowCard

        y: 200
        width: 145
        height: 220
        content: root.example
        settings: root.chosen
        active: true
    }

    PluginTestCase {
        name: "Waste"

        function init() {
            failOnWarning(/.?/);
            Frame.Device.frozenNowMs = root.moment;
            card.active = false;
            card.active = true;
            detail.active = false;
            detail.active = true;
            narrowCard.active = false;
            narrowCard.active = true;
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.address("Weg", "Stadt")], ["Müllabfuhr", "Weg, Stadt"]);
            Frame.Texts.language = "es";
            compare([sampleWords.title, sampleWords.address("Weg", "Stadt")], ["Recogida de basura", "Weg (Stadt)"]);
            compare(sampleWords.noDates, "Keine Termine bekannt.", "a text the language lacks stays German");
            Frame.Texts.language = "it";
            compare(sampleWords.title, "Müllabfuhr", "a language without a file is shown in English, else German");
        }

        function test_in_arabic_the_rows_are_mirrored_and_keep_their_rules() {
            Frame.Texts.language = "ar";
            if (!Frame.Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            for (const part of [mirroredCard, mirroredDetail]) {
                part.active = false;
                part.active = true;
            }
            wait(0);
            for (const part of [mirroredCard, mirroredDetail]) {
                const labels = textBoxes(part);
                const kind = labels.find(label => label.item.text === "Bioabfall");
                const day = labels.find(label => label.item.text === Frame.Texts.today);
                verify(kind !== undefined && day !== undefined);
                verify(kind.rect.x + kind.rect.width <= day.rect.x + 0.01, "the kinds stand left of the day");
                compare(layoutFaults(part), []);
            }
        }

        function test_mapping() {
            compare(model.pickups.length, 8, "the day that has passed is left out");
            compare(model.pickups[0].time, root.midnight * 1000);
            compare(model.pickups[1].time, (root.midnight + 86400) * 1000);
            compare(model.pickups[0].kinds[0].color, "#A2845E");
            compare(Qt.color(model.pickups[0].kinds[1].color), look.colorKindFallback);
            compare(model.pickups[0].kinds[1].name, "Abholung", "a kind the source does not name");
            compare(model.street, "Beispielweg");
            compare(model.place, "Musterstadt");
            compare(words.address("Beispielweg", "Musterstadt"), "Beispielweg, Musterstadt");
            compare(words.address("Beispielweg", ""), "Beispielweg");
        }

        function test_card_shows_only_rows_that_fit() {
            card.height = 110;
            tryVerify(() => texts(card).includes("Heute"));
            tryVerify(() => !texts(card).includes("Fr, 26. Juni"), 1000, "110 high holds two rows at most");
            compare(texts(card)[0], "Müllabfuhr");
            card.height = 400;
            tryVerify(() => texts(card).includes("Di, 30. Juni"));
            verify(!texts(card).includes("Fr, 10. Juli"), "never more than five dates");
            card.height = 170;
        }

        function test_large_view_shows_at_most_seven_dates() {
            tryVerify(() => texts(detail).includes("Di, 14. Juli"));
            const shown = texts(detail);
            compare(shown.slice(0, 2), ["Müllabfuhr", "Beispielweg, Musterstadt"]);
            verify(!shown.includes("Do, 16. Juli"));
        }

        // A street is chosen, but no date lies ahead.
        function test_without_a_date_ahead_a_sentence_stands_there() {
            const passed = JSON.parse(JSON.stringify(root.example));
            passed.collections = passed.collections.slice(0, 1);
            const cases = [[passed, "Keine Termine bekannt."], [Object.assign({}, root.example, {
                        "collections": []
                    }), "Keine Termine bekannt."], [null, "Die Termine werden geladen …"], [
                    {},
                    "Die Termine werden geladen …"]];
            for (const [content, sentence] of cases) {
                card.content = content;
                detail.content = content;
                compare(texts(card), ["Müllabfuhr", sentence]);
                verify(texts(detail).includes(sentence));
                compare(textFaults(card), []);
                compare(textFaults(detail), []);
            }
            card.content = root.example;
            detail.content = root.example;
            verify(!texts(card).includes("Keine Termine bekannt."), "with dates no sentence");
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                {
                    "collections": [null, 4,
                        {
                            "date": "soon",
                            "kinds": "x"
                        }
                    ]
                }
            ])
                card.content = content;
            card.content = root.example;
        }

        function test_narrow_card_puts_the_date_above_the_kinds_and_keeps_their_names() {
            wait(0);
            const labels = textBoxes(narrowCard);
            const today = labels.find(label => label.item.text === "Heute");
            const kind = labels.find(label => label.item.text === "Bioabfall");
            verify(today !== undefined && kind !== undefined, "date and name are both there");
            verify(kind.rect.y >= today.rect.y + today.rect.height - 0.01, "the name stands below the date");
            verify(kind.rect.width > 40, "the name has room: " + kind.rect.width);
            compare(textFaults(narrowCard), []);
        }

        function test_wide_card_keeps_date_and_kinds_side_by_side() {
            wait(0);
            const labels = textBoxes(card);
            const today = labels.find(label => label.item.text === "Heute");
            const kind = labels.find(label => label.item.text === "Bioabfall");
            verify(kind.rect.x >= today.rect.x + look.rowSmall.whenWidth);
            verify(Math.abs(kind.rect.y - today.rect.y) < 3);
        }
    }
}
