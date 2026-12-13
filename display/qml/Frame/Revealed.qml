import QtQuick

// Holds buttons of a large view. Like all controls they are only there after a tap: bind `shown`
// to the `controls` the frame sets. Fades in and out. While away it is not there for touches.
Item {
    id: root

    property bool shown: false

    opacity: shown ? 1 : 0
    visible: opacity > 0
    enabled: shown

    Behavior on opacity {
        NumberAnimation {
            duration: Style.durationShort
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingStandard
        }
    }
}
