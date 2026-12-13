import QtQuick
import Frame

// Design values of the rain radar and the limits its words and
// bars rest on. What several plugins share comes from `Style`. No number stands anywhere else
// in the plugin.
QtObject {
    readonly property color colorAxis: "#24ffffff"

    readonly property var fontSentence: Style.font(17, 600, -0.2, 1.25)
    readonly property var fontSentenceNarrow: Style.font(15, 600, -0.1, 1.25)
    readonly property var fontDetail: Style.font(13, 500, 0, 1.35)
    readonly property var fontAxis: Style.font(11, 500)
    readonly property var fontLargeSentence: Style.font(30, 600, -0.6, 1.15)
    readonly property var fontLargeDetail: Style.font(17, 400, 0, 1.35)
    readonly property var fontLargeAxis: Style.font(12, 500)
    readonly property var fontNote: Style.font(13, 400, 0, 1.35)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content the card is narrow: the sentence is set smaller.
    readonly property real narrowWidth: 180
    readonly property int sentenceMaxLines: 4
    readonly property real chartTop: 10
    readonly property real chartMaxHeight: 72
    // Lower than this the bars say nothing. The card then shows the sentence alone.
    readonly property real chartMinHeight: 20
    readonly property real axisTop: 3
    // A card lower than this leaves out the line with the strength and the times of the axis.
    readonly property real roomyHeight: 150

    readonly property real largeBodyTop: 20
    readonly property real largeDetailTop: 4
    readonly property real largeChartTop: 26
    // The bars take the height the view has left, within these limits.
    readonly property real largeChartMinHeight: 110
    readonly property real largeChartMaxHeight: 210
    readonly property real largeChartBottom: 18
    // The column of the words beside the lines of the limits.
    readonly property real limitWidth: 40
    readonly property real limitGap: 8
    readonly property real largeAxisTop: 6
    readonly property real largeNoteTop: 14
    readonly property int largeSentenceMaxLines: 2

    // A bar of the full height stands for this rate (mm an hour).
    readonly property real fullBarMmH: 10
    // Rain counts as moderate and as heavy from these rates on (mm an hour).
    readonly property real moderateFromMmH: 2.5
    readonly property real heavyFromMmH: 10
    // A forecast fetched longer ago than this says nothing about the next minutes.
    readonly property int staleAfterMs: 1200000
    readonly property int clockStepMs: 60000
    // The time axis of the large view names every quarter of an hour.
    readonly property int axisStepMs: 900000
}
