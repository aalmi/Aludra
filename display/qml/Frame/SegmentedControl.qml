pragma ComponentBehavior: Bound
import QtQuick

// A choice between a few words next to each other. A thumb lies behind the chosen one.
// `options` is a list of {value, label}. In a layout from right to left the first stands right.
Rectangle {
    id: root

    property var options: []
    property var value: null
    readonly property int chosenIndex: options.findIndex(option => option.value === root.value)
    property real widest: 0
    readonly property real cellWidth: Math.max(Style.segmentMinWidth, widest + 2 * Style.segmentItemPadding)

    signal chosen(value: var)

    // Where cell `index` begins, counted from the left edge.
    function cellX(index: int): real {
        const along = Style.segmentPadding + index * cellWidth;
        return LayoutMirroring.enabled ? width - along - cellWidth : along;
    }

    // Width of the label of every option. The widest decides the width of all.
    property var labelWidths: ({})

    function note(index: int, labelWidth: real) {
        labelWidths = Object.assign({}, labelWidths, {
            [index]: labelWidth
        });
        widest = Math.max(...options.map((option, position) => labelWidths[position] ?? 0));
    }

    width: options.length * cellWidth + 2 * Style.segmentPadding
    height: Style.segmentHeight + 2 * Style.segmentPadding
    radius: Style.radiusSegment
    color: Style.colorCardBackground

    Rectangle {
        x: root.cellX(Math.max(0, root.chosenIndex))
        y: Style.segmentPadding
        width: root.cellWidth
        height: Style.segmentHeight
        radius: Style.radiusSegmentThumb
        visible: root.chosenIndex >= 0
        color: Style.colorSegmentThumb

        Behavior on x {
            NumberAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }
    }

    Repeater {
        model: root.options

        Item {
            id: cell

            required property var modelData
            required property int index
            readonly property bool current: index === root.chosenIndex
            readonly property real labelWidth: wide.implicitWidth

            x: root.cellX(index)
            y: Style.segmentPadding
            width: root.cellWidth
            height: Style.segmentHeight
            opacity: touch.held ? Style.opacitySegmentPressed : 1
            onLabelWidthChanged: root.note(index, labelWidth)
            Component.onCompleted: root.note(index, labelWidth)

            Label {
                anchors.centerIn: parent
                text: cell.modelData.label
                textStyle: cell.current ? Style.fontSegmentSelected : Style.fontSegment
                tabularDigits: false
            }

            // The wider of the two weights decides the width, so nothing moves on a change.
            Label {
                id: wide

                visible: false
                text: cell.modelData.label
                textStyle: Style.fontSegmentSelected
                tabularDigits: false
            }

            TouchArea {
                id: touch

                anchors.fill: parent
                anchors.topMargin: -Style.controlHitOutset
                anchors.bottomMargin: -Style.controlHitOutset
                onTapped: root.chosen(cell.modelData.value)
            }
        }
    }
}
