pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The night from dusk to dawn as quiet bars over one axis of time: when it is dark, when the moon
// is up, and when to look for what the night announces. A thin line marks the present moment
// while it lies in the night. Nothing moves. The line shifts with the minute.
Item {
    id: root

    required property NightskyLook look
    required property NightskyWords words
    required property NightskyModel sky

    readonly property var night: sky.night
    readonly property real beginsMs: night?.beginsMs ?? NaN
    readonly property real endsMs: night?.endsMs ?? NaN
    readonly property real trackWidth: width - look.timelineLabelWidth
    // The rows: {label, spans: [{fromMs, untilMs}], strong (what the night announces)}.
    readonly property var rows: {
        if (night === null)
            return [];
        const found = [row(words.dark, [
                {
                    "fromMs": night.darkFromMs,
                    "untilMs": night.darkUntilMs
                }
            ], false)];
        if (night.moonUp.length > 0)
            found.push(row(words.moonLabel(night.moonPercent), night.moonUp, false));
        return found.concat(sky.events.map(event => row(words.shortName(event), [event], true)));
    }
    readonly property real rowsHeight: rows.length * look.timelineRowHeight
    readonly property bool nowInside: sky.nowMs > beginsMs && sky.nowMs < endsMs

    function row(label: string, spans: var, strong: bool): var {
        return {
            "label": label,
            "spans": spans,
            "strong": strong
        };
    }

    // Where a moment lies on the tracks, kept within them.
    function xOf(ms: real): real {
        const share = (ms - beginsMs) / (endsMs - beginsMs);
        return look.timelineLabelWidth + trackWidth * Math.max(0, Math.min(1, share));
    }

    // A chart along the time of the night: it runs from left to right in every language.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true
    implicitHeight: rows.length === 0 ? 0 : rowsHeight + look.axisTop + look.fontTimeline.size * look.fontTimeline.lineHeight

    Repeater {
        model: root.rows

        Item {
            id: line

            required property var modelData
            required property int index

            y: index * root.look.timelineRowHeight
            width: root.width
            height: root.look.timelineRowHeight

            Label {
                anchors.verticalCenter: parent.verticalCenter
                width: root.look.timelineLabelWidth - root.look.axisTop
                elide: Text.ElideRight
                text: line.modelData.label
                textStyle: root.look.fontTimeline
                color: line.modelData.strong ? Style.colorTextPrimary : Style.colorTextSecondary
            }

            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                x: root.look.timelineLabelWidth
                width: root.trackWidth
                height: root.look.trackHeight
                radius: height / 2
                color: root.look.colorTrack
            }

            Repeater {
                model: line.modelData.spans

                Rectangle {
                    required property var modelData

                    objectName: "span"
                    // Not anchored to the parent: a delegate of the Repeater has none yet while
                    // its bindings are first evaluated.
                    y: (line.height - height) / 2
                    x: root.xOf(modelData.fromMs)
                    width: Math.max(height, root.xOf(modelData.untilMs) - x)
                    height: root.look.trackHeight
                    radius: height / 2
                    color: line.modelData.strong ? root.look.colorSpanStrong : root.look.colorSpan
                }
            }
        }
    }

    Rectangle {
        objectName: "now"
        visible: root.nowInside
        x: root.xOf(root.sky.nowMs) - width / 2
        width: root.look.nowWidth
        height: root.rowsHeight
        color: root.look.colorNow
    }

    Label {
        visible: root.rows.length > 0
        x: root.look.timelineLabelWidth
        y: root.rowsHeight + root.look.axisTop
        text: root.words.edge("sunsetAt", root.beginsMs, !isNaN(root.night?.sunsetMs ?? NaN))
        textStyle: root.look.fontTimeline
        color: Style.colorTextSecondary
    }

    Label {
        visible: root.rows.length > 0
        x: root.width - width
        y: root.rowsHeight + root.look.axisTop
        text: root.words.edge("sunriseAt", root.endsMs, !isNaN(root.night?.sunriseMs ?? NaN))
        textStyle: root.look.fontTimeline
        color: Style.colorTextSecondary
    }
}
