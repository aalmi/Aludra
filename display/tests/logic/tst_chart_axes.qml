import QtQuick
import QtTest
import Frame

// The scales of a chart (ChartAxes): the room the names take from the plot, where values and
// marks lie, names that never leave the chart, and a chart without any marks.
Item {
    id: root

    width: 400
    height: 300

    ChartAxes {
        id: axes

        width: 300
        height: 200
        xFrom: 0
        xTo: 24
        yLow: 1.6
        yHigh: 1.9

        Rectangle {
            id: inside

            objectName: "inside"
            width: 10
            height: 10
        }
    }

    TestCase {
        name: "ChartAxes"
        when: windowShown

        // The visible parts below `item` whose objectName is `name`.
        function parts(item: Item, name: string): var {
            let found = item.objectName === name && item.visible ? [item] : [];
            for (const child of item.children)
                found = found.concat(parts(child, name));
            return found;
        }

        function labels(item: var): var {
            let found = item.text !== undefined && item.visible ? [item] : [];
            for (const child of item.children)
                found = found.concat(labels(child));
            return found;
        }

        function init() {
            failOnWarning(/.?/);
            axes.xTicks = [];
            axes.yTicks = [];
            axes.xLines = true;
            axes.plotTop = 0;
        }

        function test_without_marks_the_plot_is_the_whole_chart() {
            compare(axes.plotWidth, 300);
            compare(axes.plotHeight, 200);
            compare(labels(axes), []);
            compare(axes.xOf(12), 150);
            compare(axes.yOf(1.75), 100);
            compare(inside.parent.width, 300, "what the chart shows lies in the plot");
        }

        function test_names_take_their_room_beside_and_below_the_plot() {
            axes.yTicks = [
                {
                    "value": 1.7,
                    "text": "1,70"
                },
                {
                    "value": 1.8,
                    "text": "1,80"
                }
            ];
            axes.xTicks = [0, 12, 24].map(hour => ({
                        "at": hour,
                        "text": hour + " Uhr"
                    }));
            axes.plotTop = 20;
            const names = labels(axes);
            const widest = Math.max(...names.filter(label => label.text.startsWith("1,")).map(label => label.width));
            verify(widest > 0);
            fuzzyCompare(axes.plotWidth, 300 - widest - Style.chartLabelGap, 0.01);
            fuzzyCompare(axes.plotHeight, 200 - 20 - Style.chartLabelGap - Style.fontChartLabel.size * Style.fontChartLabel.lineHeight, 0.01);
            compare(parts(axes, "across").length, 2);
            compare(parts(axes, "upright").length, 3);
            const across = parts(axes, "across")[1];
            fuzzyCompare(across.y + across.height / 2, axes.yOf(1.8), 0.01);
            for (const label of names) {
                const box = label.mapToItem(axes, 0, 0);
                verify(box.x >= 0 && box.x + label.width <= axes.width + 0.01, label.text + " stays inside across");
                verify(box.y >= 0 && box.y + label.height <= axes.height + 0.01, label.text + " stays inside up and down");
            }
            const first = names.find(label => label.text === "0 Uhr");
            compare(first.x, 0, "the first mark begins at the left edge");
            const last = names.find(label => label.text === "24 Uhr");
            fuzzyCompare(last.x + last.width, axes.plotWidth, 0.01);
            const noon = names.find(label => label.text === "12 Uhr");
            fuzzyCompare(noon.x + noon.width / 2, axes.xOf(12), 0.01);
            compare(inside.parent.y, 20, "the plot begins below the room above it");
        }

        function test_names_too_close_give_way_to_a_kept_one() {
            axes.xTicks = [
                {
                    "at": 0,
                    "text": "0 Uhr"
                },
                {
                    "at": 21,
                    "text": "18 Uhr"
                },
                {
                    "at": 24,
                    "text": "Jetzt",
                    "keep": true
                }
            ];
            const shown = () => labels(axes).filter(label => label.visible).map(label => label.text);
            compare(shown(), ["0 Uhr", "Jetzt"], "the mark close to the kept one is left out");
            axes.xTicks = axes.xTicks.map(mark => Object.assign({}, mark, {
                    "keep": false
                }));
            compare(shown(), ["0 Uhr", "18 Uhr"], "without a kept one the earlier wins");
            axes.xTicks[1].at = 12;
            axes.xTicks = axes.xTicks.slice();
            compare(shown(), ["0 Uhr", "18 Uhr", "Jetzt"], "apart enough, all are named");
        }

        function test_values_and_marks_outside_the_range() {
            compare(axes.xOf(-5), 0);
            compare(axes.xOf(30), axes.plotWidth);
            compare(axes.yOf(1.9), 0);
            compare(axes.yOf(1.6), axes.plotHeight);
            axes.yTicks = [
                {
                    "value": 2.5,
                    "text": "2,50"
                }
            ];
            const name = labels(axes)[0];
            compare(name.y, 0, "the name of a value above the range stays at the top");
            axes.xLines = false;
            axes.xTicks = [
                {
                    "at": 12,
                    "text": "12"
                }
            ];
            compare(parts(axes, "upright").length, 0);
        }

        function test_without_a_range() {
            axes.yHigh = axes.yLow;
            compare(axes.yOf(1.7), axes.plotHeight / 2);
            axes.xTo = axes.xFrom;
            compare(axes.xOf(3), 0);
            axes.yHigh = 1.9;
            axes.xTo = 24;
        }
    }
}
