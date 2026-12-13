import QtQuick
import QtTest
import Frame

// The building blocks for plugins that came with the kit: the line of a chart, the choice among
// pills, buttons that are only there with the controls, the star, the line that names a source,
// and "Stand 10:04 Uhr".
Item {
    id: root

    // Wednesday, 24 June 2026, 10:09:36 in Berlin (the tests run in that time zone).
    readonly property double moment: 1782288576000
    property var picked: []

    width: 500
    height: 400

    ChartLine {
        id: line

        width: 200
        height: 100
        thickness: 2
    }

    Revealed {
        id: revealed

        y: 120
        width: choice.width
        height: choice.height

        PillChoice {
            id: choice

            options: [
                {
                    "value": "e5",
                    "label": "E5"
                },
                {
                    "value": "e10",
                    "label": "E10"
                },
                {
                    "value": "diesel",
                    "label": "Diesel"
                }
            ]
            value: "e10"
            pillHeight: 40
            onChosen: value => root.picked.push(value)
        }
    }

    PillChoice {
        id: wrapped

        y: 200
        width: 150
        options: choice.options
        value: "diesel"
    }

    StarMark {
        id: star

        y: 320
    }

    Credit {
        id: credit

        y: 360
        width: Math.min(implicitWidth, 200)
    }

    TestCase {
        name: "PluginBlocks"
        when: windowShown

        // Where the rectangles of the line lie in the item, each as [x, y, width, height].
        function drawn(): var {
            const found = [];
            for (const child of line.children) {
                if (child.modelData !== undefined)
                    found.push(child.mapToItem(line, 0, 0, child.width, child.height));
            }
            return found.map(box => [box.x, box.y, box.width, box.height].map(value => Math.round(value * 10) / 10));
        }

        function init() {
            root.picked = [];
            revealed.shown = false;
            line.points = [];
        }

        function test_line_of_steps_is_made_of_rectangles_that_do_not_overlap() {
            line.points = [Qt.point(0, 50), Qt.point(60, 50), Qt.point(60, 20), Qt.point(120, 20), Qt.point(120, 80)];
            tryCompare(line.stretches, "length", 4);
            wait(0);
            // Level stretches take the corners, upright ones fit between them.
            compare(drawn(), [[-1, 49, 62, 2], [59, 21, 2, 28], [59, 19, 62, 2], [119, 21, 2, 58]]);
        }

        function test_line_without_stretches_draws_nothing() {
            line.points = [Qt.point(10, 10)];
            compare(line.stretches.length, 0);
            line.points = [Qt.point(10, 10), Qt.point(10, 10), Qt.point(30, 10)];
            compare(line.stretches.length, 1, "a point given twice is no stretch");
        }

        function test_slanted_stretch_reaches_from_point_to_point_with_round_ends() {
            line.points = [Qt.point(0, 0), Qt.point(30, 40)];
            tryCompare(line.stretches, "length", 1);
            compare(line.stretches[0].length, 50);
            fuzzyCompare(line.stretches[0].angle, 53.13, 0.01);
            wait(0);
            const stretch = Array.from(line.children).find(child => child.modelData !== undefined);
            compare([stretch.width, stretch.height, stretch.radius], [52, 2, 1]);
            // The far end of the rounded bar lies on the second point.
            const end = stretch.mapToItem(line, 51, 1);
            fuzzyCompare(end.x, 30, 0.01);
            fuzzyCompare(end.y, 40, 0.01);
        }

        function test_chosen_pill_is_white_and_asks_for_nothing() {
            const chosen = findChild(choice, "choice:e10");
            const other = findChild(choice, "choice:diesel");
            compare(chosen.color, Style.colorPillSelected);
            compare(chosen.textColor, Style.colorOnPillSelected);
            compare(other.color, Style.colorButtonFill);
            compare(other.height, 40);
            revealed.shown = true;
            tryCompare(revealed, "opacity", 1);
            mouseClick(chosen);
            compare(root.picked, []);
            mouseClick(other);
            compare(root.picked, ["diesel"]);
        }

        function test_pills_run_on_into_further_rows_within_a_width() {
            tryVerify(() => wrapped.height > Style.roundButtonSize);
            verify(wrapped.childrenRect.width <= wrapped.width);
            verify(choice.height <= 40, "without a width the pills stand in one row");
        }

        function test_revealed_buttons_take_no_touch_while_away() {
            verify(!revealed.enabled);
            // A test before may have shown them: they fade out, and take no touch meanwhile.
            mouseClick(root, 20, 140);
            tryVerify(() => !revealed.visible);
            mouseClick(root, 20, 140);
            compare(root.picked, []);
            revealed.shown = true;
            verify(revealed.enabled);
            tryCompare(revealed, "opacity", 1);
            revealed.shown = false;
            tryVerify(() => !revealed.visible);
        }

        function test_star_is_the_filled_mark_of_a_favourite() {
            fuzzyCompare(star.width, Style.starMarkSize, 0.001);
            fuzzyCompare(star.height, Style.starMarkSize, 0.001);
            compare(star.color, Style.colorMark);
            verify(star.filled);
            compare(star.path, Symbols.star);
        }

        function test_credit_is_one_quiet_line_and_not_there_without_a_source() {
            credit.text = "";
            verify(!credit.visible);
            credit.text = "Daten: Beispielquelle";
            verify(credit.visible);
            verify(!credit.truncated);
            compare(credit.textStyle, Style.fontCredit);
            verify(credit.font.pixelSize >= 10, "no text of the surface is smaller than 10");
            compare(credit.color, Style.colorCredit);
            const oneLine = credit.height;
            credit.text = "Daten: eine Quelle mit einem sehr langen Namen, der nicht in die Zeile passt";
            verify(credit.truncated, "too long a line ends in dots");
            compare(credit.lineCount, 1);
            compare(credit.height, oneLine);
            credit.text = "";
        }

        function test_when_something_was_fetched() {
            compare(Texts.asOf(root.moment), "Stand 10:09 Uhr");
            compare(Texts.asOf(root.moment - 3600000 * 10), "Stand 00:09 Uhr");
        }
    }
}
