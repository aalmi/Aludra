import QtQuick
import Frame

// Design values of the example plugin. What several plugins share
// comes from `Style`. Only what is this plugin's own stands here, and no number stands anywhere
// else in the plugin.
QtObject {
    readonly property var fontCount: Style.font(46, 300, -1.5, 1.05)
    readonly property var fontCountNarrow: Style.font(34, 300, -1, 1.05)
    readonly property var fontUnit: Style.font(15, 600)
    readonly property var fontName: Style.font(15, 600)
    readonly property var fontDate: Style.font(13, 500, 0, 1.35)
    readonly property var fontRowName: Style.font(17, 600, -0.2)
    readonly property var fontRowDate: Style.font(13, 400)
    readonly property var fontRowCount: Style.font(22, 500, -0.4)
    readonly property var fontFooter: Style.font(12, 400)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content the card is narrow: smaller number, no date.
    readonly property real narrowWidth: 180
    // A card lower than this has no room for the line with the date.
    readonly property real heightWithDate: 140
    readonly property real unitGap: 6
    readonly property real nameTop: 2
    readonly property int nameMaxLines: 2

    readonly property real listTop: 8
    readonly property real rowPadding: 6
    readonly property real columnGap: 18
    readonly property real starGap: 5
    readonly property int rowsMost: 8
    readonly property real footerTop: 8
    readonly property real footerHeight: 40
    readonly property real footerGap: 14
    readonly property int daysPerWeek: 7
}
