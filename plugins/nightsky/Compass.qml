import QtQuick
import Frame

// A small compass: a ring with north marked above it and a dot on the rim in the direction to
// look at, joined to the middle by a fine needle. Built from plain rectangles. Nothing moves.
Item {
    id: root

    required property NightskyLook look
    required property NightskyWords words
    // Compass degrees: 0 north, 90 east.
    property real azimuth: 0

    readonly property real radius: look.compassSize / 2
    readonly property real angle: azimuth * Math.PI / 180

    implicitWidth: look.compassSize
    implicitHeight: north.height + look.compassLabelGap + look.compassSize

    Label {
        id: north

        anchors.horizontalCenter: parent.horizontalCenter
        text: root.words.north
        textStyle: root.look.fontCompass
        color: Style.colorTextSecondary
    }

    Item {
        id: dial

        // North stays up and east right in every language. Set here, not on the compass, whose
        // own anchors follow the side its place takes in the layout.
        LayoutMirroring.enabled: false
        LayoutMirroring.childrenInherit: true
        y: north.height + root.look.compassLabelGap
        width: root.look.compassSize
        height: root.look.compassSize

        Rectangle {
            anchors.fill: parent
            radius: root.radius
            color: Style.colorTransparent
            border.width: root.look.compassStroke
            border.color: root.look.colorCompassRing
        }

        Rectangle {
            objectName: "needle"
            x: root.radius - width / 2
            width: root.look.compassNeedle
            height: root.radius
            transformOrigin: Item.Bottom
            rotation: root.azimuth
            color: root.look.colorCompassRing
        }

        Rectangle {
            objectName: "dot"
            x: root.radius + root.radius * Math.sin(root.angle) - width / 2
            y: root.radius - root.radius * Math.cos(root.angle) - height / 2
            width: root.look.compassDot
            height: root.look.compassDot
            radius: width / 2
            color: Style.colorTextPrimary
        }
    }
}
