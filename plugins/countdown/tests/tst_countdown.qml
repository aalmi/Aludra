import QtQuick
import Frame
import FrameTest
import ".."

// The display part of the countdown plugin, first half: the mapping of `data` and the German
// word forms. What card and large view show: tst_countdown_views.qml.
Item {
    id: root

    CountdownExamples {
        id: examples
    }

    width: 1000
    height: 660

    CountdownWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    CountdownWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    CountdownModel {
        id: model

        content: examples.plain
    }

    Card {
        id: card

        width: 255
        height: 170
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

    PluginTestCase {
        name: "Countdown"

        function init() {
            failOnWarning(/.?/);
            card.content = examples.plain;
            detail.content = examples.plain;
            model.content = examples.plain;
        }

        function cleanup() {
            Texts.language = Texts.sourceLanguage;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.leadUntil, sampleWords.amount("days", 3)], ["Wachstumskalender", "Noch", "3 Tage"]);
            Texts.language = "es";
            compare([sampleWords.title, sampleWords.leadUntil, sampleWords.amount("days", 3), sampleWords.amount("days", 1)], ["Contador de días", "Faltan", "3 días", "1 día"]);
            compare(sampleWords.today, "Heute", "a text the language lacks stays German");
            Texts.language = "it";
            compare(sampleWords.title, "Wachstumskalender", "a language without a file is shown in English, else German");
        }

        function test_numbers_take_the_digits_of_the_language() {
            Texts.language = "ar";
            if (Texts.meta.numbering !== "arab")
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            compare(words.number(997), "٩٩٧");
            verify(words.amount("days", 23).includes("٢٣"));
            verify(words.shownRange(5, 5, 20).includes("٢٠"));
        }

        function test_data_is_mapped_by_the_model() {
            compare(model.entries.map(entry => entry.name), ["Sommerurlaub", "Mia", "Einzug"]);
            compare(model.lead.name, "Sommerurlaub");
            compare([model.lead.state, model.lead.days, model.lead.due], ["until", 247, false]);
            compare(new Date(model.lead.dateMs).getDate(), 10);
            compare(model.entries[1].span, {
                "years": 2,
                "months": 8,
                "days": 4,
                "weeks": 139
            });
            compare(model.marks.map(mark => mark.name + " " + mark.value + " " + mark.inDays), ["Mia 1000 21", "Mia 3 116", "Einzug 3000 347"]);
            compare(new Date(model.todayMs).getDate(), 5);
            verify(!model.dueToday);
            model.content = examples.round;
            verify(model.dueToday);
            compare(model.lead.mark, {
                "unit": "days",
                "value": 1000
            });
        }

        function test_model_survives_data_of_any_shape() {
            for (const content of [null, undefined, "text", 7, [],
                {},
                {
                    "today": 5,
                    "entries": "none",
                    "marks": 3
                }
            ]) {
                model.content = content;
                compare(model.entries, []);
                compare(model.marks, []);
                compare(model.lead, null);
                verify(!model.dueToday);
                verify(isNaN(model.todayMs));
                card.content = content;
                detail.content = content;
                compare(texts(card), []);
            }
            model.content = {
                "entries": [examples.mia, null, 5, examples.entry("", "since", 3, "2026-11-02", {}), examples.entry("Ohne Tag", "since", 3, "bald", {}), examples.entry("Rückwärts", "since", -3, "2026-11-02", {}), examples.entry("Irgendwie", "sideways", 3, "2026-11-02", {}), examples.entry("Halb", "since", 3, "2026-11-02", {
                        "span": {
                            "years": "two"
                        },
                        "mark": {
                            "unit": "moons",
                            "value": 3
                        },
                        "soon": true,
                        "next": "bald"
                    })],
                "marks": [examples.coming("Mia", "days", 1000, "2026-11-26", 21), examples.coming("Mia", "days", 1000, "2026-11-26", 0), examples.coming("", "days", 1000, "2026-11-26", 21), examples.coming("Mia", "moons", 3, "2026-11-26", 21), null]
            };
            compare(model.entries.map(entry => entry.name), ["Mia", "Halb"]);
            compare([model.entries[1].span, model.entries[1].mark, model.entries[1].announced], [null, null, null]);
            compare(model.marks.length, 1);
        }

        function test_word_forms_data(): var {
            return [
                {
                    "tag": "until",
                    "entry": examples.entry("x", "until", 23, "2026-11-28", {}),
                    "lead": ["Noch", "23", "Tage"],
                    "distance": "in 23 Tagen"
                },
                {
                    "tag": "two days left",
                    "entry": examples.entry("x", "until", 2, "2026-11-07", {}),
                    "lead": ["Noch", "2", "Tage"],
                    "distance": "in 2 Tagen"
                },
                {
                    "tag": "tomorrow",
                    "entry": examples.entry("x", "until", 1, "2026-11-06", {}),
                    "lead": ["", "", "Morgen"],
                    "distance": "Morgen"
                },
                {
                    "tag": "the day itself",
                    "entry": examples.entry("x", "today", 0, "2026-11-05", {}),
                    "lead": ["", "", "Heute"],
                    "distance": "Heute"
                },
                {
                    "tag": "since yesterday",
                    "entry": examples.entry("x", "since", 1, "2026-11-04", {}),
                    "lead": ["", "", "Gestern"],
                    "distance": "Gestern"
                },
                {
                    "tag": "since",
                    "entry": examples.entry("x", "since", 997, "2024-02-12", {}),
                    "lead": ["Seit", "997", "Tagen"],
                    "distance": "997 Tage"
                },
                {
                    "tag": "over since yesterday",
                    "entry": examples.entry("x", "past", 1, "2026-11-04", {}),
                    "lead": ["", "", "Gestern"],
                    "distance": "Gestern"
                },
                {
                    "tag": "over",
                    "entry": examples.entry("x", "past", 5, "2026-10-31", {}),
                    "lead": ["Vor", "5", "Tagen"],
                    "distance": "vor 5 Tagen"
                },
                {
                    "tag": "round number of days today",
                    "entry": examples.entry("x", "since", 10000, "1999-06-20", {
                        "mark": {
                            "unit": "days",
                            "value": 10000
                        }
                    }),
                    "lead": ["Heute", "10.000", "Tage"],
                    "distance": "Heute"
                },
                {
                    "tag": "first anniversary today",
                    "entry": examples.entry("x", "since", 365, "2025-11-05", {
                        "mark": {
                            "unit": "years",
                            "value": 1
                        }
                    }),
                    "lead": ["Heute", "1", "Jahr"],
                    "distance": "Heute"
                },
                {
                    "tag": "round number tomorrow",
                    "entry": examples.entry("x", "since", 999, "2024-02-10", {
                        "soon": true,
                        "next": examples.coming("x", "days", 1000, "2026-11-06", 1)
                    }),
                    "lead": ["Morgen", "1000", "Tage"],
                    "distance": "999 Tage"
                },
                {
                    "tag": "anniversary in three days",
                    "entry": examples.entry("x", "since", 1092, "2023-11-08", {
                        "soon": true,
                        "next": examples.coming("x", "years", 3, "2026-11-08", 3)
                    }),
                    "lead": ["In 3 Tagen", "3", "Jahre"],
                    "distance": "1092 Tage"
                }
            ];
        }

        function test_word_forms(row: var) {
            model.content = examples.leading(row.entry);
            const lead = words.lead(model.lead);
            compare([lead.label, lead.count, lead.unit], row.lead);
            compare(words.distance(model.lead), row.distance);
        }

        function test_words_of_spans_marks_and_dates() {
            compare(words.span(examples.spanOf(2, 8, 24, 142).span), "2 Jahre, 8 Monate, 24 Tage");
            compare(words.span(examples.spanOf(1, 1, 1, 56).span), "1 Jahr, 1 Monat, 1 Tag");
            compare(words.span(examples.spanOf(3, 0, 0, 156).span), "3 Jahre");
            compare(words.span(examples.spanOf(0, 0, 2, 0).span), "2 Tage");
            compare([words.weeks(examples.spanOf(2, 8, 24, 142).span), words.weeks(examples.spanOf(0, 0, 7, 1).span), words.weeks(examples.spanOf(0, 0, 2, 0).span)], ["142 Wochen", "1 Woche", ""]);
            compare(words.joined(["a", "", "b"]), "a · b");
            compare(model.marks.map(mark => words.mark(mark)), ["1000 Tage Mia", "3 Jahre Mia", "3000 Tage Einzug"]);
            compare(words.ahead(1), "Morgen");
            compare(words.ahead(21), "in 21 Tagen");
            compare([words.number(9999), words.number(10000), words.number(28759)], ["9999", "10.000", "28.759"]);
            compare(words.date(model.lead.dateMs, true), "Sa, 10. Juli 2027");
            compare(words.date(model.lead.dateMs, false), "10. Juli 2027");
            compare(words.longDate(model.todayMs), "Donnerstag, 5. November 2026");
            compare(words.longDate(NaN), "");
            compare(words.shownRange(5, 5, 20), "6–10 von 20");
            compare(words.shownRange(0, 3, 3), "");
        }
    }
}
