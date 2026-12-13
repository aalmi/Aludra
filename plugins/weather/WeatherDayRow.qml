import QtQuick
import Frame

// One day of the forecast: name, symbol, low, a bar in the colours of the temperatures, high.
// `metrics` is WeatherLook.rowSmall (card) or rowLarge (large view). Everything is anchored, so
// that in a language written from right to left the row runs from the right, the bar from the
// low on the right to the high on the left.
Item {
    id: root

    required property WeatherLook look
    required property WeatherWords words
    required property var metrics
    // {time, code, low, high, lowC, highC} and the name to show ("Heute", "Do").
    required property var day
    required property string name
    // Lowest and highest temperature of all shown days, and the current one for the dot (NaN = no dot).
    required property real rangeLow
    required property real rangeHigh
    property real current: NaN
    readonly property real span: Math.max(1, rangeHigh - rangeLow)
    // Whether the row is mirrored: the colours of the bar then run the other way as well.
    readonly property bool mirrored: LayoutMirroring.enabled

    implicitHeight: metrics.height

    Label {
        id: nameLabel

        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        width: root.metrics.nameWidth
        // A longer name (another language: "Aujourd’hui") gets smaller instead of running into
        // the symbol.
        fontSizeMode: Text.HorizontalFit
        verticalAlignment: Text.AlignVCenter
        minimumPixelSize: root.metrics.font.size * root.look.nameShrinkMin
        text: root.name
        textStyle: root.metrics.font
    }

    WeatherIcon {
        id: icon

        anchors.left: nameLabel.right
        anchors.leftMargin: root.metrics.gap
        anchors.verticalCenter: parent.verticalCenter
        look: root.look
        size: root.metrics.icon
        code: root.day.code
    }

    Label {
        id: low

        anchors.left: icon.left
        anchors.leftMargin: root.metrics.iconCell + root.metrics.gap
        anchors.verticalCenter: parent.verticalCenter
        width: root.metrics.valueWidth
        horizontalAlignment: Text.AlignRight
        text: root.words.degrees(root.day.low)
        textStyle: root.metrics.font
        color: Style.colorTextSecondary
    }

    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        anchors.left: low.right
        anchors.leftMargin: root.metrics.gap
        anchors.right: high.left
        anchors.rightMargin: root.metrics.gap
        height: root.metrics.track
        radius: root.look.radiusTrack
        color: root.look.colorTrack

        Rectangle {
            anchors.left: parent.left
            anchors.leftMargin: parent.width * (root.day.low - root.rangeLow) / root.span
            width: parent.width * (root.day.high - root.day.low) / root.span
            height: parent.height
            radius: root.look.radiusTrack
            gradient: Gradient {
                orientation: Gradient.Horizontal

                GradientStop {
                    position: 0
                    color: root.look.temperatureColor(root.mirrored ? root.day.highC : root.day.lowC)
                }
                GradientStop {
                    position: 1
                    color: root.look.temperatureColor(root.mirrored ? root.day.lowC : root.day.highC)
                }
            }
        }

        Rectangle {
            visible: !isNaN(root.current)
            anchors.left: parent.left
            anchors.leftMargin: parent.width * Math.min(1, Math.max(0, (root.current - root.rangeLow) / root.span)) - width / 2
            anchors.verticalCenter: parent.verticalCenter
            width: root.metrics.dot + 2 * root.look.dotRing
            height: width
            radius: width / 2
            color: Style.colorTextPrimary
            border.width: root.look.dotRing
            border.color: root.look.colorDotRing
        }
    }

    Label {
        id: high

        anchors.verticalCenter: parent.verticalCenter
        anchors.right: parent.right
        width: root.metrics.valueWidth
        horizontalAlignment: Text.AlignRight
        text: root.words.degrees(root.day.high)
        textStyle: root.metrics.font
    }
}
