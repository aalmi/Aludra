import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The calendar plugin: the mapping of `data`, the words, what card and large view show and in
// which order, pages of many appointments, calendars that fail, and the layout rules at every size.
Item {
    id: root

    AppointmentsExamples {
        id: examples
    }

    width: 1000
    height: 660

    AppointmentsLook {
        id: look
    }

    AppointmentsWords {
        id: words
    }

    // The same words from a folder of the test: German and one Spanish text.
    AppointmentsWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    AppointmentsModel {
        id: model

        content: examples.plain
        colors: look.colors
        now: examples.now
    }

    Card {
        id: card

        width: 255
        height: 170
        content: examples.plain
        active: true
    }

    Card {
        id: narrowCard

        x: 265
        width: 132
        height: 220
        content: examples.plain
        active: true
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
            active: true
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
        name: "Appointments"

        function init() {
            failOnWarning(/.?/);
            standAt(examples.now);
            model.now = examples.now;
            for (const part of [model, card, narrowCard, detail]) {
                part.content = examples.plain;
                part.status = "ok";
            }
        }

        function cleanup() {
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            Frame.Device.frozenNowMs = NaN;
        }

        // Stops the clock at a time. The parts look at it when they come forward.
        function standAt(ms: double) {
            Frame.Device.frozenNowMs = ms;
            for (const part of [card, narrowCard, detail, mirroredCard, mirroredDetail]) {
                part.active = false;
                part.active = true;
            }
        }

        function mapped(events: var): var {
            model.content = examples.dataOf(events, examples.two);
            return model.appointments;
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.allDay], ["Familienkalender", "Ganztägig"]);
            Frame.Texts.language = "es";
            compare([sampleWords.title, sampleWords.allDay], ["Calendario familiar", "Ganztägig"]);
        }

        function test_the_day_an_appointment_stands_under() {
            const rows = mapped([examples.whole("Ferien", -3, 4), examples.oma, examples.dentist, examples.training]);
            compare(rows.map(row => [row.title, row.heading, row.begun].join()), ["Ferien,true,true", "Geburtstag Oma,false,false", "Zahnarzt Mia,false,false", "Fußball Jonas,true,false"]);
            compare(model.todayCount, 3);
        }

        function test_the_order_of_the_data_stays_within_a_day() {
            model.content = examples.busy;
            compare(model.appointments.map(row => row.title), examples.busy.events.map(event => event.title));
        }

        function test_what_is_over_goes_by_itself() {
            const events = [examples.timed("Früh", 0, 8, 9), examples.timed("Läuft", 0, 10, 11), examples.timed("Ohne Ende", 0, 9.5, 9.5), examples.whole("Gestern", -1, -1), examples.oma];
            compare(mapped(events).map(row => row.title), ["Läuft", "Ohne Ende", "Geburtstag Oma"]);
            model.now = examples.at(0, 11) * 1000;
            compare(model.appointments.map(row => row.title), ["Geburtstag Oma"]);
            model.now = examples.at(1, 0) * 1000;
            compare(model.appointments, []);
        }

        function test_unusable_data_is_left_out() {
            for (const content of [null, 3, "x", [],
                {},
                {
                    "calendars": 3,
                    "events": 3
                },
                {
                    "calendars": [null],
                    "events": [null]
                }
            ]) {
                model.content = content;
                compare(model.appointments, []);
            }
            verify(!mapped([]).length && model.delivered);
            const broken = [null, 7,
                {},
                Object.assign({}, examples.oma, {
                    "first_day": "x"
                }), Object.assign({}, examples.oma, {
                    "last_day": "2026-06-01"
                }), Object.assign({}, examples.oma, {
                    "calendar": 9
                })];
            compare(mapped(broken.concat([Object.assign({}, examples.oma, {
                    "title": 4,
                    "place": 5
                })])).map(row => row.title + row.place), [""]);
            model.content = examples.dataOf([examples.oma], [examples.calendar("A", "nonsense")]);
            compare(String(model.appointments[0].color), "#0a84ff", "an unknown colour is the usual one");
        }

        function test_time_and_line_of_an_appointment_data(): var {
            return [
                {
                    "tag": "within a day",
                    "event": examples.timed("a", 0, 15, 16.5),
                    "time": "15:00",
                    "end": "16:30",
                    "line": ""
                },
                {
                    "tag": "without an end",
                    "event": examples.timed("a", 0, 15, 15),
                    "time": "15:00",
                    "end": "",
                    "line": ""
                },
                {
                    "tag": "into the night",
                    "event": examples.timed("a", 0, 20, 25),
                    "time": "20:00",
                    "end": "01:00",
                    "line": ""
                },
                {
                    "tag": "several days",
                    "event": examples.timed("a", 1, 9, 9 + 48),
                    "time": "09:00",
                    "end": "",
                    "line": "bis Sa, 27. Juni"
                },
                {
                    "tag": "ends today",
                    "event": examples.timed("a", -1, 9, 38),
                    "time": "bis 14:00",
                    "end": "",
                    "line": ""
                },
                {
                    "tag": "began before and goes on",
                    "event": examples.timed("a", -1, 9, 9 + 72),
                    "time": "Ganztägig",
                    "end": "",
                    "line": "bis Fr, 26. Juni"
                },
                {
                    "tag": "whole day",
                    "event": examples.oma,
                    "time": "Ganztägig",
                    "end": "",
                    "line": ""
                },
                {
                    "tag": "whole days",
                    "event": examples.camping,
                    "time": "Ganztägig",
                    "end": "",
                    "line": "bis Mo, 29. Juni"
                },
                {
                    "tag": "with a place",
                    "event": examples.dentist,
                    "time": "15:00",
                    "end": "15:45",
                    "line": "Praxis am Markt"
                }
            ];
        }

        function test_time_and_line_of_an_appointment(data: var) {
            const row = mapped([data.event])[0];
            compare([words.time(row, model.today), words.end(row), words.line(row, model.today, false)], [data.time, data.end, data.line]);
            verify(words.line(row, model.today, true).endsWith("Familie"));
        }

        function test_card_shows_the_next_days() {
            compare(texts(card), ["Heute", "Geburtstag Oma", "Zahnarzt Mia", "15:00", "Morgen", "Fußball Jonas", "17:00"]);
            card.height = 250;
            tryVerify(() => texts(card).includes("Zelten am See"));
            compare(texts(card).slice(-2), ["Sa, 27. Juni", "Zelten am See"]);
            card.height = 170;
        }

        function test_card_says_how_many_of_today_found_no_room() {
            card.content = examples.busy;
            tryVerify(() => texts(card).some(text => text.endsWith("weitere heute")));
            const shown = texts(card).filter(text => text.startsWith("Termin")).length;
            compare(texts(card)[texts(card).length - 1], (9 - shown) + " weitere heute");
            compare(layoutFaults(card), []);
        }

        function test_card_without_appointments() {
            card.content = examples.nothing;
            compare(texts(card), ["Familienkalender", "Keine Termine in den nächsten 30 Tagen."]);
            card.content = null;
            compare(texts(card)[1], "Die Termine werden geladen …");
            card.content = examples.dataOf([], [examples.calendar("Arbeit", "blue", {
                    "state": "denied",
                    "as_of": null
                })]);
            compare(texts(card), ["Familienkalender", "Nicht abrufbar: Arbeit"], "it does not claim an empty calendar");
            card.content = examples.dataOf([], [examples.calendar("Arbeit", "blue", {
                    "state": "stale"
                })]);
            compare(texts(card), ["Familienkalender", "Nicht abrufbar: Arbeit"]);
            card.content = examples.dataOf([], [examples.calendar("Arbeit", "blue", {
                    "partly": true
                })]);
            compare(texts(card), ["Familienkalender", "Keine lesbaren Termine in den nächsten 30 Tagen."]);
        }

        function test_narrow_card_puts_the_time_below_the_title() {
            verify(narrowCard.narrow && !card.narrow);
            tryVerify(() => texts(narrowCard).includes("15:00"));
            const boxes = textBoxes(narrowCard);
            const box = text => boxes.find(found => found.item.text === text).rect;
            verify(box("15:00").y >= box("Zahnarzt Mia").y + box("Zahnarzt Mia").height - 0.01);
        }

        function test_large_view() {
            tryVerify(() => texts(detail).includes("Zelten am See"));
            compare(texts(detail), ["Familienkalender", "Mittwoch, 24. Juni 2026", "Heute", "Geburtstag Oma", "Familie", "Ganztägig", "Zahnarzt Mia", "Praxis am Markt · Familie", "15:00", "15:45", "Morgen", "Fußball Jonas", "Arbeit", "17:00", "18:00", "Sa, 27. Juni", "Zelten am See", "bis Mo, 29. Juni · Familie", "Ganztägig"]);
        }

        function test_every_appointment_stands_on_exactly_one_page() {
            detail.content = examples.many;
            tryVerify(() => detail.pages > 1);
            verify(!detail.turnPage(-1), "there is no page before the first");
            const seen = [];
            for (let page = 0; page < detail.pages; page++) {
                tryVerify(() => texts(detail).includes("Termin " + (detail.starts[page] + 1)));
                compare(layoutFaults(detail), []);
                seen.push(...texts(detail).filter(text => text.startsWith("Termin")));
                verify(texts(detail)[1].includes((detail.starts[page] + 1) + "–"), texts(detail)[1]);
                compare(detail.turnPage(1), page < detail.pages - 1);
            }
            compare(seen, examples.many.events.map(event => event.title));
        }

        // The service hands the same data anew after every fetch.
        function test_the_same_appointments_anew_keep_the_page() {
            detail.content = examples.many;
            tryVerify(() => detail.pages > 1);
            verify(detail.turnPage(1));
            const again = JSON.parse(JSON.stringify(examples.many));
            again.calendars[0].as_of += 1800;
            detail.content = again;
            compare(detail.page, 1);
            detail.content = examples.plain;
            compare([detail.page, detail.pages], [0, 1]);
        }

        function test_in_arabic_everything_is_mirrored_and_keeps_the_rules() {
            Frame.Texts.language = "ar";
            tryVerify(() => texts(mirroredCard).includes("Zahnarzt Mia"));
            const boxes = textBoxes(mirroredCard);
            const title = boxes.findIndex(box => box.item.text === "Zahnarzt Mia");
            verify(boxes[title + 1].rect.x < boxes[title].rect.x, "the time stands left of the title");
            for (const part of [mirroredCard, mirroredDetail])
                compare(layoutFaults(part), []);
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get_data(): var {
            const sizes = [["stack, landscape", card, 259, 170], ["bar, portrait", card, 132, 220], ["lowest", card, 255, 120], ["narrow and low", card, 140, 170], ["alone, portrait", card, 495, 220], ["alone, landscape", card, 259, 511], ["large, landscape", detail, 587, 543], ["large, portrait", detail, 543, 641]];
            const rows = [];
            for (const [tag, part, width, height] of sizes) {
                for (const name of ["plain", "nothing", "busy", "many", "troubled"])
                    rows.push({
                        "tag": tag + ", " + name,
                        "part": part,
                        "width": width,
                        "height": height,
                        "content": examples[name]
                    });
            }
            return rows;
        }

        function test_layout_rules_hold_at_every_size_a_part_can_get(size: var) {
            const before = Qt.size(size.part.width, size.part.height);
            size.part.width = size.width;
            size.part.height = size.height;
            size.part.content = size.content;
            wait(0);
            compare(layoutFaults(size.part), []);
            size.part.width = before.width;
            size.part.height = before.height;
        }
    }
}
