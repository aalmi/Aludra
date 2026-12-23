import QtQuick
import FrameTest
import Frame as Frame
import ".."

// What the calendar plugin says where not everything could be read: it never claims that there are
// no appointments while it does not know.
Item {
    id: root

    AppointmentsExamples {
        id: examples
    }

    width: 1000
    height: 660

    Card {
        id: card

        width: 255
        height: 170
        active: true
    }

    Detail {
        id: detail

        x: 410
        width: 587
        height: 543
        active: true
    }

    PluginTestCase {
        name: "AppointmentsFailures"

        function init() {
            failOnWarning(/.?/);
            standAt(examples.now);
            for (const part of [card, detail]) {
                part.content = examples.plain;
                part.status = "ok";
            }
        }

        function cleanup() {
            Frame.Device.frozenNowMs = NaN;
        }

        // Stops the clock at a time. The parts look at it when they come forward.
        function standAt(ms: double) {
            Frame.Device.frozenNowMs = ms;
            for (const part of [card, detail]) {
                part.active = false;
                part.active = true;
            }
        }

        // Where every calendar fails, the service keeps the last data as it was and says "stale".
        function test_a_failed_fetch_is_not_taken_for_an_empty_calendar() {
            for (const part of [card, detail]) {
                part.content = examples.nothing;
                part.status = "stale";
            }
            compare(texts(card), ["Familienkalender", "Nicht abrufbar: Familie"]);
            verify(texts(detail).includes("Familie: gerade nicht abrufbar, Stand 24.06.2026, 10:00 Uhr"));
            verify(!texts(detail).includes("Keine Termine in den nächsten 30 Tagen."));
            card.content = examples.busy;
            tryVerify(() => texts(card).some(text => text.endsWith("weitere heute")), 1000, "a short gap needs no word");
            standAt(examples.now + 2 * 86400000);
            card.content = examples.dataOf([examples.whole("Ferien", 0, 9)]);
            tryVerify(() => texts(card).includes("Nicht abrufbar: Familie"));
        }

        function test_card_says_both_what_is_missing_today_and_who_is_silent() {
            card.content = examples.dataOf(examples.busy.events, [examples.calendar("Familie", "green"), examples.calendar("Arbeit", "blue", {
                    "state": "denied"
                })]);
            tryVerify(() => texts(card).some(text => / weitere heute · Nicht abrufbar: Arbeit$/.test(text)));
            compare(layoutFaults(card), []);
        }

        function test_large_view_says_that_there_is_more() {
            detail.content = Object.assign({
                "cut": true
            }, examples.busy);
            tryVerify(() => texts(detail).includes("Es gibt mehr Termine. Hier stehen die nächsten 9."));
        }

        function test_large_view_says_what_is_wrong_with_a_calendar() {
            detail.content = examples.troubled;
            tryVerify(() => texts(detail).some(text => text.startsWith("Schule: Einige")));
            const notes = texts(detail).slice(-4);
            verify(notes[0].startsWith("Gemeinsamer Kalender der Familie: Unter der Adresse gibt es keinen Kalender mehr."), notes[0]);
            compare(notes[1], "Arbeit: gerade nicht abrufbar, Stand 24.06.2026, 10:00 Uhr");
            compare(notes[2], "Verein: Aludra kann diesen Kalender nicht lesen.");
        }
    }
}
