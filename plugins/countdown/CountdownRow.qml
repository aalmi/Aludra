import QtQuick
import Frame

// One row of a list of the countdown plugin: a title, a quiet line below it (if there is one)
// and a value on the right. `stacked` (a narrow card) puts the value below the title instead.
// Where the whole of `longLine` fits, it takes the place of the line. `metrics` is one of the
// rows of CountdownLook. Anchored, not placed: in a language written from right to left the
// title stands right and the value left.
Item {
    id: root

    required property var metrics
    property string title: ""
    property string line: ""
    // The line with more in it, shown where it fits whole. Otherwise the line instead of it cut off.
    property string longLine: ""
    property string value: ""
    // The value steps back behind the title (the further entries of a card, the day of a mark).
    property bool quietValue: false
    property bool stacked: false

    implicitHeight: body.height + 2 * metrics.padding + Style.lineWidth

    Item {
        id: body

        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: root.stacked ? names.height + amount.height : Math.max(names.height, amount.height)

        Column {
            id: names

            anchors.left: parent.left
            anchors.right: root.stacked ? parent.right : amount.left
            anchors.rightMargin: root.stacked ? 0 : root.metrics.gap
            y: root.stacked ? 0 : (parent.height - height) / 2

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.title
                textStyle: root.metrics.fontTitle
            }

            Label {
                id: whole

                visible: root.longLine !== "" && implicitWidth <= parent.width
                text: root.longLine
                textStyle: root.metrics.fontLine
                color: Style.colorTextSecondary
            }

            Label {
                visible: text !== "" && !whole.visible
                width: parent.width
                elide: Text.ElideRight
                text: root.line
                textStyle: root.metrics.fontLine
                color: Style.colorTextSecondary
            }
        }

        Label {
            id: amount

            anchors.left: root.stacked ? parent.left : undefined
            anchors.right: root.stacked ? undefined : parent.right
            y: root.stacked ? names.height : (parent.height - height) / 2
            // The value keeps its room. A title that is too long gives way.
            width: Math.min(implicitWidth, parent.width)
            elide: Text.ElideRight
            text: root.value
            textStyle: root.metrics.fontValue
            color: root.quietValue ? Style.colorTextSecondary : Style.colorTextPrimary
        }
    }
}
