import QtQuick

// The point of now on a chart: a white dot with a soft glow in `color`, and above it a small bubble
// in that colour that holds what the plugin puts in (the value there, in dark text, centred
// with `anchors.verticalCenter: parent.verticalCenter`). The item lies
// with its origin on the point. The bubble stays within `leftBound` and `rightBound` (in the units of the
// parent), with its tip over the dot. Nothing moves.
Item {
    id: root

    default property alias content: holder.data
    property color color: Style.colorPositive
    // How far the bubble may reach to either side, in the units of the parent.
    property real leftBound: 0
    property real rightBound: parent ? parent.width : 0
    // The bubble as drawn, in the units of this item (for keeping other names clear of it).
    readonly property rect bubbleRect: Qt.rect(bubble.x, bubble.y, bubble.width, bubble.height)

    width: 0
    height: 0

    Rectangle {
        x: -width / 2
        y: -height / 2
        width: Style.chartPinGlowOuter
        height: width
        radius: width / 2
        color: Qt.alpha(root.color, Style.chartPinGlowOuterStrength)
    }

    Rectangle {
        x: -width / 2
        y: -height / 2
        width: Style.chartPinGlowInner
        height: width
        radius: width / 2
        color: Qt.alpha(root.color, Style.chartPinGlowInnerStrength)
    }

    Rectangle {
        objectName: "pinDot"
        x: -width / 2
        y: -height / 2
        width: Style.chartPinDot
        height: width
        radius: width / 2
        color: Style.colorTextPrimary
    }

    Rectangle {
        // The tip of the bubble: a turned square, its upper half hidden behind the bubble. Above
        // the dot, or as close to it as the rounded corners of a bubble at an edge allow.
        x: Math.max(bubble.x + bubble.radius, Math.min(bubble.x + bubble.width - bubble.radius - width, -width / 2))
        y: bubble.y + bubble.height - height / 2
        width: Style.chartPinTip
        height: width
        rotation: 45
        color: root.color
    }

    Rectangle {
        id: bubble

        objectName: "pinBubble"
        x: Math.max(root.leftBound - root.x, Math.min(root.rightBound - root.x - width, -width / 2))
        y: -Style.chartPinBubbleGap - height
        width: holder.childrenRect.width + 2 * Style.chartPinBubblePadding
        height: Math.max(Style.chartPinBubbleHeight, holder.childrenRect.height)
        radius: Style.chartPinBubbleRadius
        color: root.color

        Item {
            id: holder

            x: Style.chartPinBubblePadding
            width: childrenRect.width
            height: parent.height
        }
    }
}
