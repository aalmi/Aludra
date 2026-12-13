import QtQuick
import QtQuick.Shapes
import Frame

// How long the pairing code is valid still: a thin ring that
// empties clockwise towards the top, then "Gültig noch 1:45" in digits of equal width, so the line
// keeps its width. Red in the last seconds. Draws only what it is given (`leftMs`). The steps
// come from PairingDialog.
Row {
    id: root

    property real leftMs: 0
    // Whole seconds begun, as iOS counts: 1:45 until 1:44 is reached. Taken from whole ms and
    // never above the lifetime: the end and the moment it is measured from are large numbers, and
    // their difference may come out a hair above 120000, which would show 2:01.
    readonly property int seconds: Math.ceil(Math.min(Math.round(leftMs), Style.pairingCodeLifetimeMs) / 1000)
    readonly property bool ending: seconds <= Style.countdownEndingS
    readonly property real fraction: Math.max(0, Math.min(1, leftMs / Style.pairingCodeLifetimeMs))
    readonly property color tint: ending ? Style.colorDestructive : Style.colorTextSecondary
    readonly property alias label: label
    readonly property alias arc: arc

    spacing: Style.countdownGap

    component Tint: ColorAnimation {
        duration: Style.durationCalm
    }

    Shape {
        id: ring

        readonly property real r: (Style.countdownRingSize - Style.countdownRingStroke) / 2
        readonly property real centre: Style.countdownRingSize / 2

        anchors.verticalCenter: parent.verticalCenter
        width: Style.countdownRingSize
        height: Style.countdownRingSize
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: Style.colorCountdownTrack
            strokeWidth: Style.countdownRingStroke
            fillColor: Style.colorTransparent

            PathAngleArc {
                centerX: ring.centre
                centerY: ring.centre
                radiusX: ring.r
                radiusY: ring.r
                sweepAngle: 360
            }
        }

        ShapePath {
            strokeColor: root.tint
            strokeWidth: Style.countdownRingStroke
            fillColor: Style.colorTransparent
            capStyle: ShapePath.RoundCap

            Behavior on strokeColor {
                Tint {}
            }

            PathAngleArc {
                id: arc

                centerX: ring.centre
                centerY: ring.centre
                radiusX: ring.r
                radiusY: ring.r
                // What is left ends at the top. Its start moves on clockwise.
                startAngle: -90 + 360 * (1 - root.fraction)
                sweepAngle: 360 * root.fraction
            }
        }
    }

    Label {
        id: label

        objectName: "countdown"
        anchors.verticalCenter: parent.verticalCenter
        text: Texts.validFor(root.seconds)
        textStyle: Style.fontDialogCountdown
        color: root.tint

        Behavior on color {
            Tint {}
        }
    }
}
