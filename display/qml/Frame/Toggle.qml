import QtQuick

// The switch of the settings. It only shows `checked`. The row it stands in does the switching.
// In a layout from right to left the knob goes to the left for "on".
Item {
    id: root

    property bool checked: false

    width: Style.switchWidth
    height: Style.switchHeight

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: root.checked ? Style.colorPositive : Style.colorSwitchOff

        Behavior on color {
            ColorAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingStandard
            }
        }
    }

    Item {
        readonly property real fromStart: Style.switchThumbInset + (root.checked ? Style.switchThumbTravel : 0)

        x: LayoutMirroring.enabled ? root.width - width - fromStart : fromStart
        y: Style.switchThumbInset
        width: Style.switchThumbSize
        height: Style.switchThumbSize

        Behavior on x {
            NumberAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }

        Shadow {
            anchors.fill: parent
            radius: width / 2
            blur: Style.shadowSwitchThumbBlur
            offsetY: Style.shadowSwitchThumbOffset
            color: Style.colorShadowSwitchThumb
        }

        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: Style.colorSwitchThumb
        }
    }
}
