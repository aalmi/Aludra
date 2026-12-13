import QtQuick
import Frame
import FrameTest
import ".."

// The words of the weather in other languages, and card and large view mirrored for a language
// written from right to left.
Item {
    id: root

    readonly property var place: ({
            "place": {
                "name": "Berlin"
            }
        })
    // Wednesday, 24 June 2026, 10:09:36 in Berlin, and five minutes before it in seconds.
    readonly property double moment: 1782288576000
    readonly property int fetchedS: 1782288276
    readonly property var example: ({
            "current": {
                "temperature_c": -3.4,
                "code": 2,
                "is_day": true
            },
            "hours": [0, 1, 2].map(hour => ({
                        "time": 1782288000 + hour * 3600,
                        "temperature_c": -3 + hour,
                        "code": 2,
                        "is_day": true
                    })),
            "days": [0, 1, 2].map(day => ({
                        "date": "2026-06-" + (24 + day),
                        "code": day,
                        "min_c": -6 + day,
                        "max_c": 1 + day
                    })),
            "fetched": {
                "forecast": root.fetchedS
            }
        })

    width: 870
    height: 600

    WeatherWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    WeatherWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    // Everything below is mirrored, as the frame does it for Arabic.
    Item {
        anchors.fill: parent
        LayoutMirroring.enabled: true
        LayoutMirroring.childrenInherit: true

        Card {
            id: card

            width: 272
            height: implicitHeight
            content: root.example
            context: root.place
        }

        Detail {
            id: detail

            // The large view in landscape.
            x: 280
            width: 587
            height: 543
            content: root.example
            context: root.place
        }
    }

    PluginTestCase {
        name: "WeatherWords"

        function init() {
            Device.frozenNowMs = root.moment;
            // The clocks of the parts read the stopped clock again.
            for (const part of [card, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
            Device.frozenNowMs = NaN;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.now, sampleWords.condition(0), sampleWords.highLow(24, 13)], ["Jetzt", "Klar", "H: 24° T: 13°"]);
            Texts.language = "es";
            compare([sampleWords.now, sampleWords.condition(0), sampleWords.highLow(24, 13)], ["Ahora", "Despejado", "Máx.: 24° Mín.: 13°"]);
            compare(sampleWords.condition(3), "Bedeckt", "a text the language lacks stays German");
            Texts.language = "it";
            compare(sampleWords.now, "Jetzt", "a language without a file is shown in English, else German");
        }

        function test_negative_temperatures_keep_the_minus_sign() {
            compare([words.degrees(-3.4), words.degrees(0.2), words.degrees(NaN)], ["−3°", "0°", ""]);
        }

        function test_numbers_take_the_digits_of_the_language() {
            Texts.language = "ar";
            if (Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(words.degrees(24).includes("٢٤"));
            verify(words.uv(6.2).includes("٦"));
            verify(words.hourName(1, 1782291600000).includes("١١"));
        }

        function test_mirrored_parts_keep_their_rules() {
            compare(layoutFaults(card), []);
            compare(layoutFaults(detail), []);
            Texts.language = "ar";
            compare(layoutFaults(card), [], "also with the words and digits of Arabic");
            compare(layoutFaults(detail), []);
        }

        function test_mirrored_day_row_runs_from_the_right() {
            const boxes = textBoxes(detail).filter(box => box.item.text === "Heute" || box.item.text === "−6°" || box.item.text === "1°");
            compare(boxes.length, 3, texts(detail).join(" | "));
            const at = text => boxes.find(box => box.item.text === text).rect.x;
            verify(at("Heute") > at("−6°") && at("−6°") > at("1°"), "name, low and high from right to left");
        }

        function test_mirrored_card_puts_the_place_right_and_the_condition_left() {
            const boxes = textBoxes(card);
            const placeBox = boxes.find(box => box.item.text === "Berlin");
            verify(placeBox !== undefined, texts(card).join(" | "));
            const condition = boxes.find(box => box.item.text === "Teils bewölkt");
            verify(placeBox.rect.x > condition.rect.x, "the place stands right of the condition");
        }
    }
}
