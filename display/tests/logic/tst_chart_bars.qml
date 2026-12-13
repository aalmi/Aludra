import QtQuick
import QtTest
import Frame

// The bars of a chart (ChartBars): how they share the width, what they scale to, the stub of a
// value of zero, and series that hold nothing usable.
Item {
    id: root

    width: 400
    height: 200

    ChartBars {
        id: bars

        width: 100
        height: 50
    }

    TestCase {
        name: "ChartBars"
        when: windowShown

        // The rectangles a repeater put below `part`, each as [x, y, width, height].
        function drawn(part: Item): var {
            const found = Array.from(part.children).filter(child => child.modelData !== undefined);
            return found.map(box => [box.x, box.y, box.width, box.height].map(value => Math.round(value * 100) / 100));
        }

        function init() {
            failOnWarning(/.?/);
            bars.values = [];
            bars.maximum = 0;
        }

        function test_bars_share_the_width_and_scale_to_the_largest_value() {
            bars.values = [0, 1, 2, 4];
            compare(bars.barWidth, 23.5);
            compare(bars.ceiling, 4);
            // A value of zero keeps its stub at the bottom.
            compare(drawn(bars), [[0, 48, 23.5, 2], [25.5, 37.5, 23.5, 12.5], [51, 25, 23.5, 25], [76.5, 0, 23.5, 50]]);
            compare(bars.xOf(2), 51);
            compare(bars.yOf(2), 25);
            compare(bars.yOf(0), 50);
        }

        function test_bars_follow_a_given_maximum_and_never_leave_the_item() {
            bars.values = [1, 4];
            bars.maximum = 8;
            compare(drawn(bars).map(box => box[3]), [6.25, 25]);
            compare(bars.yOf(8), 0);
            bars.maximum = 2;
            compare(drawn(bars).map(box => box[3]), [25, 50]);
            compare(bars.yOf(4), 0, "a value above the maximum lies on the top edge");
            compare(bars.yOf(-1), 50);
        }

        function test_bars_without_usable_values() {
            compare(drawn(bars), []);
            compare(bars.barWidth, 0);
            compare(bars.yOf(1), 50, "without a scale every value lies on the bottom edge");
            bars.values = [NaN, -3, "7", null, Infinity, 2];
            compare(bars.shown, [0, 0, 0, 0, 0, 2]);
            bars.values = [0, 0, 0];
            compare(drawn(bars).map(box => box[3]), [2, 2, 2]);
            for (const useless of [null, undefined, "12", 5,
                {}
            ]) {
                bars.values = useless;
                compare(bars.shown, []);
            }
            bars.values = Array(80).fill(1);
            compare(bars.barWidth, 0, "more bars than fit are not drawn over each other");
        }
    }
}
