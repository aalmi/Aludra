pragma ComponentBehavior: Bound
import QtQuick

// The scales of a chart: quiet lines across at a few values, named to the right of the plot, and
// the marks of the axis below it (hours of a day, days of a week), named under the plot and, with
// `xLines`, drawn as quiet upright lines through it. What the chart shows goes inside (the default
// property): it lies in the plot, whose size is `plotWidth` × `plotHeight`, and is placed there
// with `xOf()` and `yOf()`. Nothing moves. It draws anew when the marks or the size change.
Item {
    id: root

    default property alias plotData: plot.data
    // The range of the axis below (any unit: ms since 1970, an index) and that of the values.
    property real xFrom: 0
    property real xTo: 1
    property real yLow: 0
    property real yHigh: 1
    // The marks below the plot, [{at, text, keep}], and the values with a line across,
    // [{value, text}]. Names of marks that would come too close to each other are left out. A mark
    // with `keep` (the end of a course, "Jetzt") wins over the others, else the earlier one.
    property var xTicks: []
    property var yTicks: []
    property bool xLines: true
    // A line along the bottom of the plot, for the chart to stand on.
    property bool groundLine: true
    // Room above the plot inside this item, for words the chart sets above its highest value.
    property real plotTop: 0
    property var labelStyle: Style.fontChartLabel
    property color labelColor: Style.colorTextSecondary
    property color lineColor: Style.colorChartGrid

    readonly property real labelHeight: labelStyle.size * labelStyle.lineHeight
    // The names of the values take the width of the widest one. Without any, the plot is as wide
    // as this item.
    readonly property real valuesWidth: valueLabels.childrenRect.width
    readonly property real plotWidth: Math.max(0, width - (valuesWidth > 0 ? valuesWidth + Style.chartLabelGap : 0))
    readonly property real plotHeight: Math.max(0, height - plotTop - (xTicks.length > 0 ? Style.chartLabelGap + labelHeight : 0))

    // Whether the name of mark `index` keeps Style.chartLabelMinGap from every name that goes
    // before it: a mark with `keep` before one without, else the earlier before the later. A name
    // that would come too close is left out.
    function clearOfOthers(index: int): bool {
        const mine = marks.itemAt(index);
        if (mine === null)
            return true;
        for (let other = 0; other < marks.count; other++) {
            const theirs = marks.itemAt(other);
            if (other === index || theirs === null)
                continue;
            const before = theirs.kept !== mine.kept ? theirs.kept : other < index;
            const apart = theirs.x >= mine.x + mine.width + Style.chartLabelMinGap || mine.x >= theirs.x + theirs.width + Style.chartLabelMinGap;
            if (before && !apart)
                return false;
        }
        return true;
    }

    // Where `at` lies across the plot. Outside the range: on its nearer edge.
    function xOf(at: real): real {
        const span = xTo - xFrom;
        return span > 0 ? Math.max(0, Math.min(1, (at - xFrom) / span)) * plotWidth : 0;
    }

    // Where `value` lies from the top of the plot. Without a range: in the middle.
    function yOf(value: real): real {
        const span = yHigh - yLow;
        return span > 0 ? plotHeight * (1 - (value - yLow) / span) : plotHeight / 2;
    }

    Item {
        id: lines

        y: root.plotTop
        width: root.plotWidth
        height: root.plotHeight

        Repeater {
            model: root.yTicks

            Rectangle {
                required property var modelData

                objectName: "across"
                y: root.yOf(modelData.value) - height / 2
                width: lines.width
                height: Style.lineWidth
                color: root.lineColor
            }
        }

        Repeater {
            model: root.xLines ? root.xTicks : []

            Rectangle {
                required property var modelData

                objectName: "upright"
                x: root.xOf(modelData.at) - width / 2
                width: Style.lineWidth
                height: lines.height
                color: root.lineColor
            }
        }

        Rectangle {
            visible: root.groundLine
            y: lines.height - height
            width: lines.width
            height: Style.lineWidth
            color: root.lineColor
        }
    }

    Item {
        id: plot

        y: root.plotTop
        width: root.plotWidth
        height: root.plotHeight
    }

    Item {
        id: valueLabels

        x: root.plotWidth + Style.chartLabelGap

        Repeater {
            model: root.yTicks

            Label {
                required property var modelData

                // Beside its line, but never above or below the plot.
                y: Math.max(0, Math.min(root.plotTop + root.plotHeight - height, root.plotTop + root.yOf(modelData.value) - height / 2))
                text: modelData.text
                textStyle: root.labelStyle
                color: root.labelColor
            }
        }
    }

    Repeater {
        id: marks

        model: root.xTicks

        Label {
            required property var modelData
            required property int index
            readonly property bool kept: modelData.keep === true

            objectName: "mark"
            // Centred below its mark, but never beyond the ends of the plot.
            x: Math.max(0, Math.min(root.plotWidth - width, root.xOf(modelData.at) - width / 2))
            y: root.plotTop + root.plotHeight + Style.chartLabelGap
            visible: root.clearOfOthers(index)
            text: modelData.text
            textStyle: root.labelStyle
            color: root.labelColor
        }
    }
}
