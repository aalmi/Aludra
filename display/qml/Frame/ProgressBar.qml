import QtQuick

// Bar that fills from the start of the line (the left, the right in a layout from right to
// left). `value` 0 to 1. Place it at the bottom edge of its card.
Rectangle {
    property real value: 0

    x: LayoutMirroring.enabled && parent ? parent.width - width : 0
    width: parent ? parent.width * value : 0
    height: Style.progressBarHeight
    color: Style.colorProgressBar
}
