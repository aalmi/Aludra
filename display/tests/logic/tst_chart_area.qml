import QtQuick
import QtTest
import Frame

// The area under a line of steps (ChartArea, one colour or a scale over the height), a line with a
// colour per stretch (ChartLine), and the point of now with its bubble (ChartPin):
// covers above the line that leave no seam, nothing without a line, and a bubble that stays
// inside the chart with its tip on the dot.
Item {
    id: root

    width: 400
    height: 300

    ChartArea {
        id: area

        width: 200
        height: 100
    }

    ChartLine {
        id: line

        x: 220
        width: 100
        height: 50
    }

    Item {
        id: plot

        y: 120
        width: 200
        height: 100

        ChartPin {
            id: pin

            Text {
                id: value

                anchors.verticalCenter: parent.verticalCenter
                text: "1,709"
            }
        }
    }

    TestCase {
        name: "ChartArea"
        when: windowShown

        function init() {
            failOnWarning(/.?/);
        }

        function test_covers_lie_above_the_line_and_overlap() {
            // Steps: 0 to 50 at 40, 50 to 120 at 70, then up to 20 until 160.
            area.points = [Qt.point(0, 40), Qt.point(50, 40), Qt.point(50, 70), Qt.point(120, 70), Qt.point(120, 20), Qt.point(160, 20)];
            verify(area.visible);
            const covers = area.covers;
            compare(covers.length, 5, "left of the line, three steps, right of the line");
            const overlap = Style.chartAreaOverlap;
            compare(covers[1], {
                "x": -overlap,
                "width": 50 + 2 * overlap,
                "height": 40
            });
            compare(covers[2].height, 70);
            compare(covers[3].height, 20);
            verify(covers[1].x + covers[1].width > covers[2].x, "two steps overlap, so no seam shows");
            compare(covers[4].x, 160 - overlap);
            compare(covers[4].height, area.height, "right of the line nothing is filled");
            verify(overlap <= Style.chartAreaLineWidth / 2, "the line hides the overlap");
        }

        function test_a_scale_over_the_height_is_drawn_in_opaque_bands() {
            area.points = [Qt.point(0, 40), Qt.point(200, 40)];
            compare(area.bands.length, 1, "one colour: one band from strong to nothing");
            area.scale = [
                {
                    "position": 0,
                    "color": Qt.rgba(1, 0, 0, 0.5)
                },
                {
                    "position": 0.5,
                    "color": Qt.rgba(1, 1, 0, 0.4)
                },
                {
                    "position": 1,
                    "color": Qt.rgba(0, 1, 0, 0)
                }
            ];
            compare(area.bands.length, 2);
            compare(area.bands[1].from, 0.5);
            compare(area.bands[1].to, 1);
            const mixed = area.mixed(Qt.rgba(1, 0, 0, 1), 0.5);
            compare(mixed.a, 1, "bands are opaque, so where they overlap no line shows");
            fuzzyCompare(mixed.r, (area.backing.r + 1) / 2, 0.01);
            compare(area.mixed(Qt.rgba(0, 1, 0, 1), 0), area.backing, "nothing of a colour is the surface");
            area.scale = [];
        }

        function test_line_takes_a_colour_per_stretch() {
            line.points = [Qt.point(0, 10), Qt.point(50, 10), Qt.point(50, 30), Qt.point(100, 30)];
            line.colors = ["#ff0000", "#00ff00"];
            const stretches = Array.from(line.children).filter(child => child.modelData !== undefined);
            compare(stretches.length, 3);
            compare(stretches[0].color, Qt.color("#ff0000"));
            compare(stretches[1].color, Qt.color("#00ff00"));
            compare(stretches[2].color, line.color, "where no colour is named, the colour of the line");
        }

        function test_without_a_line_nothing_is_filled() {
            area.points = [];
            verify(!area.visible);
            compare(area.covers, []);
            area.points = [Qt.point(10, 10)];
            verify(!area.visible);
        }

        function test_bubble_stays_inside_with_its_tip_on_the_dot() {
            pin.x = 100;
            pin.y = 60;
            const middle = pin.bubbleRect;
            fuzzyCompare(middle.x + middle.width / 2, 0, 0.01, "in the middle above the dot");
            verify(middle.y + middle.height <= -Style.chartPinBubbleGap + 0.01);
            verify(middle.width >= value.width + 2 * Style.chartPinBubblePadding - 0.01);
            pin.x = 198;
            verify(pin.x + pin.bubbleRect.x + pin.bubbleRect.width <= plot.width + 0.01, "not beyond the right end");
            pin.x = 2;
            verify(pin.x + pin.bubbleRect.x >= -0.01, "not beyond the left end");
            compare(findChild(pin, "pinDot").x, -Style.chartPinDot / 2);
        }
    }
}
