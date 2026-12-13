import QtQuick
import Frame

// Design values of the guests plugin. What several plugins share
// comes from `Style`. Only what is this plugin's own stands here, and no number stands anywhere
// else in the plugin.
QtObject {
    readonly property var fontName: Style.font(17, 600, -0.2, 1.25)
    readonly property var fontCardHint: Style.font(13, 400, 0, 1.35)
    readonly property var fontGreeting: Style.font(22, 600, -0.3, 1.2)
    readonly property var fontInstruction: Style.font(15, 400, 0, 1.35)
    readonly property var fontPassword: Style.font(17, 500, 0, 1.3)
    readonly property var fontNote: Style.font(13, 400, 0, 1.35)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content the card is narrow: the name may take more lines.
    readonly property real narrowWidth: 180
    // A card lower than this has no room for the hint.
    readonly property real heightWithHint: 140
    readonly property real iconSize: 15
    readonly property real iconStroke: 2.2
    readonly property real iconGap: 5
    readonly property real nameTop: 4
    readonly property int nameMaxLines: 1
    readonly property int nameMaxLinesNarrow: 3
    readonly property real cardHintTop: 6

    readonly property real bodyTop: 14
    // Side by side, the code takes this share of the width. The words stand next to it.
    readonly property real codeShare: 0.58
    readonly property real codeGap: 24
    // Below one another, the code keeps at least this side, whatever the words need: the
    // largest code (61 modules and the quiet zone) then still has 3 pixels per module.
    readonly property real codeMinSide: 210
    readonly property real noteGap: 10
    readonly property real passwordGap: 2
    readonly property int greetingMaxLines: 4
    readonly property int passwordMaxLines: 3
}
