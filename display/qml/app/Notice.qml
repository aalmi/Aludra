import QtQuick
import Frame

// A short sentence in a pill near the top, above everything else. `lasting` stays as long as it
// is set (the service does not answer). `show()` puts a sentence there for a few seconds.
// Takes no touches.
Item {
    id: root

    property string lasting: ""
    property string passing: ""
    readonly property string text: passing !== "" ? passing : lasting
    readonly property real textLimit: Math.min(Style.noticeMaxWidth, width - 2 * Style.noticeMargin) - 2 * Style.noticePaddingHorizontal

    function show(message: string) {
        passing = message;
        timer.restart();
    }

    Timer {
        id: timer

        interval: Style.timeoutNotice
        onTriggered: root.passing = ""
    }

    Item {
        id: pill

        anchors.horizontalCenter: parent.horizontalCenter
        y: Style.noticeTop
        width: label.width + 2 * Style.noticePaddingHorizontal
        height: label.height + 2 * Style.noticePaddingVertical
        visible: root.text !== ""
        opacity: visible ? 1 : 0

        // Appears softly, disappears at once.
        Behavior on opacity {
            enabled: pill.visible

            NumberAnimation {
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }

        Shadow {
            anchors.fill: parent
            radius: Style.radiusNotice
        }

        Rectangle {
            anchors.fill: parent
            radius: Style.radiusNotice
            color: Style.colorNotice
        }

        Label {
            id: label

            anchors.centerIn: parent
            width: Math.min(implicitWidth, root.textLimit)
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: root.text
            textStyle: Style.fontNotice
        }
    }
}
