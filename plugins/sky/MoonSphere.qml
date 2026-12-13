import QtQuick
import Frame

// The moon disc: the block `Sphere` with the map of the lunar surface, lit according to the
// phase. Turns only while `turning`, in a step
// every `stepMs`.
// Measured on the device with the shader this plugin had of its own:
// large view at 60 frames per second, 38 % of one core. The shader of `Sphere` that draws the
// moon now samples and shades the same way but gets tilt, light and look as values and holds a
// branch for a map of the night, and it turns in steps (30 a second in the large view, 10 in the
// card) instead of at the rate of the display. Neither has been measured on the device yet.
Item {
    id: root

    required property SkyLook look
    // Angle moon-sun in degrees: 0 new moon, 90 right half lit, 180 full moon.
    property real phaseDegrees: 180
    // South of the equator the moon is seen upside down: the disc turns by half a turn, the lit
    // side with it (lit on the left while it waxes).
    property bool southern: false
    property bool turning: false
    required property int stepMs
    readonly property bool sphereReady: sphere.ready
    // The sphere is lit by whole degrees, the stand-in by the exact angle.
    readonly property real phaseAngle: (sphereReady ? Math.round(phaseDegrees) : phaseDegrees) * Math.PI / 180
    readonly property real fullTurn: 360

    rotation: southern ? fullTurn / 2 : 0
    // A picture of the sky: the same in every language, never mirrored.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true

    Pace {
        id: revolution

        duration: root.look.moonRevolution
        loop: true
        stepMs: root.stepMs
        running: root.turning && root.sphereReady
    }

    Sphere {
        id: sphere

        anchors.fill: parent
        source: Qt.resolvedUrl("assets/moon-map.jpg")
        centerLongitude: revolution.value * root.fullTurn
        lightDirection: Qt.vector3d(Math.sin(root.phaseAngle), 0, -Math.cos(root.phaseAngle))
        terminatorOffset: root.look.moonTerminatorOffset
        terminatorSoftness: root.look.moonTerminatorSoftness
        litGamma: root.look.moonLitGamma
        litGain: root.look.moonLitGain
        shadeFloor: root.look.moonShadeFloor
        shadeCurve: root.look.moonShadeCurve
        unlitTint: root.look.moonEarthshine
        unlitShare: root.look.moonEarthshineShare
        colorLit: root.look.colorMoonLit
        colorDark: root.look.colorMoonDark
    }
}
