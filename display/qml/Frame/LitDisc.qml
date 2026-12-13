import QtQuick
import QtQuick.Shapes

// A sphere lit from one direction, drawn flat in two colours: a dark circle with the lit part as
// the shape a phase has. What `Sphere` shows where shaders do not draw or its map has not loaded.
// The item is as wide as high.
Shape {
    id: root

    // Towards the light: x right, y up, z towards the viewer (any length).
    property vector3d lightDirection: Qt.vector3d(0, 0, 1)
    property color colorLit: Style.colorSphereLit
    property color colorDark: Style.colorSphereDark
    readonly property vector3d towards: lightDirection.normalized()
    readonly property real r: width / 2
    // From where the light falls in the plane of the picture (y downwards). Light straight from
    // the front or from behind has no side (what is left of one is the noise of the sines). It
    // counts as light from the left.
    readonly property real inPlane: Math.hypot(towards.x, towards.y)
    readonly property real leastInPlane: 1e-6
    readonly property real sideX: inPlane > leastInPlane ? towards.x / inPlane : -1
    readonly property real sideY: inPlane > leastInPlane ? -towards.y / inPlane : 0
    // The lit rim runs from one horn to the other on the side of the light, clockwise if that
    // side is the right one. The border between light and dark closes the shape as half an
    // ellipse, bulging into the dark half when more than half of the disc is lit.
    readonly property bool clockwise: sideX >= 0
    readonly property real turnSign: clockwise ? 1 : -1
    readonly property bool gibbous: towards.z > 0
    readonly property real terminator: Math.max(0.01, r * Math.abs(towards.z))
    readonly property real hornX: r + turnSign * r * sideY
    readonly property real hornY: r - turnSign * r * sideX
    readonly property real terminatorAngle: Math.atan2(turnSign * sideY, turnSign * sideX) * 180 / Math.PI

    preferredRendererType: Shape.CurveRenderer

    ShapePath {
        strokeColor: Style.colorTransparent
        fillColor: root.colorDark

        PathAngleArc {
            centerX: root.r
            centerY: root.r
            radiusX: root.r
            radiusY: root.r
            sweepAngle: 360
        }
    }

    ShapePath {
        strokeColor: Style.colorTransparent
        fillColor: root.colorLit

        PathSvg {
            path: "M" + root.hornX + " " + root.hornY + "A" + root.r + " " + root.r + " 0 0 " + (root.clockwise ? 1 : 0) + " " + (2 * root.r - root.hornX) + " " + (2 * root.r - root.hornY) + "A" + root.terminator + " " + root.r + " " + root.terminatorAngle + " 0 " + (root.gibbous === root.clockwise ? 1 : 0) + " " + root.hornX + " " + root.hornY + "Z"
        }
    }
}
