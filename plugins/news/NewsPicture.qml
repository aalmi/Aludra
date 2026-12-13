import QtQuick
import Frame

// The picture of a news item, filling its box. While a new picture is still loading the previous
// one stays. The new one then fades in over it. Without a picture the background shows.
Item {
    id: root

    property url source
    // Width / height of the picture, 0 if not known: with it a picture is decoded no larger than
    // the box (RoundedImage `aspectHint`).
    property real aspect: 0
    property vector4d radii: Qt.vector4d(0, 0, 0, 0)
    // The picture that is fully shown. Stays below while the next one arrives.
    property url settled
    property real settledAspect: 0

    // An item without picture shows the plain background, not the picture of the item before.
    onSourceChanged: {
        if (source.toString() === "") {
            settled = "";
            settledAspect = 0;
        }
    }

    Rectangle {
        anchors.fill: parent
        topLeftRadius: root.radii.x
        topRightRadius: root.radii.y
        bottomRightRadius: root.radii.z
        bottomLeftRadius: root.radii.w
        color: Style.colorImagePlaceholder
    }

    RoundedImage {
        anchors.fill: parent
        cover: true
        radii: root.radii
        aspectHint: root.settledAspect
        source: root.settled
    }

    RoundedImage {
        id: arriving

        anchors.fill: parent
        cover: true
        radii: root.radii
        aspectHint: root.aspect
        source: root.source
        opacity: ready ? 1 : 0
        onOpacityChanged: {
            if (opacity === 1) {
                root.settledAspect = root.aspect;
                root.settled = root.source;
            }
        }

        Behavior on opacity {
            enabled: arriving.ready

            NumberAnimation {
                duration: Style.durationImageFade
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }
    }
}
