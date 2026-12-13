import QtQuick
import Frame

// Design values of "Sonne und Mond".
QtObject {
    readonly property color colorSun: "#ffd60a"
    readonly property color colorSunHalo: "#38ffd60a"
    readonly property color colorSunArc: "#40ffffff"
    readonly property color colorHorizon: "#33ffffff"
    readonly property color colorMoonLit: "#f2f2f7"
    readonly property color colorMoonDark: "#3a3a3c"
    // How the sphere of the moon is lit: the border of the shadow lies a little on
    // the dark side and is soft. The lit side shows the map brightened (gamma, gain) and shaded
    // from `floor` at the border along a curve. The dark side keeps a faint, bluish earthshine
    // (red, green, blue from 0 to 1) and a share of the map.
    readonly property real moonTerminatorOffset: 0.04
    readonly property real moonTerminatorSoftness: 0.22
    readonly property real moonLitGamma: 0.92
    readonly property real moonLitGain: 1.28
    readonly property real moonShadeFloor: 0.36
    readonly property real moonShadeCurve: 0.45
    readonly property vector3d moonEarthshine: Qt.vector3d(21.7 / 255, 21.7 / 255, 24.3 / 255)
    readonly property vector3d moonEarthshineShare: Qt.vector3d(0.1, 0.1, 0.112)

    readonly property var fontLabel: Style.font(12.5, 600, 0, 1.38)
    readonly property var fontValue: Style.font(18, 600, 0, 1.38)
    readonly property var fontValueNarrow: Style.font(14, 600, 0, 1.38)
    readonly property var fontPhase: Style.font(12.5, 600, 0, 1.3)
    readonly property var fontPercent: Style.font(12.5, 500, 0, 1.3)
    readonly property var fontLabelLarge: Style.font(15, 600, 0, 1.5)
    readonly property var fontValueLarge: Style.font(24, 600, 0, 1.5)
    readonly property var fontDurationLarge: Style.font(18, 500, 0, 1.5)
    readonly property var fontPhaseLarge: Style.font(20, 600, 0, 1.3)
    readonly property var fontDetailLarge: Style.font(15, 500, 0, 1.5)

    readonly property real cardPaddingVertical: 13
    readonly property real cardColumnGap: 16
    // The usual width of the column of the names. It grows for a longer name of a language, up to
    // this share of the width beside it.
    readonly property real labelWidth: 72
    readonly property real labelShareMax: 0.5
    readonly property real rowGap: 8
    readonly property real dividerPadding: 5
    readonly property real moonBottomGap: 6
    // Below this inner width the card is narrow: the moon on top, sunrise and sunset below it.
    readonly property real narrowBelow: 200
    readonly property real columnRatio: 1.25
    readonly property real columnGap: 26
    readonly property real labelWidthLarge: 120
    readonly property real moonSizeLarge: 150
    readonly property real moonLargeBottomGap: 14
    readonly property real moonLargeDetailTop: 6
    readonly property real creditRightPadding: 12
    // The sun arc is drawn on an area of this size and scaled to the width it gets.
    readonly property real arcWidth: 300
    readonly property real arcHeight: 130
    readonly property real arcStroke: 2.5
    readonly property real arcDash: 1
    readonly property real arcGap: 7
    readonly property real horizonStroke: 1.5
    readonly property real horizonY: 112
    readonly property real horizonInset: 8
    readonly property real arcCenterX: 150
    readonly property real arcRadiusX: 125
    readonly property real arcRadiusY: 92
    readonly property real sunRadius: 11
    readonly property real sunHaloRadius: 19
    readonly property real sunDownRadius: 9
    // The moon turns in steps this far apart: 10 a second in the card, 30 in the large view. At
    // one turn in 120 s a step moves the middle of the disc by less than a pixel.
    readonly property int moonStepCardMs: 100
    readonly property int moonStepLargeMs: 33
    // One turn of the moon, and how often the position of the sun is looked at again.
    readonly property int moonRevolution: 120000
    readonly property int clockStepMs: 60000
}
