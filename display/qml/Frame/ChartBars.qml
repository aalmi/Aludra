pragma ComponentBehavior: Bound
import QtQuick

// Upright bars for a short series of values, one beside the other from left to right: the rain of
// the next hour, an index over a night. Built from plain rectangles, without any movement. A value
// of zero keeps a low stub, so that the place of every value on the axis stays readable. Labels
// and lines of a limit are laid over it by whoever uses it, with `xOf`, `yOf` and `barWidth`.
Item {
    id: root

    // The series: numbers from the first to the last. What is no number or below zero counts as 0.
    property var values: []
    // The value a bar of the full height stands for. 0: the largest of the values.
    property real maximum: 0
    property color color: Style.colorTextPrimary
    // The values as they are drawn.
    readonly property var shown: Array.isArray(values) ? values.map(value => typeof value === "number" && value > 0 && isFinite(value) ? value : 0) : []
    readonly property real ceiling: maximum > 0 ? maximum : Math.max(0, ...shown)
    // Zero when the bars and the gaps between them do not fit into the width.
    readonly property real barWidth: shown.length > 0 ? Math.max(0, (width - (shown.length - 1) * Style.chartBarSpacing) / shown.length) : 0

    // The left edge of the bar of the value at `index`. Its middle is half a `barWidth` further.
    function xOf(index: int): real {
        return index * (barWidth + Style.chartBarSpacing);
    }

    // Where `value` lies on the scale of the bars, from the bottom edge (0) up to the top edge
    // (`ceiling` and above). Without a scale (no value above zero and no `maximum`): the bottom edge.
    function yOf(value: real): real {
        const share = ceiling > 0 ? Math.min(1, Math.max(0, value) / ceiling) : 0;
        return height * (1 - share);
    }

    Repeater {
        model: root.shown

        Rectangle {
            required property real modelData
            required property int index

            x: root.xOf(index)
            y: root.height - height
            width: root.barWidth
            height: Math.min(root.height, Math.max(Style.chartBarStub, root.height - root.yOf(modelData)))
            radius: Math.min(Style.chartBarRadius, width / 2, height / 2)
            color: root.color
        }
    }
}
