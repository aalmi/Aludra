import QtQuick
import Frame

// Design values of "Erde jetzt".
QtObject {
    // The flat stand-in of the globe where shaders do not draw: the day side as water seen from
    // far away, the night side nearly black.
    readonly property color colorDay: "#3f6fa6"
    readonly property color colorNight: "#10141c"
    // The mark at the place of the frame: a white dot with a dark rim that keeps it readable on
    // snow and clouds.
    readonly property color colorMark: "#ffffff"
    readonly property color colorMarkRim: "#b3000000"
    readonly property real markSize: 9
    readonly property real markSizeCard: 7
    readonly property real markRim: 1.5

    // How the globe is lit (the values of `Sphere`). Day turns into night across the band in
    // which the sun stands up to 6 degrees above or below the horizon (the civil twilight), so
    // the border is `sin 6°` wide to either side. The day side keeps the colours of the map and
    // darkens a little towards the border. The night side shows the map of the lights,
    // brightened so that the cities carry on a small disc.
    readonly property real terminatorOffset: 0.105
    readonly property real terminatorSoftness: 0.21
    readonly property real litGamma: 1
    readonly property real litGain: 1.05
    readonly property real shadeFloor: 0.62
    readonly property real shadeCurve: 0.7
    readonly property vector3d nightTint: Qt.vector3d(0, 0, 0)
    readonly property vector3d nightShare: Qt.vector3d(1.5, 1.45, 1.4)

    // The globe is turned to the place of the frame, but never tilted further than this, so that
    // the belt where most people live stays in view. The mark then stands above the centre.
    readonly property real tiltLimit: 32
    // Tilted by a finger, the centre of the globe goes this far north or south at the most.
    readonly property real latitudeLimit: 80
    // What faces the viewer while the frame has no place.
    readonly property real homeLatitude: 20
    readonly property real homeLongitude: 10
    // A globe up to this size loads its maps at `mapSmall` (the card), a larger one as they are.
    readonly property size mapSmall: Qt.size(512, 256)

    // The border between day and night moves once a minute (a quarter of a degree).
    readonly property int clockStepMs: 60000
    // After the finger let go, the globe waits and then turns back to its place: soon when it
    // was only turned, after a longer rest when it was zoomed in (as a map that one looks at).
    readonly property int returnDelayMs: 1200
    readonly property int returnZoomedDelayMs: 6000
    readonly property int returnMs: 900
    // Zoom with two fingers between 1 and `zoomMost`. At 2.5 a texel of the 2048 wide maps
    // covers about two and a half screen pixels in the middle of the large globe. Beyond it the
    // map turns visibly coarse. Past either end the globe follows the fingers only by
    // `zoomGive` of the way and springs back when they let go.
    readonly property real zoomMost: 2.5
    readonly property real zoomGive: 0.3
    readonly property real zoomDoubleTap: 2
    readonly property int zoomMs: 320
    // The finger takes hold of the globe after this many screen pixels sideways, before the
    // frame decides that it is a swipe (10). At 1x a stroke that has gone `verticalAfterPx`
    // mostly up or down first is left to the frame, decided before the globe takes hold.
    readonly property real holdAfterPx: 6
    readonly property real verticalAfterPx: 5
    readonly property real clearlyVertical: 2
    // The slow turn that the owner can switch on: a step of a quarter of a degree (about one
    // screen pixel in the middle of the large globe) at a time, not a picture per frame.
    readonly property int turnStepMs: 160
    readonly property real turnStepDegrees: 0.25

    readonly property var fontState: Style.font(16, 600, 0, 1.3)
    readonly property var fontEventLabel: Style.font(12.5, 500, 0, 1.38)
    readonly property var fontEventTime: Style.font(18, 600, 0, 1.3)
    readonly property var fontHint: Style.font(12.5, 500, 0, 1.35)
    readonly property var fontStateLarge: Style.font(20, 600, -0.3, 1.4)
    readonly property var fontLineLarge: Style.font(15, 500, 0, 1.5)

    readonly property real cardPaddingVertical: 13
    readonly property real cardColumnGap: 12
    // Below this inner width the card is narrow: the globe on top, the words below it.
    readonly property real narrowBelow: 180
    // The share of the inner width the globe may take in the wide card.
    readonly property real globeShare: 0.58
    readonly property real narrowGap: 6
    readonly property real narrowLinesInset: 8
    readonly property real globeTop: 10
    readonly property real globeBottom: 12
    readonly property real linesBottom: 6
    readonly property real creditRightPadding: 12
}
