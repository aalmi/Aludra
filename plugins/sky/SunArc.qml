import QtQuick
import QtQuick.Shapes
import Frame

// Dotted arc of the day with the sun at its current place (`progress` 0..1 between rise and set).
Item {
    id: root

    required property SkyLook look
    property real progress: 0
    property bool sunUp: false
    readonly property real sunX: look.arcCenterX - look.arcRadiusX * Math.cos(Math.PI * progress)
    readonly property real sunY: look.horizonY - look.arcRadiusY * Math.sin(Math.PI * progress)

    height: width * look.arcHeight / look.arcWidth
    // A picture of the sky: the same in every language, never mirrored.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    Item {
        width: root.look.arcWidth
        height: root.look.arcHeight
        scale: root.width / root.look.arcWidth
        transformOrigin: Item.TopLeft

        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
                strokeColor: root.look.colorSunArc
                strokeWidth: root.look.arcStroke
                fillColor: Style.colorTransparent
                capStyle: ShapePath.RoundCap
                strokeStyle: ShapePath.DashLine
                dashPattern: [root.look.arcDash / root.look.arcStroke, root.look.arcGap / root.look.arcStroke]
                startX: root.look.arcCenterX - root.look.arcRadiusX
                startY: root.look.horizonY

                PathArc {
                    x: root.look.arcCenterX + root.look.arcRadiusX
                    y: root.look.horizonY
                    radiusX: root.look.arcRadiusX
                    radiusY: root.look.arcRadiusY
                }
            }

            ShapePath {
                strokeColor: root.look.colorHorizon
                strokeWidth: root.look.horizonStroke
                fillColor: Style.colorTransparent
                startX: root.look.horizonInset
                startY: root.look.horizonY

                PathLine {
                    x: root.look.arcWidth - root.look.horizonInset
                    y: root.look.horizonY
                }
            }
        }

        Rectangle {
            visible: root.sunUp
            x: root.sunX - radius
            y: root.sunY - radius
            width: 2 * radius
            height: 2 * radius
            radius: root.look.sunHaloRadius
            color: root.look.colorSunHalo
        }

        Rectangle {
            x: (root.sunUp ? root.sunX : root.look.arcCenterX) - radius
            y: (root.sunUp ? root.sunY : root.look.horizonY) - radius
            width: 2 * radius
            height: 2 * radius
            radius: root.sunUp ? root.look.sunRadius : root.look.sunDownRadius
            color: root.sunUp ? root.look.colorSun : root.look.colorSunArc
        }
    }
}
