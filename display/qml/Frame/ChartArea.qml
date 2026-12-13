pragma ComponentBehavior: Bound
import QtQuick

// The area under a line of steps (the points of a ChartLine whose stretches are level or upright),
// filled softly: with one `color`, strong at the top of the item and fading to nothing at the
// bottom, or with `scale`, a fixed scale of colours over the height ([{position, color}], 0 the
// top, 1 the bottom, the colours with their own strength), which the line cuts out (a course
// coloured by its values: warm where the values are high).
// Built from rectangles like ChartLine: the gradient over the whole item as opaque bands mixed
// with the colour of the surface below the chart (`backing`), and above the line covers in that
// colour. Neighbours overlap by Style.chartAreaOverlap, less than half a line, so no seam shows
// where two steps or two bands meet. What lies under the area in the same item is covered as
// well, so the area comes first among the parts of a chart.
Item {
    id: root

    // The corners of the line, as for ChartLine: points (Qt.point) from the first to the last.
    property var points: []
    property color color: Style.colorTextPrimary
    property var scale: []
    property color backing: Style.colorSurface
    // The strength of `color` at the top. It fades to nothing at the bottom.
    property real strength: Style.chartAreaStrength
    // The bands of the gradient over the height: [{from, to, top, bottom}] in parts of the height.
    readonly property var bands: {
        const stops = scale.length > 1 ? scale : [
            {
                "position": 0,
                "color": Qt.alpha(color, strength)
            },
            {
                "position": 1,
                "color": Qt.alpha(color, 0)
            }
        ];
        const found = [];
        for (let i = 1; i < stops.length; i++)
            found.push({
                "from": stops[i - 1].position,
                "to": stops[i].position,
                "top": stops[i - 1].color,
                "bottom": stops[i].color
            });
        return found;
    }
    // The level stretches: {x, width, y}, widened by the overlap.
    readonly property var steps: {
        const found = [];
        const overlap = Style.chartAreaOverlap;
        for (let i = 1; i < points.length; i++) {
            const from = points[i - 1];
            const to = points[i];
            if (from.y === to.y && to.x > from.x)
                found.push({
                    "x": from.x - overlap,
                    "width": to.x - from.x + 2 * overlap,
                    "y": Math.max(0, from.y)
                });
        }
        return found;
    }
    // The parts above the line: the steps and what lies left and right of the line.
    readonly property var covers: {
        if (points.length < 2)
            return [];
        const overlap = Style.chartAreaOverlap;
        const last = points[points.length - 1];
        return [
            {
                "x": -overlap,
                "width": points[0].x + 2 * overlap,
                "height": height
            }
        ].concat(steps.map(step => ({
                    "x": step.x,
                    "width": step.width,
                    "height": step.y
                }))).concat([
            {
                "x": last.x - overlap,
                "width": width - last.x + 2 * overlap,
                "height": height
            }
        ]);
    }

    // `tone` over the backing with this share, as one opaque colour: bands that overlap at their
    // edges then show no brighter seam.
    function mixed(tone: color, share: real): color {
        return Qt.rgba(backing.r + (tone.r - backing.r) * share, backing.g + (tone.g - backing.g) * share, backing.b + (tone.b - backing.b) * share, 1);
    }

    clip: true
    visible: points.length >= 2

    Repeater {
        model: root.bands

        Rectangle {
            id: band

            required property var modelData

            // Opaque and overlapping a little, so that two bands meet without a line.
            y: modelData.from * root.height - (modelData.from > 0 ? Style.chartAreaOverlap : 0)
            width: root.width
            height: (modelData.to - modelData.from) * root.height + (modelData.from > 0 ? Style.chartAreaOverlap : 0)
            gradient: Gradient {
                GradientStop {
                    position: 0
                    color: root.mixed(band.modelData.top, band.modelData.top.a)
                }
                GradientStop {
                    position: 1
                    color: root.mixed(band.modelData.bottom, band.modelData.bottom.a)
                }
            }
        }
    }

    Repeater {
        model: root.covers

        Rectangle {
            required property var modelData

            x: modelData.x
            width: modelData.width
            height: modelData.height
            color: root.backing
        }
    }
}
