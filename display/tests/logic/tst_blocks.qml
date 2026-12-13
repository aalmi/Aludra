import QtQuick
import QtTest
import Frame

// The building blocks of the module Frame that plugins rely on: the forms of dates and numbers,
// the list, the touch area, the label and the pace of a long movement.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin (the tests run in that time zone).
    readonly property double moment: 1782288576000
    property int taps: 0
    property var swipes: []

    width: 400
    height: 400

    RowList {
        id: list

        width: 200
        height: 100
        limit: 3

        Repeater {
            id: rows

            model: 5

            Item {
                implicitHeight: 30
            }
        }
    }

    Rectangle {
        id: target

        y: 200
        width: 200
        height: 200
    }

    TouchArea {
        id: touch

        anchors.fill: target
        dimTarget: target
        swipeHorizontal: true
        swipeVertical: true
        onTapped: root.taps += 1
        onSwipedHorizontally: (direction, offset) => root.swipes.push(["sideways", direction, offset])
        onSwipedVertically: (direction, offset) => root.swipes.push(["upright", direction, offset])
    }

    Label {
        id: latin

        text: "Stadtbibliothek"
    }

    Label {
        id: arabic

        width: 200
        text: "المكتبة العامة"
    }

    PillButton {
        id: lowPill

        x: 220
        y: 100
        height: 40
        text: "Weiter"
        onTapped: root.taps += 1
    }

    Tick {
        id: tick

        period: 1000
    }

    Pace {
        id: pace

        duration: 1000
        stepMs: Style.paceStepProgressMs
    }

    TestCase {
        name: "Blocks"
        when: windowShown

        function init() {
            Device.pixelScale = 1;
            Texts.language = Texts.sourceLanguage;
            Texts.country = "DE";
            root.taps = 0;
            root.swipes = [];
        }

        function test_dates_in_german() {
            compare(Texts.clockTime(root.moment), "10:09");
            compare(Texts.clockSeconds(root.moment), "36");
            compare(Texts.longDate(root.moment), "Mittwoch, 24. Juni");
            compare(Texts.fullDate(1746245520000), "3. Mai 2025");
            compare(Texts.relativeDay(root.moment, root.moment), "Heute");
            compare(Texts.relativeDay(root.moment + 20 * 3600000, root.moment), "Morgen");
            compare(Texts.relativeDay(root.moment + 2 * Texts.msPerDay, root.moment), "Fr, 26. Juni");
            compare(Texts.daysAhead(root.moment - 11 * 3600000, root.moment), -1, "yesterday evening is a day back");
        }

        // A full hour in every language and in a country with twelve hours. Arabic counts 24
        // hours in every country (meta.clock, decision of 1.12.2026).
        function test_hours_in_every_language() {
            const evening = new Date(2026, 5, 24, 23, 40).getTime();
            const wanted = {
                "de": ["23 Uhr", "23:40"],
                "en": ["23:00", "23:40"],
                "es": ["23:00", "23:40"],
                "it": ["ore 23", "23:40"],
                "fr": ["23 h", "23:40"],
                "ar": ["٢٣:٠٠", "٢٣:٤٠"]
            };
            for (const language in wanted) {
                Texts.language = language;
                compare([Texts.hourOfDay(evening), Texts.clockTime(evening)], wanted[language], language);
                compare(Texts.dayPeriod(evening), "", language);
            }
            Texts.country = "EG";
            compare(Texts.clockTime(evening), "٢٣:٤٠", "Arabic in Egypt");
            Texts.language = "en";
            Texts.country = "US";
            compare([Texts.hourOfDay(evening), Texts.clockTime(evening), Texts.clockDigits(evening)], ["11\u202fPM", "11:40\u202fPM", "11:40"]);
            compare(Texts.dayPeriod(evening), "PM");
        }

        function test_numbers_in_german() {
            compare(Texts.number(1048.6, 2), "1.048,60");
            compare(Texts.number(1234567.891, 1), "1.234.567,9");
            compare(Texts.number(-0.83, 2), "−0,83");
            compare(Texts.number(-0.004, 2), "0,00", "rounded to zero: no minus");
            compare(Texts.number(-0.4, 0), "0");
            compare(Texts.number(21, 0), "21");
        }

        function test_list_shows_what_fits_and_shares_the_height() {
            tryCompare(list, "shownCount", 3);
            compare(rows.itemAt(0).height, 100 / 3);
            compare(rows.itemAt(2).y, 200 / 3);
            verify(!rows.itemAt(3).visible);
            compare(list.lines.length, 2, "a line above every row but the first");
            list.height = 50;
            tryCompare(list, "shownCount", 1);
            list.minimum = 2;
            list.height = 51;
            tryCompare(list, "shownCount", 2, 1000, "rows named as minimum are shown even if they do not fit");
            list.minimum = 0;
            list.height = 100;
        }

        function test_tap_and_press_feedback() {
            mousePress(target, 100, 100);
            verify(touch.held);
            compare(target.opacity, Style.opacityCardPressed);
            mouseRelease(target, 100, 100);
            compare(root.taps, 1);
            tryCompare(target, "opacity", 1);
        }

        function test_wandering_finger_is_no_tap() {
            mousePress(target, 100, 100);
            mouseMove(target, 100 + Style.tapMaxDistancePx + 2, 100, 400);
            verify(!touch.held, "the press feedback ends when the finger wanders");
            mouseRelease(target, 100 + Style.tapMaxDistancePx + 2, 100, Qt.LeftButton, Qt.NoModifier, 400);
            compare(root.taps, 0);
            compare(root.swipes.length, 0, "too short and too slow for a swipe");
        }

        function test_swipe_follows_the_finger_in_one_direction() {
            mousePress(target, 150, 100);
            mouseMove(target, 130, 102, 50);
            mouseMove(target, 60, 130, 50);
            compare(touch.followX, -90 * Style.dragFollowRatio);
            compare(touch.followY, 0, "the direction is fixed once the finger has moved");
            mouseMove(target, -150, 100, 50);
            compare(touch.followX, -Style.dragFollowMax, "the element follows only so far");
            mouseRelease(target, -150, 100);
            compare(root.swipes, [["sideways", 1, -Style.dragFollowMax]]);
            compare(touch.followX, 0);
        }

        function test_swipe_up_is_towards_the_next() {
            mousePress(target, 100, 150);
            mouseMove(target, 100, 110, 50);
            mouseMove(target, 100, 70, 50);
            mouseRelease(target, 100, 70);
            compare(root.swipes.length, 1);
            compare(root.swipes[0][0], "upright");
            compare(root.swipes[0][1], 1);
        }

        function test_thresholds_count_in_screen_pixels() {
            Device.pixelScale = 2;
            mousePress(target, 100, 100);
            mouseMove(target, 100 + Style.tapMaxDistancePx / 2 + 1, 100, 400);
            verify(!touch.held, "half the distance in layout points is the full distance on the screen");
            mouseRelease(target, 100 + Style.tapMaxDistancePx / 2 + 1, 100, Qt.LeftButton, Qt.NoModifier, 400);
            compare(root.taps, 0);
        }

        function test_label_picks_the_typeface_by_script() {
            compare(latin.font.family, Style.fontFamily);
            verify(!latin.arabic);
            verify(arabic.arabic);
            compare(arabic.font.family, Style.fontFamilyArabic);
            compare(arabic.effectiveHorizontalAlignment, Text.AlignRight);
            // One line is one line box high, whatever the natural height of the typeface (Qt rounds
            // the position of a line to a fraction of a point).
            fuzzyCompare(latin.height, Style.fontBody.size * Style.fontBody.lineHeight, 0.2);
            fuzzyCompare(arabic.height, Style.fontBody.size * Style.fontBody.lineHeight, 0.2);
        }

        function test_tick_follows_a_stopped_clock_without_changing() {
            Device.frozenNowMs = root.moment;
            tick.active = true;
            compare(tick.now, root.moment - root.moment % 1000);
            let changes = 0;
            const count = () => changes += 1;
            tick.nowChanged.connect(count);
            wait(1200);
            tick.nowChanged.disconnect(count);
            compare(changes, 0);
            tick.active = false;
            Device.frozenNowMs = NaN;
        }

        // In steps from a timer, and still done after its duration when the display was busy for
        // a while and the steps came late.
        function test_pace_steps_and_keeps_its_duration() {
            pace.restart();
            let steps = 0;
            const count = () => steps += 1;
            pace.valueChanged.connect(count);
            const start = Date.now();
            pace.running = true;
            wait(200);
            const busyUntil = Date.now() + 300;
            while (Date.now() < busyUntil) {}
            tryVerify(() => pace.done, 3000);
            const elapsed = Date.now() - start;
            pace.valueChanged.disconnect(count);
            pace.running = false;
            verify(elapsed >= pace.duration - 60 && elapsed <= pace.duration + 250, "done after " + elapsed + " ms");
            const most = pace.duration / pace.stepMs + 1;
            verify(steps >= most / 2 && steps <= most, steps + " steps, at most " + most);
        }

        // The clock of the device is set back an hour (by hand, or by the network after a start
        // without it) while a movement runs: it goes on as before and ends after its duration.
        // The time of day of the frame is Device.now() (tests/static/qml_rules.py, rule 3). It
        // stands at the new time here, so whatever reckoned with it would stand still.
        function test_pace_keeps_its_time_when_the_clock_is_set_back() {
            const start = Date.now();
            pace.restart();
            pace.running = true;
            wait(300);
            Device.frozenNowMs = start - 3600000;
            try {
                tryVerify(() => pace.done, 3000, "done although the clock went back");
            } finally {
                Device.frozenNowMs = NaN;
            }
            pace.running = false;
            const elapsed = Date.now() - start;
            verify(elapsed <= pace.duration + 250, "done after " + elapsed + " ms");
        }

        // ... and set forward: the movement does not jump to its end.
        function test_pace_does_not_skip_when_the_clock_is_set_forward() {
            pace.restart();
            pace.running = true;
            wait(200);
            Device.frozenNowMs = Date.now() + 3600000;
            try {
                wait(200);
                verify(pace.value > 0.2 && pace.value < 0.7, "value " + pace.value + " after 400 of 1000 ms");
            } finally {
                Device.frozenNowMs = NaN;
            }
            pace.running = false;
        }

        // A slow short drag stays no swipe when the clock is set back while the finger is down
        // (a negative duration made it the fastest flick there is).
        function test_slow_drag_is_no_flick_when_the_clock_is_set_back() {
            mousePress(target, 100, 100);
            Device.frozenNowMs = Date.now() - 3600000;
            try {
                mouseMove(target, 100 + Style.flickMinDistancePx + 4, 100, 400);
                mouseRelease(target, 100 + Style.flickMinDistancePx + 4, 100, Qt.LeftButton, Qt.NoModifier, 400);
            } finally {
                Device.frozenNowMs = NaN;
            }
            compare(root.swipes.length, 0, "too short and too slow for a swipe");
        }

        function test_pace_rests_while_not_visible() {
            pace.restart();
            pace.visible = false;
            pace.running = true;
            wait(300);
            compare(pace.value, 0);
            pace.running = false;
            pace.visible = true;
        }

        function test_low_pill_is_hit_a_little_beyond_its_edge() {
            root.taps = 0;
            mouseClick(root, lowPill.x + lowPill.width / 2, lowPill.y - 1.5);
            compare(root.taps, 1, "40 high, but a finger gets 44");
            mouseClick(root, lowPill.x + lowPill.width / 2, lowPill.y - 4);
            compare(root.taps, 1);
        }
    }
}
