import QtQuick
import Frame

// One appointment: a bar in the colour of its calendar, the title with a quiet line below it and
// the time on the right with its end below. Above the first one of a day stands the day.
// `stacked` (a narrow card) puts the time below the title. `metrics` is one of the rows of
// AppointmentsLook. Anchored, not placed: in a language written from right to left the bar
// stands right and the time left.
Item {
    id: root

    required property var metrics
    // The day above the row, "" for none. `leading`: nothing stands above the day.
    property string day: ""
    property bool leading: false
    property color barColor: "transparent"
    property string title: ""
    property string line: ""
    property string value: ""
    property string valueLine: ""
    property bool stacked: false

    implicitHeight: heading.height + body.height + 2 * metrics.padding

    Item {
        id: heading

        width: parent.width
        height: root.day === "" ? 0 : dayLabel.height + (root.leading ? 0 : root.metrics.dayTop)

        Label {
            id: dayLabel

            anchors.bottom: parent.bottom
            visible: text !== ""
            width: parent.width
            elide: Text.ElideRight
            text: root.day
            textStyle: root.metrics.fontDay
            color: Style.colorTextSecondary
        }
    }

    Item {
        id: body

        readonly property real titleHeight: root.metrics.fontTitle.size * root.metrics.fontTitle.lineHeight
        readonly property real lineHeight: root.metrics.fontLine.size * root.metrics.fontLine.lineHeight
        readonly property bool twoLines: root.metrics.lines || (root.stacked && root.value !== "")

        anchors.top: heading.bottom
        anchors.topMargin: root.metrics.padding
        width: parent.width
        height: titleHeight + (twoLines ? lineHeight : 0)

        Rectangle {
            id: bar

            anchors.left: parent.left
            width: root.metrics.bar
            height: parent.height
            radius: width / 2
            color: root.barColor
        }

        Column {
            anchors.left: bar.right
            anchors.leftMargin: root.metrics.barGap
            anchors.right: root.stacked ? parent.right : times.left
            anchors.rightMargin: root.stacked || root.value === "" ? 0 : root.metrics.gap
            anchors.verticalCenter: parent.verticalCenter

            Label {
                objectName: "title"
                width: parent.width
                elide: Text.ElideRight
                text: root.title
                textStyle: root.metrics.fontTitle
            }

            Label {
                visible: text !== ""
                width: parent.width
                elide: Text.ElideRight
                text: root.stacked ? root.value : root.metrics.lines ? root.line : ""
                textStyle: root.metrics.fontLine
                color: Style.colorTextSecondary
            }
        }

        // The time keeps its room. A title that is too long gives way.
        Column {
            id: times

            visible: !root.stacked
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter

            Label {
                id: valueLabel

                anchors.right: parent.right
                visible: text !== ""
                text: root.value
                textStyle: root.metrics.fontValue
                color: root.metrics.lines ? Style.colorTextPrimary : Style.colorTextSecondary
            }

            Label {
                anchors.right: parent.right
                visible: text !== ""
                text: root.valueLine
                textStyle: root.metrics.fontLine
                color: Style.colorTextSecondary
            }
        }
    }
}
