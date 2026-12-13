import QtQuick

// Covers the outside of a rounded bottom corner with the background colour, so that content drawn
// up to the edge (the progress bar) follows the rounding without an offscreen layer.
// Built from a plain rectangle on purpose: the first version drew the corner with QtQuick.Shapes
// (curve renderer), and on the device (Mesa, OpenGL ES 3.0) the corner stayed uncovered.
Item {
    id: root

    property real radius: Style.radiusCard
    property bool mirrored: false

    width: radius
    height: radius
    clip: true

    // A ring around the circle of the corner: its inner edge is the rounding of the card, its band
    // reaches past the corner point (which lies radius * sqrt(2) from the centre).
    Rectangle {
        readonly property real band: root.radius / 2
        readonly property real centreX: root.mirrored ? 0 : root.radius

        x: centreX - root.radius - band
        y: -root.radius - band
        width: 2 * (root.radius + band)
        height: width
        radius: width / 2
        color: Style.colorTransparent
        border.width: band
        border.color: Style.colorBackground
    }
}
