import QtQuick
import QtTest
import Frame

// The building blocks of the settings on their own: the group with its rows, the switch row, the
// segmented control, the stepper, the slider, the signal bars and the forms of the texts.
Item {
    id: root

    property int taps: 0
    property var chosen: null
    property var steps: []
    property var moves: []
    property bool extraRow: true

    width: 420
    height: 600

    Column {
        width: 400

        ListGroup {
            id: group

            width: parent.width

            ListRow {
                id: first

                title: "Erste"
                value: "Wert"
                onTapped: root.taps += 1
            }

            ListRow {
                id: middle

                title: "Mitte"
                present: root.extraRow
                tappable: false
            }

            SwitchRow {
                id: last

                title: "Letzte"
            }
        }

        ListGroup {
            id: emptyGroup

            width: parent.width

            ListRow {
                present: false
            }
        }

        SegmentedControl {
            id: segments

            options: [
                {
                    "value": "a",
                    "label": "Links"
                },
                {
                    "value": "b",
                    "label": "Ein langes Wort hier"
                }
            ]
            value: "a"
            onChosen: value => root.chosen = value
        }

        Stepper {
            id: stepper

            onStepped: direction => root.steps.push(direction)
        }

        Slider {
            id: slider

            width: 300
            height: implicitHeight
            steps: 11
            position: 5
            onMoved: position => root.moves.push(position)
        }

        SignalBars {
            id: bars
        }
    }

    KeyboardLayout {
        id: layout

        width: 901.4
    }

    TestCase {
        name: "Controls"
        when: windowShown

        function init() {
            root.taps = 0;
            root.chosen = null;
            root.steps = [];
            root.moves = [];
            root.extraRow = true;
            wait(50);
        }

        function test_group_is_as_high_as_its_rows_plus_its_gap() {
            tryCompare(group, "shownCount", 3);
            compare(group.height, Style.settingsGroupSpacing + 3 * Style.settingsRowMinHeight);
            compare(first.y, 0);
            compare(last.y, 2 * Style.settingsRowMinHeight);
            verify(first.firstInList && !first.lastInList);
            verify(last.lastInList && !last.firstInList);
        }

        function test_row_that_is_not_present_leaves_no_gap() {
            root.extraRow = false;
            tryCompare(group, "shownCount", 2);
            verify(!middle.visible);
            compare(last.y, Style.settingsRowMinHeight);
            compare(group.height, Style.settingsGroupSpacing + 2 * Style.settingsRowMinHeight);
        }

        function test_group_without_rows_is_not_there() {
            tryCompare(emptyGroup, "height", 0);
            verify(!emptyGroup.visible);
        }

        function test_row_shows_that_it_is_pressed_and_tells_the_tap() {
            mousePress(first);
            verify(first.held);
            mouseRelease(first);
            verify(!first.held);
            compare(root.taps, 1);
            mousePress(middle);
            verify(!middle.held, "a row that only shows something is no button");
            mouseRelease(middle);
        }

        function test_segments_are_equally_wide_and_tell_the_choice() {
            verify(segments.cellWidth > Style.segmentMinWidth, "the longest word decides");
            compare(segments.width, 2 * segments.cellWidth + 2 * Style.segmentPadding);
            compare(segments.chosenIndex, 0);
            mouseClick(segments, segments.width - 10, segments.height / 2);
            compare(root.chosen, "b");
            compare(segments.value, "a", "the owner decides what is chosen");
        }

        function test_stepper_steps_once_per_tap_and_repeats_when_held() {
            mouseClick(stepper, 10, stepper.height / 2);
            mouseClick(stepper, stepper.width - 10, stepper.height / 2);
            compare(root.steps, [-1, 1]);
            root.steps = [];
            mousePress(stepper, stepper.width - 10, stepper.height / 2);
            // Held until it has stepped, not for a time: a busy machine steps late.
            tryVerify(() => root.steps.length >= 3, 5000, "steps while held");
            mouseRelease(stepper, stepper.width - 10, stepper.height / 2);
            const count = root.steps.length;
            wait(200);
            compare(root.steps.length, count);
        }

        function test_slider_follows_the_finger_in_steps() {
            mousePress(slider, slider.width / 2, slider.height / 2);
            mouseMove(slider, slider.width / 2 + 12, slider.height / 2);
            verify(slider.dragging, "after the first pixels sideways");
            compare(root.moves, [], "the same position is no move");
            mouseMove(slider, slider.width - 1, slider.height / 2);
            compare(slider.shown, 10);
            mouseMove(slider, 1, slider.height / 2);
            compare(slider.shown, 0);
            mouseRelease(slider, 1, slider.height / 2);
            compare(root.moves[root.moves.length - 1], 0);
            compare(slider.shown, 5, "without the finger the owner's position shows");
        }

        // The finger coming down sets nothing: the touch may become a scroll of the page.
        function test_slider_waits_until_the_finger_goes_sideways() {
            root.moves = [];
            mousePress(slider, slider.width - 1, slider.height / 2);
            compare(root.moves, [], "nothing on the finger coming down");
            compare(slider.shown, 5);
            mouseMove(slider, slider.width - 3, slider.height / 2 + 30);
            mouseMove(slider, slider.width - 5, slider.height / 2 + 60);
            verify(!slider.dragging);
            mouseRelease(slider, slider.width - 5, slider.height / 2 + 60);
            compare(root.moves, [], "up and down is not the slider's");
            mousePress(slider, 40, slider.height / 2);
            mouseMove(slider, 40 + Style.dragStartDistancePx, slider.height / 2 + 2);
            verify(slider.dragging, "sideways it is taken with the first pixels");
            compare(root.moves, [1]);
            mouseRelease(slider, 40 + Style.dragStartDistancePx, slider.height / 2 + 2);
        }

        function test_slider_takes_a_tap_when_the_finger_lifts() {
            root.moves = [];
            mousePress(slider, slider.width - 1, slider.height / 2);
            compare(root.moves, []);
            mouseRelease(slider, slider.width - 1, slider.height / 2);
            compare(root.moves, [10]);
        }

        function test_signal_bars_follow_the_levels_of_the_design() {
            const levels = [[0, 1], [44, 1], [45, 2], [66, 2], [67, 3], [90, 3], [91, 4], [100, 4]];
            for (const entry of levels) {
                bars.strength = entry[0];
                compare(bars.level, entry[1], "signal " + entry[0]);
            }
        }

        function test_texts_of_the_settings() {
            compare(Texts.photoCount(1), "1 Foto");
            compare(Texts.photoCount(14), "14 Fotos");
            compare(Texts.storage(5320), "5,2 GB");
            compare(Texts.storage(1024), "1024 MB");
            compare(Texts.duration(5), "5 Sekunden");
            compare(Texts.duration(60), "1 Minute");
            compare(Texts.duration(300), "5 Minuten");
            compare(Texts.duration(3600), "1 Stunde");
            // A duration between the steps (set from elsewhere): number and word fit together.
            compare(Texts.duration(1), "1 Sekunde");
            compare(Texts.duration(89), "1 Minute");
            compare(Texts.duration(90), "2 Minuten");
            compare(Texts.duration(100), "2 Minuten");
            compare(Texts.duration(3599), "1 Stunde");
            compare(Texts.duration(5400), "2 Stunden");
            compare(Texts.duration(7200), "2 Stunden");
            compare(Texts.percent(40, false), "40 %, lädt nicht");
            compare(Texts.softwareDate("2026-06-01"), "01.06.2026");
            compare(Texts.softwareDate("2026.11.0"), "2026.11.0");
            compare(Texts.dateAndClock(1782288576000), "24.06.2026, 10:09 Uhr");
        }

        function test_keyboard_layout_fills_every_row() {
            for (const layer of layout.layers) {
                const keys = layout.keys(layer);
                for (let row = 0; row < layout.rowCount; row++) {
                    const inRow = keys.filter(key => key.row === row);
                    verify(inRow.length > 0, layer + " row " + row);
                    verify(inRow[0].x >= Style.keyboardPaddingSide - 0.01);
                    const end = inRow[inRow.length - 1];
                    verify(end.x + end.width <= layout.width - Style.keyboardPaddingSide + 0.01);
                    for (let index = 1; index < inRow.length; index++)
                        fuzzyCompare(inRow[index].x - inRow[index - 1].x - inRow[index - 1].width, Style.keySpacing, 0.01);
                }
                compare(layout.keyAt(keys, -5, -5), keys[0], "a touch outside means the nearest key");
            }
        }
    }
}
