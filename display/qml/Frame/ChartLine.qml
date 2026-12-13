pragma ComponentBehavior: Bound
import QtQuick

// A line through points, for charts: the course of a price, a curve of values. The points are in
// the units of this item, x to the right and y downwards. Whoever uses it maps its values to them.
// Built from plain rectangles on purpose, one per stretch, not from QtQuick.Shapes: a shape drawn
// by the curve renderer once stayed away on the device (Mesa, OpenGL ES 3.0, see CornerMask),
// and rectangles are what the scene graph draws most reliably, also in software.
// Level and upright stretches (a line of steps) meet without lying on each other, so such a line
// may have a translucent colour. Slanted stretches get round ends that overlap at the corners:
// give those an opaque colour.
Item {
    id: root

    // The corners of the line: points (Qt.point) from the first to the last.
    property var points: []
    property color color: Style.colorTextPrimary
    // Optional: a colour per stretch, `colors[i]` for the one from point i to point i + 1 (a
    // course coloured by its values). Where it names none, `color`.
    property var colors: []
    property real thickness: Style.chartLineWidth
    // The stretches between the points: {x, y, from (index of the first point), length, angle,
    // upright, level}.
    readonly property var stretches: {
        const found = [];
        for (let i = 1; i < points.length; i++) {
            const from = points[i - 1];
            const to = points[i];
            const dx = to.x - from.x;
            const dy = to.y - from.y;
            if (dx === 0 && dy === 0)
                continue;
            found.push({
                "x": from.x,
                "y": from.y,
                "from": i - 1,
                "length": Math.hypot(dx, dy),
                "angle": Math.atan2(dy, dx) * 180 / Math.PI,
                "level": dy === 0,
                "upright": dx === 0
            });
        }
        return found;
    }

    Repeater {
        model: root.stretches

        Rectangle {
            id: stretch

            required property var modelData
            readonly property real half: root.thickness / 2
            // A level stretch takes the corners, an upright one fits between them. A slanted one
            // reaches half its thickness beyond both ends and is rounded there.
            readonly property real reach: modelData.upright ? -half : half
            readonly property bool slanted: !modelData.level && !modelData.upright

            x: modelData.x - reach
            y: modelData.y - half
            width: Math.max(0, modelData.length + 2 * reach)
            height: root.thickness
            radius: slanted ? half : 0
            color: root.colors[modelData.from] ?? root.color
            antialiasing: true
            transform: Rotation {
                origin.x: stretch.reach
                origin.y: stretch.half
                angle: stretch.modelData.angle
            }
        }
    }
}
