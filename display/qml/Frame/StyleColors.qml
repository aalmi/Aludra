import QtQuick

// Colours of the surface. First link of the chain that ends in Style.
QtObject {
    readonly property color colorBackground: "#000000"
    readonly property color colorSurface: "#1c1c1e"
    readonly property color colorCardBackground: "#3d767680"
    readonly property color colorSeparator: "#99545458"
    readonly property color colorTextPrimary: "#ffffff"
    readonly property color colorTextSecondary: "#99ebebf5"
    readonly property color colorAccent: "#0a84ff"
    readonly property color colorAccentPressed: "#0a6cd6"
    readonly property color colorOnAccent: "#ffffff"
    readonly property color colorDestructive: "#ff453a"
    readonly property color colorPositive: "#30d158"
    readonly property color colorButtonFill: "#5c767680"
    readonly property color colorButtonFillPressed: "#a6767680"
    // The chosen one of several pill buttons (PillChoice), and pills that lie on a photo.
    readonly property color colorPillSelected: "#ffffff"
    readonly property color colorPillSelectedPressed: "#d1d1d6"
    readonly property color colorOnPillSelected: "#000000"
    readonly property color colorPillOnPhoto: "#d91c1c1e"
    readonly property color colorPillOnPhotoPressed: "#d948484a"
    // The star of a favourite (StarMark).
    readonly property color colorMark: "#ffd60a"
    // A machine-readable code (QrCode): dark modules on a light surface, never the other way round.
    readonly property color colorCodeSurface: "#ffffff"
    readonly property color colorCodeModule: "#000000"
    // The flat stand-in of a sphere where shaders do not draw (Sphere): its lit and its unlit part.
    readonly property color colorSphereLit: "#f2f2f7"
    readonly property color colorSphereDark: "#3a3a3c"
    // The line that names a source (Credit).
    readonly property color colorCredit: "#4debebf5"
    // The quiet lines of the scales of a chart (ChartAxes), like the baseline of 19.4.
    readonly property color colorChartGrid: "#24ffffff"
    // The track of the countdown ring under the pairing code. What is left of it is secondary text.
    readonly property color colorCountdownTrack: "#33ebebf5"
    readonly property color colorOnChartPin: "#000000"
    readonly property color colorOverlayPressed: "#1fffffff"
    readonly property color colorDotInactive: "#4dffffff"
    readonly property color colorDotActive: "#ffffff"
    readonly property color colorCardLineStrong: "#26ffffff"
    readonly property color colorCardLine: "#1fffffff"
    readonly property color colorProgressBar: "#8cffffff"
    readonly property color colorImagePlaceholder: "#2c2c2e"
    readonly property color colorControlBar: "#f21c1c1e"
    // The dock: matt glass without a blur behind it (white 24 percent, a little denser than the 22 of
    // the design, as nothing is blurred), its fine border (white 28), the line before the settings
    // symbol (white 35) and the glass tile of that symbol (white 28).
    readonly property color colorDockGlass: "#3dffffff"
    readonly property color colorDockBorder: "#47ffffff"
    readonly property color colorDockSeparator: "#59ffffff"
    readonly property color colorDockTile: "#47ffffff"
    readonly property color colorNotice: "#3a3a3c"
    readonly property color colorScrim: "#66000000"
    readonly property color colorDialog: "#f5252528"
    readonly property color colorShadowFloating: "#88000000"
    readonly property color colorCaptionShadow: "#bb000000"
    readonly property color colorCaptionGlow: "#aa000000"
    readonly property color colorPhotoClockGlow: "#cc000000"
    readonly property color colorPhotoCardLabelShadow: "#cc000000"
    readonly property color colorTransparent: "transparent"
}
