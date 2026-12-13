import QtQuick
import Frame

// Design values of the countdown plugin. What several plugins
// share comes from `Style`. Only what is this plugin's own stands here.
QtObject {
    readonly property var fontCount: Style.font(46, 300, -1.5, 1.05)
    readonly property var fontCountNarrow: Style.font(34, 300, -1, 1.05)
    // A word in place of the number ("Morgen", "Gestern") in a narrow card: it has to fit whole.
    readonly property var fontWordNarrow: Style.font(26, 400, -0.6, 1.2)
    readonly property var fontUnit: Style.font(15, 600)
    readonly property var fontName: Style.font(15, 600, 0, 1.25)
    // Smaller in a narrow card, so that a name of a dozen letters stays on one line.
    readonly property var fontNameNarrow: Style.font(13, 600, -0.1, 1.25)
    readonly property var fontSection: Style.font(13, 600)

    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    // Up to this width of the content the card is narrow: smaller number, the unit below it, and
    // rows that put their value below the name.
    readonly property real narrowWidth: 180
    readonly property real unitGap: 6
    readonly property real nameTop: 2
    readonly property int nameMaxLines: 2
    readonly property real cardListTop: 6
    // Further entries a card can ever show below the large one.
    readonly property int cardRowsMost: 5

    readonly property real listTop: 8
    // Entries a page of the large view can ever hold.
    readonly property int rowsMost: 12
    readonly property real marksTop: 14
    readonly property real marksTitleBottom: 2
    readonly property int marksMost: 3

    // One row (CountdownRow): fonts of title, quiet line and value, padding above and below,
    // gap between the columns.
    readonly property var rowCard: ({
            "fontTitle": Style.font(13.5, 500, 0, 1.25),
            "fontLine": Style.font(12.5, 400, 0, 1.25),
            "fontValue": Style.font(13, 500, 0, 1.25),
            "padding": 3,
            "gap": 8
        })
    readonly property var rowLarge: ({
            "fontTitle": Style.font(17, 600, -0.2),
            "fontLine": Style.font(13, 400),
            "fontValue": Style.font(22, 500, -0.4),
            "padding": 6,
            "gap": 18
        })
    readonly property var rowMark: ({
            "fontTitle": Style.font(15, 500),
            "fontLine": Style.font(13, 400),
            "fontValue": Style.font(14, 400),
            "padding": 5,
            "gap": 18
        })
}
