pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The rain of the hour ahead as calm bars, one per step of the forecast, with the times of the
// day below: the begin and the end, and in between as often as `labelStepMs` says. `limits` adds
// quiet lines for rates with a name ("stark"), named beside the bars. Nothing moves. The bars
// change when the forecast or the minute does. Time runs from left to right in every language:
// the chart is not mirrored for a language written from right to left.
Item {
    id: root

    required property RainLook look
    required property RainModel rain
    property var axisStyle: look.fontAxis
    property real axisTop: look.axisTop
    // Whether the times stand below the bars.
    property bool withAxis: true
    // A line below the bars for them to stand on.
    property bool withBaseline: false
    // Distance of the times named between begin and end. 0: none in between.
    property int labelStepMs: 0
    // Rates that get a line across the bars and their word to the right: [{mmH, label}].
    property var limits: []

    readonly property real axisHeight: withAxis ? axisTop + axisStyle.size * axisStyle.lineHeight : 0
    readonly property real barsHeight: height - axisHeight
    // The words of the limits stand in a column of their own to the right of the bars.
    readonly property real barsWidth: width - (limits.length > 0 ? look.limitWidth + look.limitGap : 0)
    // The times below the bars: {index (of the bar it begins with, one past the last: the end), ms}.
    // The last one before the end keeps a label's distance from it.
    readonly property var marks: {
        const count = rain.bars.length;
        const found = [];
        // At least one bar per label, whatever the step is: the loop has to end.
        const every = labelStepMs > 0 ? Math.max(1, Math.round(labelStepMs / rain.stepMs) || 1) : Math.max(1, count);
        for (let index = 0; count > 0 && (index === 0 || index <= count - every); index += every)
            found.push({
                "index": index,
                "ms": rain.bars[index].startMs
            });
        return count > 0 ? found.concat([
            {
                "index": count,
                "ms": rain.endMs
            }
        ]) : found;
    }

    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    Repeater {
        model: root.limits

        Item {
            id: limit

            required property var modelData
            readonly property real at: root.barsHeight * (1 - root.rain.share(modelData.mmH))

            Rectangle {
                y: limit.at
                width: root.barsWidth
                height: Style.lineWidth
                color: root.look.colorAxis
            }

            Label {
                x: root.width - width
                y: limit.at - height / 2
                text: limit.modelData.label
                textStyle: root.axisStyle
                color: Style.colorTextSecondary
            }
        }
    }

    ChartBars {
        id: bars

        objectName: "bars"
        width: root.barsWidth
        height: root.barsHeight
        values: root.rain.heights
        maximum: 1
        // A dry hour stays quiet.
        color: root.rain.expectsRain ? Style.colorTextPrimary : Style.colorTextSecondary
    }

    Rectangle {
        visible: root.withBaseline
        y: bars.height
        width: bars.width
        height: Style.lineWidth
        color: root.look.colorAxis
    }

    Repeater {
        model: root.withAxis ? root.marks : []

        Label {
            required property var modelData
            readonly property bool last: modelData.index === root.rain.bars.length
            readonly property real at: bars.xOf(modelData.index)

            // The first begins at the left edge, the last ends at the right one.
            x: modelData.index === 0 ? 0 : last ? bars.width - width : at - width / 2
            y: root.barsHeight + root.axisTop
            text: Texts.clockTime(modelData.ms)
            textStyle: root.axisStyle
            color: Style.colorTextSecondary
        }
    }
}
