import QtQuick
import QtTest
import Frame
import FrameTest
import ".."

// The display part of the example plugin: the mapping of `data`, the words, what card and large
// view show, the narrow card, the layout rules at several sizes, and the buttons of the large view.
Item {
    id: root

    function day(id: string, name: string, date: string, days: int): var {
        return {
            "id": id,
            "name": name,
            "date": date,
            "days": days
        };
    }

    readonly property var example: ({
            "today": "2026-06-24",
            "day_of_year": 175,
            "days_in_year": 365,
            "chosen": day("christmas_eve", "Heiligabend", "2026-12-24", 183),
            "upcoming": [day("own_0", "Omas Geburtstag", "2026-08-15", 52), day("halloween", "Halloween", "2026-10-31", 129), day("st_nicholas", "Nikolaus", "2026-12-06", 165), day("christmas_eve", "Heiligabend", "2026-12-24", 183)],
            "computed": 1782288276
        })

    function chosen(changes: var): var {
        return Object.assign({
            "day": {
                "value": "christmas_eve",
                "label": "Heiligabend"
            },
            "title": "",
            "rows": 5,
            "weekday": true,
            "unit": "days"
        }, changes);
    }

    width: 900
    height: 640
    // Mirrored as the frame mirrors everything for a language written from right to left.
    LayoutMirroring.enabled: Texts.rightToLeft
    LayoutMirroring.childrenInherit: true

    ExampleWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    ExampleWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    ExampleModel {
        id: model

        content: root.example
        settings: root.chosen({})
    }

    Card {
        id: card

        width: 255
        height: 170
        content: root.example
        settings: root.chosen({})
    }

    Card {
        id: narrowCard

        x: 265
        width: 140
        height: 170
        content: root.example
        settings: root.chosen({
            "unit": "weeks",
            "title": "Ferien in"
        })
    }

    Detail {
        id: detail

        x: 415
        width: 485
        height: 640
        content: root.example
        settings: root.chosen({})
        active: true
    }

    SignalSpy {
        id: requests

        target: detail
        signalName: "settingsChangeRequested"
    }

    PluginTestCase {
        name: "Example"

        function init() {
            card.content = root.example;
            card.settings = root.chosen({});
            detail.content = root.example;
            detail.settings = root.chosen({});
            detail.controls = false;
            model.content = root.example;
            requests.clear();
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
        }

        function test_data_is_mapped_by_the_model() {
            compare(model.chosen.name, "Heiligabend");
            compare(model.chosen.days, 183);
            compare(new Date(model.chosen.dateMs).getDate(), 24);
            compare(model.upcoming.map(day => day.id), ["own_0", "halloween", "st_nicholas", "christmas_eve"]);
            compare(model.upcoming.map(day => day.chosen), [false, false, false, true]);
            compare([model.dayOfYear, model.daysInYear], [175, 365]);
            compare(model.computedMs, 1782288276000);
            compare([model.unit, model.withWeekday, model.heading], ["days", true, ""]);
        }

        function test_model_survives_data_of_any_shape() {
            for (const content of [null, undefined, "text", 7, [],
                {},
                {
                    "chosen": 5,
                    "upcoming": "none",
                    "computed": "now"
                }
            ]) {
                model.content = content;
                compare(model.chosen, null);
                compare(model.upcoming, []);
                compare(model.dayOfYear, 0);
                verify(isNaN(model.computedMs));
            }
            model.content = {
                "upcoming": [root.day("a", "Gut", "2026-07-01", 7), root.day("b", "Ohne Datum", "bald", 3), root.day("c", "Vorbei", "2026-06-01", -2), null, 5]
            };
            compare(model.upcoming.map(day => day.name), ["Gut"]);
        }

        function test_words_count_in_days_and_weeks() {
            compare([words.count(183, "days", 7), words.unitWord(183, "days", 7)], ["183", "Tage"]);
            compare([words.count(1, "days", 7), words.unitWord(1, "days", 7)], ["1", "Tag"]);
            compare([words.count(183, "weeks", 7), words.unitWord(183, "weeks", 7)], ["26", "Wochen"]);
            compare([words.count(13, "weeks", 7), words.unitWord(13, "weeks", 7)], ["1", "Woche"]);
            compare([words.count(6, "weeks", 7), words.unitWord(6, "weeks", 7)], ["6", "Tage"], "less than a week stays days");
            compare([words.count(0, "weeks", 7), words.unitWord(0, "weeks", 7)], ["", "Heute"]);
            compare(words.target("Heiligabend", 183), "bis Heiligabend");
            compare(words.target("Heiligabend", 0), "Heiligabend");
            compare(words.date(model.chosen.dateMs, true), "Do, 24. Dezember");
            compare(words.date(model.chosen.dateMs, false), "24. Dezember");
            compare(words.yearLine(175, 365), "Tag 175 von 365");
            compare(words.yearLine(0, 0), "");
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.distance(3, "days", 7)], ["Noch", "3 Tage"]);
            Texts.language = "es";
            compare([sampleWords.title, sampleWords.distance(3, "days", 7), sampleWords.distance(1, "days", 7)], ["Faltan", "3 días", "1 día"]);
            compare(sampleWords.target("Navidad", 3), "bis Navidad", "a text the language lacks stays German");
            Texts.language = "it";
            compare(sampleWords.title, "Noch", "a language without a file is shown in English, else German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Texts.language = "ar";
            if (Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            compare(words.count(183, "days", 7), "١٨٣");
            verify(words.distance(183, "days", 7).includes("١٨٣"));
            verify(words.yearLine(175, 365).includes("١٧٥"));
        }

        function test_parts_mirror_without_faults_in_arabic() {
            Texts.language = "ar";
            if (!Texts.rightToLeft)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            compare(layoutFaults(card), []);
            compare(layoutFaults(detail), []);
        }

        function test_card_shows_heading_count_name_and_date() {
            compare(texts(card), ["Noch", "183", "Tage", "bis Heiligabend", "Do, 24. Dezember"]);
            card.settings = root.chosen({
                "title": "Ferien in",
                "weekday": false,
                "unit": "weeks"
            });
            compare(texts(card), ["Ferien in", "26", "Wochen", "bis Heiligabend", "24. Dezember"]);
        }

        function test_narrow_or_low_card_leaves_the_date_out() {
            verify(narrowCard.narrow);
            verify(!card.narrow);
            compare(texts(narrowCard), ["Ferien in", "26", "Wochen", "bis Heiligabend"]);
            card.height = 120;
            compare(texts(card), ["Noch", "183", "Tage", "bis Heiligabend"]);
            card.height = 170;
        }

        function test_on_the_day_itself_the_card_says_today() {
            card.content = Object.assign({}, root.example, {
                "chosen": root.day("christmas_eve", "Heiligabend", "2026-12-24", 0)
            });
            compare(texts(card), ["Heute", "Heiligabend", "Do, 24. Dezember"]);
            card.settings = root.chosen({
                "title": "Ferien"
            });
            compare(texts(card)[0], "Ferien", "an own heading always stands");
        }

        function test_card_without_data_shows_nothing_and_does_not_fail() {
            card.content = null;
            compare(texts(card), []);
        }

        function test_large_view_lists_the_days_and_when_they_were_calculated() {
            const shown = texts(detail);
            compare(shown.slice(0, 2), ["Bis dahin", "Tag 175 von 365"]);
            verify(shown.includes("Halloween"));
            verify(shown.includes("Omas Geburtstag"), "a day of the user stands among the others");
            verify(shown.includes("Sa, 15. August") && shown.includes("52 Tage"));
            verify(shown.includes("Sa, 31. Oktober"));
            verify(shown.includes("129 Tage"));
            verify(shown.includes("Stand 10:04 Uhr"));
            detail.settings = root.chosen({
                "unit": "weeks",
                "title": "Ferien"
            });
            verify(texts(detail).includes("18 Wochen"));
            compare(texts(detail)[0], "Ferien");
        }

        function test_buttons_show_with_the_controls_and_ask_for_the_other_unit() {
            verify(!texts(detail).includes("Wochen"), "no buttons before a tap");
            detail.controls = true;
            tryVerify(() => findChild(detail, "choice:weeks").parent.parent.opacity === 1);
            mouseClick(findChild(detail, "choice:days"));
            compare(requests.count, 0, "the chosen unit asks for nothing");
            mouseClick(findChild(detail, "choice:weeks"));
            compare(requests.count, 1);
            compare(requests.signalArguments[0][0], {
                "unit": "weeks"
            });
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get_data(): var {
            return [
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
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            const before = Qt.size(size.part.width, size.part.height);
            size.part.width = size.width;
            size.part.height = size.height;
            detail.controls = true;
            tryVerify(() => findChild(detail, "choice:weeks").parent.parent.opacity === 1);
            compare(layoutFaults(size.part), []);
            size.part.width = before.width;
            size.part.height = before.height;
        }
    }
}
