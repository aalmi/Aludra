import QtQuick
import Frame

// The pill with the change of the day: green for a rise, red for a fall.
// `metrics` is StocksLook.pillSmall or pillLarge.
Rectangle {
    id: root

    required property var metrics
    property string text: ""
    property bool falling: false

    width: Math.max(metrics.minWidth, label.implicitWidth + 2 * metrics.paddingHorizontal)
    height: label.height + 2 * metrics.paddingVertical
    radius: metrics.radius
    color: falling ? Style.colorDestructive : Style.colorPositive

    Label {
        id: label

        anchors.right: parent.right
        anchors.rightMargin: root.metrics.paddingHorizontal
        anchors.verticalCenter: parent.verticalCenter
        text: root.text
        textStyle: root.metrics.font
    }
}
