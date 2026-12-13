import QtQuick
import Frame

// Design values of the clock.
QtObject {
    readonly property var fontTime: Style.font(86, 600, -4.5, 0.95)
    // Where the cards of the bar stand side by side the time is smaller.
    readonly property var fontTimeInRow: Style.font(66, 600, -3, 0.95)
    readonly property var fontSeconds: Style.font(19, 600)
    readonly property var fontDate: Style.font(16, 600, -0.1)
    readonly property var fontTimeLarge: Style.font(168, 600, -9.5, 0.9)
    readonly property var fontSecondsLarge: Style.font(34, 600)
    readonly property var fontDateLarge: Style.font(26, 600)

    readonly property real topPadding: 4
    readonly property real timeTop: 3
    // Evens out the letter spacing after the last digit, so that the time stands centred.
    readonly property real timeRightPadding: 4.5
    readonly property real timeRightPaddingInRow: 3
    readonly property real secondsLeft: 1
    readonly property real secondsBottom: 10
    // The large time stands left of the centre by half of this, and its letter spacing is evened out.
    readonly property real timeShiftLarge: 34
    readonly property real timeRightPaddingLarge: 9.5
    readonly property real dateTopLarge: 14
    readonly property real secondsLeftLarge: 12
    readonly property real secondsBottomLarge: 18
    readonly property int msPerSecond: 1000
}
