import QtQuick
import FrameTest
import Frame
import ".."

// The chart of the last 24 hours: the hours below and "Jetzt" at the end, the area and the line,
// the point of now with its price, the highest and the lowest price, few and many steps, a window
// over midnight and over a change of the clocks, and a chart without anything to draw.
Item {
    id: root

    // Wednesday, 24 June 2026, 10:04:36 in Berlin (ms), and the start of that day.
    readonly property double moment: 1782288276000
    readonly property double midnight: 1782252000000
    readonly property double hourMs: 3600000
    readonly property double dayMs: 86400000

    // A step at `hours` after midnight of that Wednesday (negative: the day before).
    function step(hours: real, price: real): var {
        return {
            "at": midnight + hours * hourMs,
            "price": price
        };
    }

    width: 600
    height: 400

    FuelLook {
        id: look
    }

    FuelWords {
        id: words
    }

    PriceChart {
        id: chart

        width: 479
        height: 260
        look: look
        words: words
        from: root.moment - root.dayMs
        until: root.moment
        caption: "Spreetank, letzte 24 Stunden"
    }

    PluginTestCase {
        name: "FuelChart"

        function part(name: string): var {
            return findChild(chart, name);
        }

        function axes(): var {
            return part("axes");
        }

        // The names of the marks below the chart that are to be seen, from left to right.
        function shownMarks(): var {
            return Array.from(axes().children).filter(child => child.objectName === "mark" && child.visible).sort((a, b) => a.x - b.x);
        }

        // No two names of marks closer than the least gap, and "Jetzt" always there.
        function marksApart() {
            const shown = shownMarks();
            verify(shown.length > 0 && shown[shown.length - 1].text === "Jetzt", shown.map(mark => mark.text));
            for (let i = 1; i < shown.length; i++)
                verify(shown[i].x - (shown[i - 1].x + shown[i - 1].width) >= Style.chartLabelMinGap - 0.01, shown[i - 1].text + " and " + shown[i].text + " keep apart");
        }

        function init() {
            failOnWarning(/.?/);
            chart.width = 479;
            chart.from = root.moment - root.dayMs;
            chart.until = root.moment;
            // Yesterday from 10:04 on, and today: high at night, low in the evening, now 1,709.
            chart.steps = [root.step((root.moment - root.dayMs - root.midnight) / root.hourMs, 1.729), root.step(-12, 1.759), root.step(-4.5, 1.689), root.step(-2, 1.809), root.step(7, 1.799), root.step(8.5, 1.749), root.step(10, 1.709)];
        }

        function test_hours_below_and_now_at_the_end() {
            const marks = axes().xTicks;
            compare(marks.map(mark => mark.text), ["18 Uhr", "0 Uhr", "6 Uhr", "Jetzt"]);
            compare(marks.map(mark => (mark.at - root.midnight) / root.hourMs), [-6, 0, 6, (root.moment - root.midnight) / root.hourMs]);
            fuzzyCompare(axes().xOf(marks[3].at), axes().plotWidth, 0.01);
            compare(shownMarks().map(mark => mark.text), ["18 Uhr", "0 Uhr", "6 Uhr", "Jetzt"]);
            marksApart();
            compare(axes().yTicks, [], "no scale of prices: the line names its highest and lowest");
            verify(texts(chart).includes("Spreetank, letzte 24 Stunden"), "the chart says what it shows");
            compare(textFaults(chart), [], "no name lies on another or outside the chart");
        }

        function test_narrow_chart_names_fewer_hours() {
            chart.width = 280;
            const marks = shownMarks().map(mark => mark.text);
            verify(marks.length < 4 && marks[marks.length - 1] === "Jetzt", marks);
            marksApart();
            compare(textFaults(chart), []);
        }

        function test_area_and_line_follow_the_steps() {
            const line = part("line");
            const area = part("area");
            compare(line.points.length, 14, "two corners per step");
            compare(area.points, line.points);
            fuzzyCompare(line.points[0].x, 0, 0.01);
            fuzzyCompare(line.points[13].x, axes().plotWidth, 0.01);
            verify(axes().yOf(1.809) >= look.chartRoomAbove - 0.5, "room for the bubble above the highest price");
        }

        function test_colours_follow_the_price() {
            const line = part("line");
            const area = part("area");
            compare(line.colors.length, line.points.length - 1, "a colour for every stretch");
            compare(line.colors[0], look.tone(1.729, 1.689, 1.809), "a step in the colour of its price");
            compare(line.colors[1], look.tone(1.759, 1.689, 1.809), "the jump in the colour of the price it jumps to");
            compare(look.tone(1.689, 1.689, 1.809), look.priceScale[0].color, "the lowest price green");
            compare(look.tone(1.809, 1.689, 1.809), look.priceScale[look.priceScale.length - 1].color, "the highest red");
            compare(part("pin").color, look.tone(1.709, 1.689, 1.809), "now in the colour of its price");
            const scale = area.scale;
            compare(scale[0].position, 0);
            compare(scale[scale.length - 1].position, 1);
            for (let i = 1; i < scale.length; i++)
                verify(scale[i].position >= scale[i - 1].position, "the scale runs down the height");
            fuzzyCompare(scale[1].position, axes().yOf(1.809) / axes().plotHeight, 0.001, "red at the height of the highest price");
            fuzzyCompare(scale[scale.length - 2].position, axes().yOf(1.689) / axes().plotHeight, 0.001, "green at the height of the lowest");
            verify(scale.every(stop => stop.color.a <= look.areaStrength + 0.001), "never stronger than the one value of the look");
            chart.steps = [root.step(-13.9, 1.759)];
            compare(part("line").colors, [look.priceScale[0].color], "one price: green, not a scale");
        }

        function test_now_is_a_pin_with_the_price() {
            const pin = part("pin");
            verify(pin.visible);
            fuzzyCompare(pin.x, axes().plotWidth, 0.01);
            fuzzyCompare(pin.y, axes().yOf(1.709), 0.01);
            verify(texts(pin).includes("1,70"));
            verify(pin.x + pin.bubbleRect.x + pin.bubbleRect.width <= axes().plotWidth + 0.01, "the bubble stays inside");
        }

        function test_highest_and_lowest_price() {
            compare(chart.high.price, 1.809);
            compare(chart.low.price, 1.689);
            const high = part("high");
            const low = part("low");
            verify(high.visible && low.visible);
            compare(high.prefix, "Hoch");
            compare(low.prefix, "Tief");
            compare(low.backing, Style.colorSurface, "the name on the area lies on a field of the surface");
            verify(high.y + high.height <= axes().yOf(1.809), "the highest price is named above its step");
            verify(low.y >= axes().yOf(1.689), "the lowest price is named below its step");
            chart.steps = [root.step(-13.9, 1.759), root.step(9, 1.689)];
            compare(chart.low, null, "the lowest price is the one of now, which the bubble names");
            compare(chart.high.price, 1.759);
        }

        function test_few_steps() {
            chart.steps = [root.step(-13.9, 1.759)];
            compare(chart.high, null, "one price has no highest and lowest");
            compare(chart.low, null);
            compare(part("line").points.length, 2);
            verify(part("pin").visible);
            compare(textFaults(chart), []);
        }

        function test_many_steps() {
            const many = [];
            for (let index = 0; index < 96; index++)
                many.push(root.step(-13.9 + index * 0.25, 1.7 + (index % 7) / 100));
            chart.steps = many;
            compare(part("line").points.length, 192);
            compare(chart.high.price, 1.76);
            compare(textFaults(chart), []);
        }

        function test_late_in_the_evening_an_hour_close_to_now_gives_way() {
            // 23:13: 18 Uhr lies five hours before the end. On the device its name ran into "Jetzt".
            const until = root.midnight + (23 * 60 + 13) * 60000;
            chart.until = until;
            chart.from = until - root.dayMs;
            chart.steps = [
                {
                    "at": chart.from,
                    "price": 1.789
                },
                {
                    "at": root.midnight + 19.5 * root.hourMs,
                    "price": 1.689
                },
                {
                    "at": root.midnight + 22 * root.hourMs,
                    "price": 1.809
                }
            ];
            // The width of the chart in landscape (beside the tiles) and in portrait, and between.
            for (const width of [280, 330, 395, 479]) {
                chart.width = width;
                marksApart();
                compare(textFaults(chart), [], "at " + width);
            }
            chart.width = 280;
            verify(!shownMarks().some(mark => mark.text === "18 Uhr"), "too close to Jetzt in the narrow chart");
        }

        function test_a_window_over_a_change_of_the_clocks() {
            // Sunday, 29 March 2026: the clocks go forward at 2 Uhr. The window has 23 hours.
            const until = new Date(2026, 2, 29, 12).getTime();
            const from = new Date(2026, 2, 28, 12).getTime();
            chart.from = from;
            chart.until = until;
            chart.steps = [
                {
                    "at": from,
                    "price": 1.8
                }
            ];
            const marks = axes().xTicks;
            const six = marks.find(mark => mark.text === "6 Uhr");
            compare(six.at, new Date(2026, 2, 29, 6).getTime());
            compare((until - six.at) / root.hourMs, 6);
            compare((six.at - from) / root.hourMs, 17);
        }

        function test_nothing_to_draw() {
            chart.steps = [];
            verify(!part("pin").visible);
            verify(!part("area").visible);
            compare(part("line").points, []);
            compare(axes().xTicks, []);
            compare(chart.high, null);
        }
    }
}
