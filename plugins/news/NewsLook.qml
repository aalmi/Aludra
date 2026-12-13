import QtQuick
import Frame

// Design values of the news.
QtObject {
    readonly property color colorKicker: "#ccffffff"
    readonly property color colorSource: "#80ffffff"
    readonly property color colorBody: "#ccebebf5"
    readonly property color colorFooter: "#66ebebf5"
    readonly property color colorShadeTop: "#00000000"
    readonly property color colorShadeMiddle: "#b3000000"
    readonly property color colorShadeBottom: "#eb000000"
    readonly property color colorChip: "#a6000000"

    readonly property var fontKicker: Style.font(12, 600)
    readonly property var fontHeadline: Style.font(17, 600, -0.25, 1.22)
    readonly property var fontHeadlineArabic: Style.font(16, 600, 0, 1.5)
    readonly property var fontSource: Style.font(10, 400)
    readonly property var fontChip: Style.font(11.5, 600)
    readonly property var fontKickerLarge: Style.font(14, 600)
    readonly property var fontHeadlineLarge: Style.font(27, 700, -0.6, 1.16)
    readonly property var fontHeadlineLargeArabic: Style.font(27, 700, 0, 1.45)
    readonly property var fontBody: Style.font(16, 400, 0, 1.4)
    readonly property var fontBodyArabic: Style.font(16, 400, 0, 1.7)
    readonly property var fontFooter: Style.font(12, 400)
    readonly property var fontBreaking: Style.font(13, 700)
    readonly property var fontTag: Style.font(12, 400, 0.2, 1.35)

    readonly property real textPaddingSide: 15
    readonly property real textPaddingBottom: 11
    readonly property real headlineTop: 2
    readonly property real sourceTop: 5
    readonly property int headlineMaxLines: 3
    readonly property real shadeStart: 0.22
    readonly property real shadeMiddle: 0.62
    readonly property real chipInset: 10
    readonly property real chipPaddingVertical: 3
    readonly property real chipPaddingHorizontal: 9
    readonly property int intervalSmall: 15000

    // The card without picture and the code of the language on it.
    readonly property real ruleHeight: 1
    readonly property real ruleBelow: 12
    readonly property int textHeadlineLines: 4
    readonly property int textHeadlineLinesTall: 6
    readonly property real tagInset: 12
    readonly property real tagPaddingVertical: 1
    readonly property real tagPaddingHorizontal: 7
    readonly property real tagRadius: 6

    readonly property real largePaddingTop: 16
    readonly property real largePaddingRight: 34
    readonly property real largePaddingBottom: 18
    readonly property real largePaddingLeft: 30
    readonly property real largeHeadlineTop: 3
    readonly property real largeBodyTop: 8
    readonly property real largeFooterTop: 10
    readonly property int largeBodyMaxLines: 3
    // The large view without picture.
    readonly property int largeBodyMaxLinesText: 8
    readonly property real largeRuleBelow: 16
    readonly property real nextButtonHeight: 40
    readonly property real footerGap: 14
    readonly property real breakingInset: 16
    readonly property real breakingPaddingVertical: 4
    readonly property real breakingPaddingHorizontal: 10
    readonly property real categoryInset: 14

    // Room the buttons of the frame need at the top right of the large view. The web surface keeps
    // 232. Qt sets the names a little wider, and with 224 the same four categories fit the first row
    // (the buttons of the frame begin 216 from the right edge).
    readonly property real categoryRoomRight: 224
    readonly property int intervalLarge: 20000
}
