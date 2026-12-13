import QtQuick
import Frame

// Design values of the plugin. What several plugins share comes
// from `Style`. No number stands in card and large view.
QtObject {
    // The track of the time line, what lies on it, and the one bar that matters.
    readonly property color colorTrack: "#14ffffff"
    readonly property color colorSpan: "#52ffffff"
    readonly property color colorSpanStrong: Style.colorTextPrimary
    readonly property color colorNow: "#99ebebf5"
    readonly property color colorCompassRing: "#3dffffff"

    readonly property var fontName: Style.font(17, 600, -0.2, 1.25)
    readonly property var fontNameNarrow: Style.font(14, 600, 0, 1.3)
    readonly property var fontSentence: Style.font(13, 500, 0, 1.35)
    readonly property var fontLargeName: Style.font(20, 600, -0.3, 1.3)
    readonly property var fontLargeAdvice: Style.font(15, 400, 0, 1.35)
    readonly property var fontLargeReason: Style.font(13, 400, 0, 1.38)
    readonly property var fontNote: Style.font(13, 400, 0, 1.38)
    readonly property var fontTimeline: Style.font(12, 500)
    readonly property var fontCompass: Style.font(10, 600)
    readonly property var fontNextName: Style.font(15, 600, 0, 1.3)
    readonly property var fontNextDate: Style.font(15, 400, 0, 1.3)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content the card is narrow: short names and short sentences.
    readonly property real narrowWidth: 180
    // A card lower than this has no room for the heading above two announcements.
    readonly property real roomyHeight: 150
    readonly property real eventGap: 8
    readonly property real labelBottom: 2
    readonly property int nameMaxLines: 2
    readonly property int sentenceMaxLines: 3

    readonly property real largeTimelineTop: 16
    readonly property real largeEventsTop: 18
    readonly property real largeEventGap: 14
    readonly property real largeReasonTop: 3
    readonly property real largeNotesTop: 10
    readonly property real largeNextTop: 14
    readonly property real largeNextBottom: 6
    readonly property real nextRowPadding: 5
    readonly property real nextColumnGap: 18
    readonly property int adviceMaxLines: 3
    readonly property int reasonMaxLines: 4

    // Time line: a column of names, then thin tracks over one axis of time.
    readonly property real timelineLabelWidth: 92
    readonly property real timelineRowHeight: 20
    readonly property real trackHeight: 6
    readonly property real axisTop: 4
    readonly property real nowWidth: 1.5

    // Compass: a ring with north marked above and a dot where to look.
    readonly property real compassSize: 40
    readonly property real compassStroke: 1.5
    readonly property real compassDot: 8
    readonly property real compassNeedle: 1.5
    readonly property real compassLabelGap: 1
    readonly property real compassLeft: 16

    readonly property int clockStepMs: 60000
}
