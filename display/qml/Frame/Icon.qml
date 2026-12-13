import QtQuick
import QtQuick.Shapes

// A line drawing from a path (see Symbols), shown so that its longer side is `size`. The path is
// drawn on an area of 24 x 24 unless `viewWidth` and `viewHeight` say otherwise.
Item {
    id: root

    property string path: ""
    property real size: Style.iconViewBox
    property real viewWidth: Style.iconViewBox
    property real viewHeight: Style.iconViewBox
    property color color: Style.colorTextPrimary
    property real strokeWidth: Style.iconStrokeWidth
    // Closed parts of the path are filled with the colour as well.
    property bool filled: false
    // Drawn mirrored left to right: a symbol that points along the line (back, on, a chevron)
    // in a layout that runs from right to left.
    property bool mirrored: false
    readonly property real factor: size / Math.max(viewWidth, viewHeight)

    width: viewWidth * factor
    height: viewHeight * factor
    transform: Scale {
        xScale: root.mirrored ? -1 : 1
        origin.x: root.width / 2
    }

    Shape {
        width: root.viewWidth
        height: root.viewHeight
        scale: root.factor
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            fillColor: root.filled ? root.color : Style.colorTransparent
            strokeColor: root.color
            strokeWidth: root.strokeWidth
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin

            PathSvg {
                path: root.path
            }
        }
    }
}
